from __future__ import annotations

import json
import math
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from adapters.hessen_aktuell import (
    GERMAN_MONTHS,
    TOPIC_LABEL_DE,
    _find_latest_news_json,
    _select_diverse_news,
    _truncate_sentences,
)
from engine.image_gen import generate_images_batch
from engine.schema import DEFAULT_OUTPUT_ROOT, FORMAT_DIMENSIONS, STUDIO_ROOT, load_preset
from engine.scriptwriter import detect_language_from_items, rewrite_news_to_script
from engine.tts_local import default_piper_voice_for_lang, synthesize_local_piper

REMOTION_DIR = STUDIO_ROOT / "remotion"

ENGLISH_MONTHS = {
    1: "January",
    2: "February",
    3: "March",
    4: "April",
    5: "May",
    6: "June",
    7: "July",
    8: "August",
    9: "September",
    10: "October",
    11: "November",
    12: "December",
}

_PROMO_KEYWORDS = (
    "lucky draw",
    "prize pool",
    "price pool",
    "anniversary",
    "new brand identity",
    "giveaway",
    "sponsored",
    "airdrop campaign",
    "celebrates",
)


def _is_promo_pr(item: dict[str, Any]) -> bool:
    blob = f"{item.get('title', '')} {item.get('summary', '')}".lower()
    return any(k in blob for k in _PROMO_KEYWORDS)


def _select_generic_news(items: list[dict[str, Any]], count: int = 3) -> list[dict[str, Any]]:
    non_promo = [it for it in items if not _is_promo_pr(it)]
    pool = non_promo if len(non_promo) >= count else items

    def score(it: dict[str, Any]) -> tuple[int, int, str]:
        title = (it.get("title") or "").lower()
        summary = (it.get("summary") or "").strip()
        high_signal = 1 if any(
            k in title
            for k in ("bitcoin", "btc", "etf", "fed", "sec", "ecb", "xrp", "eth", "delist", "rate", "inflation", "unlock")
        ) else 0
        good_sum = 1 if len(summary) >= 60 else 0
        date_key = str(it.get("date") or it.get("published_date") or "")
        return (high_signal, good_sum, date_key)

    ranked = sorted(pool, key=score, reverse=True)
    chosen: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    for it in ranked:
        if len(chosen) >= count:
            break
        t = (it.get("title") or "").strip().lower()
        if t and t not in seen_titles:
            chosen.append(it)
            seen_titles.add(t)
    return chosen


def _infer_preset_and_domain(json_path: Path, preset_arg: str) -> tuple[str, str]:
    low = str(json_path).lower()
    if preset_arg and preset_arg != "auto":
        domain = "crypto" if "signal" in preset_arg or "crypto" in preset_arg else ("hessen" if "hessen" in preset_arg else "general")
        return preset_arg, domain
    if "smartsignalhub" in low or "bitcoin" in low:
        return "smartsignalhub", "crypto"
    if "hessen_aktuell" in low:
        return "hessen_aktuell", "hessen"
    if "checkpoint" in low:
        return "checkpoint_kassel", "general"
    return "hessen_aktuell", "general"


def _build_word_karaoke_chunks(text: str, duration_sec: float, max_words: int = 5, max_chars: int = 32) -> list[dict]:
    words = (text or "").split()
    if not words or duration_sec <= 0.1:
        return []

    usable_start = 0.08
    usable_dur = max(duration_sec - 0.18, 0.3)
    weights = [max(len(w), 2) + (3 if w.endswith((".", "!", "?", ",")) else 0) for w in words]
    total_w = sum(weights)

    word_timings: list[dict] = []
    cursor = usable_start
    for w, wt in zip(words, weights):
        dur = usable_dur * (wt / total_w)
        word_timings.append(
            {
                "word": w,
                "startSec": round(cursor, 3),
                "endSec": round(cursor + dur, 3),
            }
        )
        cursor += dur

    chunks: list[dict] = []
    buf: list[dict] = []
    for item in word_timings:
        cand = " ".join([x["word"] for x in buf] + [item["word"]])
        flush_punct = bool(buf) and buf[-1]["word"].endswith((".", "!", "?", ";", ":"))
        if buf and (len(buf) >= max_words or len(cand) > max_chars or flush_punct):
            chunks.append(
                {
                    "startSec": buf[0]["startSec"],
                    "endSec": buf[-1]["endSec"],
                    "words": buf,
                }
            )
            buf = [item]
        else:
            buf.append(item)
    if buf:
        chunks.append(
            {
                "startSec": buf[0]["startSec"],
                "endSec": buf[-1]["endSec"],
                "words": buf,
            }
        )
    return chunks


def run_animated_from_json(
    json_path: Path,
    preset_name: str = "auto",
    lang: str = "auto",
    count: int = 3,
    fmt: str = "9:16",
    voice_id: str = "auto",
    ollama_model: str | None = None,
    image_steps: int = 20,
    keep_stage_files: bool = False,
) -> Path:
    t_total = time.time()
    src_path = Path(json_path).expanduser().resolve()
    if not src_path.exists():
        raise FileNotFoundError(f"Input JSON not found: {src_path}")

    resolved_preset, domain_style = _infer_preset_and_domain(src_path, preset_name)
    preset = load_preset(resolved_preset)
    width, height = FORMAT_DIMENSIONS.get(fmt, (1080, 1920))
    fps = 30

    data = json.loads(src_path.read_text(encoding="utf-8"))
    items_all = data.get("items", []) if isinstance(data, dict) else data
    if not items_all:
        raise ValueError(f"No items found in {src_path}")

    actual_day = (data.get("day_iso") if isinstance(data, dict) else None) or datetime.now().strftime("%Y-%m-%d")
    try:
        dt = datetime.strptime(actual_day, "%Y-%m-%d")
    except ValueError:
        dt = datetime.now()
        actual_day = dt.strftime("%Y-%m-%d")

    selected = (
        _select_diverse_news(items_all, count=count)
        if domain_style == "hessen"
        else _select_generic_news(items_all, count=count)
    )
    if not selected:
        raise ValueError(f"Could not select items from {src_path}")

    # Auto-detect language directly from the input file's content!
    detected_lang = detect_language_from_items(selected) if lang == "auto" else lang.lower().split("-")[0]
    resolved_voice = default_piper_voice_for_lang(detected_lang) if voice_id == "auto" else voice_id

    if detected_lang == "de":
        date_badge = dt.strftime("%d.%m.%Y")
        date_spoken = f"{dt.day}. {GERMAN_MONTHS[dt.month]}"
        intro_badge = f"TAGESÜBERBLICK · {date_badge}"
        intro_sub = f"{len(selected)} aktuelle Meldungen"
        outro_badge = "MEHR INFOS"
        outro_title = "Alle Details & Quellen"
        outro_body = f"Tägliche Updates auf {preset.get('brand_name', resolved_preset)}."
        source_prefix = "Quelle"
    else:
        date_badge = dt.strftime("%b %d, %Y").upper()
        date_spoken = f"{ENGLISH_MONTHS[dt.month]} {dt.day}"
        intro_badge = f"DAILY BRIEFING · {date_badge}"
        intro_sub = f"{len(selected)} key market stories today" if domain_style == "crypto" else f"{len(selected)} key stories today"
        outro_badge = "STAY UPDATED"
        outro_title = "Live Signals & Full News" if domain_style == "crypto" else "Full Stories & Sources"
        outro_body = f"Daily intelligence and live dashboards at {preset.get('website') or preset.get('brand_name')}."
        source_prefix = "Source"

    print(
        f"[pipeline] Input={src_path.name} | Preset={resolved_preset} | Lang={detected_lang.upper()} | Voice={resolved_voice}",
        flush=True,
    )

    # 2. Local Ollama scriptwriter (unloads VRAM automatically via keep_alive=0)
    script = rewrite_news_to_script(
        selected,
        date_spoken=date_spoken,
        lang=detected_lang,
        brand_name=preset.get("name") or preset.get("brand_name") or resolved_preset,
        domain_style=domain_style,
        model=ollama_model,
    )
    stories_by_idx = {int(s.get("index", i + 1)): s for i, s in enumerate(script.get("stories", []))}

    run_id = f"run_{resolved_preset}_{actual_day}_{datetime.now().strftime('%H%M%S')}"
    stage_dir = REMOTION_DIR / "public" / run_id
    stage_dir.mkdir(parents=True, exist_ok=True)

    logo_rel = ""
    logo_src = Path(preset.get("logo_path") or "")
    if logo_src.exists() and logo_src.is_file():
        logo_dst = stage_dir / "logo.png"
        shutil.copy2(logo_src, logo_dst)
        logo_rel = f"{run_id}/logo.png"

    # 3. Local GTX 1070 AI Illustrator
    intro_prompt = (
        "Futuristic sleek dark financial district skyline at twilight with subtle glowing emerald and cyan light reflections on glass towers, cinematic architectural photography, no text, no logos"
        if domain_style == "crypto"
        else "Scenic aerial view of a historic German town in Hesse at golden sunrise, soft morning mist over half-timbered roofs and green hills, editorial photography, no text"
    )
    img_jobs: list[tuple[str, Path]] = [(intro_prompt, stage_dir / "scene_00_intro.png")]
    for i, item in enumerate(selected, start=1):
        st = stories_by_idx.get(i, {})
        img_prompt = (st.get("image_prompt") or "").strip()
        if not img_prompt:
            if domain_style == "crypto":
                img_prompt = "Sleek golden metallic bitcoin sculpture on dark obsidian stone with soft emerald rim light, macro editorial photography, no text"
            else:
                city = item.get("city", "Hessen")
                img_prompt = f"Modern clean German city street in {city}, warm natural daylight, European architecture, editorial photography, no text"
        img_jobs.append((img_prompt, stage_dir / f"scene_{i:02d}_story.png"))

    generate_images_batch(img_jobs, fmt=fmt, steps=image_steps, seed_base=(int(dt.strftime("%Y%m%d")) + len(resolved_preset) * 37) % 10000)

    # 4. Local Piper TTS + word-level karaoke timings
    remotion_scenes: list[dict] = []

    intro_vo = (script.get("intro_voiceover") or f"Welcome to {preset.get('name')} for {date_spoken}.").strip()
    intro_wav = synthesize_local_piper(intro_vo, stage_dir / "audio_00.wav", voice_id=resolved_voice)
    intro_dur = max(intro_wav.duration_sec + 0.55, 3.5)
    remotion_scenes.append(
        {
            "kind": "intro",
            "badge": intro_badge,
            "title": preset.get("name") or preset.get("brand_name") or resolved_preset,
            "body": intro_sub,
            "source": "",
            "mediaFile": f"{run_id}/scene_00_intro.png",
            "audioFile": f"{run_id}/audio_00.wav",
            "durationFrames": math.ceil(intro_dur * fps),
            "zoomDirection": "in",
            "subtitles": _build_word_karaoke_chunks(intro_vo, intro_wav.duration_sec),
        }
    )

    for i, item in enumerate(selected, start=1):
        st = stories_by_idx.get(i, {})
        if domain_style == "hessen":
            city = (item.get("city") or "Hessen").strip()
            topic_raw = (item.get("topic") or "Politics").strip()
            topic_de = TOPIC_LABEL_DE.get(topic_raw.lower(), topic_raw.upper())
            default_badge = f"{city.upper()} · {topic_de}"
        else:
            src_lbl = (item.get("source") or item.get("source_name") or "MARKET").strip().upper()
            default_badge = f"CRYPTO · {src_lbl}" if domain_style == "crypto" else src_lbl

        badge = (st.get("badge") or default_badge).strip().upper()[:36]
        headline = (st.get("headline") or item.get("title") or "").strip()
        card_summary = _truncate_sentences(st.get("card_summary") or item.get("summary") or "", max_chars=155)
        vo = (st.get("voiceover") or f"{headline}. {card_summary}").strip()
        source_name = (item.get("source_name") or item.get("source") or "Verified Feed").strip()

        tts_res = synthesize_local_piper(vo, stage_dir / f"audio_{i:02d}.wav", voice_id=resolved_voice)
        dur = max(tts_res.duration_sec + 0.65, 4.5)
        remotion_scenes.append(
            {
                "kind": "card",
                "badge": badge,
                "title": headline,
                "body": card_summary,
                "source": f"{source_prefix}: {source_name}",
                "mediaFile": f"{run_id}/scene_{i:02d}_story.png",
                "audioFile": f"{run_id}/audio_{i:02d}.wav",
                "durationFrames": math.ceil(dur * fps),
                "zoomDirection": "out" if i % 2 == 0 else "in",
                "subtitles": _build_word_karaoke_chunks(vo, tts_res.duration_sec),
            }
        )

    outro_vo = (script.get("outro_voiceover") or outro_body).strip()
    outro_wav = synthesize_local_piper(outro_vo, stage_dir / "audio_99.wav", voice_id=resolved_voice)
    outro_dur = max(outro_wav.duration_sec + 0.85, 3.8)
    remotion_scenes.append(
        {
            "kind": "outro",
            "badge": outro_badge,
            "title": outro_title,
            "body": outro_body,
            "source": preset.get("website") or "",
            "mediaFile": f"{run_id}/scene_00_intro.png",
            "audioFile": f"{run_id}/audio_99.wav",
            "durationFrames": math.ceil(outro_dur * fps),
            "zoomDirection": "out",
            "subtitles": _build_word_karaoke_chunks(outro_vo, outro_wav.duration_sec),
        }
    )

    props = {
        "brandName": preset.get("brand_name", resolved_preset.upper()),
        "dateLabel": date_badge,
        "website": preset.get("website", ""),
        "logoFile": logo_rel,
        "fps": fps,
        "width": width,
        "height": height,
        "theme": {
            "bgTop": preset["theme"]["bg_top"],
            "bgBottom": preset["theme"]["bg_bottom"],
            "accent": preset["theme"]["accent"],
            "accentSecondary": preset["theme"]["accent_secondary"],
            "cardBg": preset["theme"]["card_bg"],
            "textPrimary": preset["theme"]["text_primary"],
            "textSecondary": preset["theme"]["text_secondary"],
        },
        "scenes": remotion_scenes,
    }

    out_dir = DEFAULT_OUTPUT_ROOT / f"{resolved_preset}_animated" / actual_day
    out_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = out_dir / f"{resolved_preset}_{actual_day}_{detected_lang}_{fmt.replace(':', 'x')}.mp4"
    props_json = out_dir / f"{resolved_preset}_{actual_day}_{detected_lang}_props.json"
    props_json.write_text(json.dumps(props, ensure_ascii=False, indent=2), encoding="utf-8")

    # Preserve generated AI images & voice tracks right next to the output MP4 on S:\
    saved_assets_dir = out_dir / "assets"
    if saved_assets_dir.exists():
        shutil.rmtree(saved_assets_dir, ignore_errors=True)
    shutil.copytree(stage_dir, saved_assets_dir)

    # 5. Render animated video via Remotion (local Chromium EGL + FFmpeg)
    print(f"[remotion] Rendering animated video -> {out_mp4}", flush=True)
    try:
        cmd = [
            "npx",
            "remotion",
            "render",
            "src/index.ts",
            "HessenReel",
            str(out_mp4),
            f"--props={props_json}",
            "--concurrency=6",
            "--jpeg-quality=85",
            "--gl=egl",
        ]
        proc = subprocess.run(cmd, cwd=str(REMOTION_DIR))
        if proc.returncode != 0:
            raise RuntimeError(f"Remotion render failed with exit code {proc.returncode}")
    finally:
        if not keep_stage_files and stage_dir.exists():
            shutil.rmtree(stage_dir, ignore_errors=True)

    print(f"[remotion] ALL DONE in {time.time() - t_total:.1f}s -> {out_mp4}", flush=True)
    return out_mp4


def run_full_local_hessen_reel(
    day_iso: str | None = None,
    count: int = 3,
    fmt: str = "9:16",
    voice_id: str = "auto",
    ollama_model: str | None = None,
    image_steps: int = 20,
    keep_stage_files: bool = False,
) -> Path:
    src_path = _find_latest_news_json(day_iso)
    return run_animated_from_json(
        json_path=src_path,
        preset_name="hessen_aktuell",
        lang="auto",
        count=count,
        fmt=fmt,
        voice_id=voice_id,
        ollama_model=ollama_model,
        image_steps=image_steps,
        keep_stage_files=keep_stage_files,
    )
