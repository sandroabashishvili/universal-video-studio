from __future__ import annotations

import json
import math
import re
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
from engine.audio_bed import get_music_attribution, resolve_music_track, stage_music_bed
from engine.captions import (
    _build_word_karaoke_chunks,
    _write_master_srt,
    _write_upload_caption,
)
from engine.history import (
    is_item_seen,
    item_dedup_keys,
    load_seen_keys,
    record_posted_items,
)
from engine.image_gen import DEFAULT_IMAGE_STEPS, generate_images_batch
from engine.schema import (
    DEFAULT_OUTPUT_ROOT,
    FORMAT_DIMENSIONS,
    STUDIO_ROOT,
    load_preset,
)
from engine.scriptwriter import detect_language_from_items, rewrite_news_to_script
from engine.tts_local import default_piper_voice_for_lang, synthesize_local_piper
from engine.visual_style import resolve_daily_visual_recipe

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


class NoFreshNewsError(RuntimeError):
    """Raised when every candidate story was already posted in history."""


def _is_promo_pr(item: dict[str, Any]) -> bool:
    blob = f"{item.get('title', '')} {item.get('summary', '')}".lower()
    return any(k in blob for k in _PROMO_KEYWORDS)


def _select_generic_news(
    items: list[dict[str, Any]],
    count: int = 3,
    exclude_keys: set[str] | None = None,
    allow_seen_fallback: bool = False,
) -> list[dict[str, Any]]:
    non_promo = [it for it in items if not _is_promo_pr(it)]
    pool = non_promo if len(non_promo) >= count else items

    if exclude_keys:
        unseen = [it for it in pool if not is_item_seen(it, exclude_keys)]
        if unseen or not allow_seen_fallback:
            pool = unseen

    def score(it: dict[str, Any]) -> tuple[int, int, int, str]:
        is_unseen = 0 if is_item_seen(it, exclude_keys) else 1
        title = (it.get("title") or "").lower()
        summary = (it.get("summary") or "").strip()
        high_signal = (
            1
            if any(
                k in title
                for k in (
                    "bitcoin",
                    "btc",
                    "etf",
                    "fed",
                    "sec",
                    "ecb",
                    "xrp",
                    "eth",
                    "delist",
                    "rate",
                    "inflation",
                    "unlock",
                    "crypto",
                    "stablecoin",
                    "cftc",
                    "occ",
                    "coinbase",
                    "ripple",
                    "digital euro",
                    "fednow",
                    "binance",
                    "solana",
                )
            )
            else 0
        )
        good_sum = 1 if len(summary) >= 60 else 0
        date_key = str(it.get("date") or it.get("published_date") or "")
        return (is_unseen, high_signal, good_sum, date_key)

    ranked = sorted(pool, key=score, reverse=True)
    chosen: list[dict[str, Any]] = []
    chosen_keys: set[str] = set()
    for it in ranked:
        if len(chosen) >= count:
            break
        if not is_item_seen(it, chosen_keys):
            chosen.append(it)
            chosen_keys.update(item_dedup_keys(it))
    return chosen


def _infer_preset_and_domain(json_path: Path, preset_arg: str) -> tuple[str, str]:
    low = str(json_path).lower()
    if preset_arg and preset_arg != "auto":
        domain = (
            "crypto"
            if "signal" in preset_arg or "crypto" in preset_arg
            else ("hessen" if "hessen" in preset_arg else "general")
        )
        return preset_arg, domain
    if "smartsignalhub" in low or "bitcoin" in low:
        return "smartsignalhub", "crypto"
    if "hessen_aktuell" in low:
        return "hessen_aktuell", "hessen"
    if "checkpoint" in low:
        return "checkpoint_kassel", "general"
    return "hessen_aktuell", "general"


def _resolve_locale_copy(
    dt: datetime,
    detected_lang: str,
    domain_style: str,
    preset: dict[str, Any],
    resolved_preset: str,
    selected_count: int,
) -> dict[str, str]:
    display_brand = preset.get("name") or preset.get("brand_name") or resolved_preset
    if detected_lang == "de":
        date_badge = dt.strftime("%d.%m.%Y")
        return {
            "date_badge": date_badge,
            "date_spoken": f"{dt.day}. {GERMAN_MONTHS[dt.month]}",
            "intro_badge": f"TAGESÜBERBLICK · {date_badge}",
            "intro_sub": f"{selected_count} aktuelle Meldungen aus Hessen"
            if domain_style == "hessen"
            else f"{selected_count} aktuelle Meldungen",
            "outro_badge": "MEHR INFOS",
            "outro_title": "Alle Details & Quellen",
            "outro_body": f"Tägliche Updates auf {display_brand}.",
            "source_prefix": "Quelle",
        }
    date_badge = dt.strftime("%b %d, %Y").upper()
    return {
        "date_badge": date_badge,
        "date_spoken": f"{ENGLISH_MONTHS[dt.month]} {dt.day}",
        "intro_badge": f"DAILY BRIEFING · {date_badge}",
        "intro_sub": f"{selected_count} key market stories today"
        if domain_style == "crypto"
        else f"{selected_count} key stories today",
        "outro_badge": "STAY UPDATED",
        "outro_title": "Live Signals & Full News"
        if domain_style == "crypto"
        else "Full Stories & Sources",
        "outro_body": f"Daily intelligence and live dashboards on {display_brand}."
        if domain_style == "crypto"
        else f"Daily stories and sources on {display_brand}.",
        "source_prefix": "Source",
    }


_CRYPTO_BADGE_ASSETS = {
    "BITCOIN",
    "ETHEREUM",
    "XRP",
    "SOLANA",
    "CRYPTO",
    "DEFI",
    "STABLECOIN",
}
_CRYPTO_BADGE_TOPICS = {
    "NEWS",
    "MARKETS",
    "EXCHANGE",
    "REGULATION",
    "SECURITY",
    "ETF",
    "FLOWS",
    "MACRO",
    "INSTITUTION",
    "LAYER2",
    "RESEARCH",
    "FUTURES",
}


def _normalize_crypto_badge(raw_badge: str, title: str = "", summary: str = "") -> str:
    """Restrict crypto scene badges to clean whitelisted asset/topic labels (blocks LLM hallucinations)."""
    headline_low = (title or "").lower()
    blob = f"{title} {summary}".lower()

    has_btc = bool(re.search(r"\b(?:bitcoin|btc)\b", headline_low))
    has_eth = bool(re.search(r"\b(?:ethereum|eth)\b", headline_low))
    has_xrp = bool(re.search(r"\b(?:xrp|ripple)\b", headline_low))
    has_sol = bool(re.search(r"\b(?:solana|sol)\b", headline_low))

    inferred_asset = "CRYPTO"
    if has_eth and not has_btc:
        inferred_asset = "ETHEREUM"
    elif has_xrp and not has_btc:
        inferred_asset = "XRP"
    elif has_sol and not has_btc:
        inferred_asset = "SOLANA"
    elif has_btc:
        inferred_asset = "BITCOIN"

    inferred_topic = "NEWS"
    if re.search(
        r"\b(?:hack\w*|heist|exploit|stolen|breach|security|phishing|north korea)\b",
        blob,
    ):
        inferred_topic = "SECURITY"
    elif re.search(
        r"\b(?:occ|sec|cftc|senator\w*|lawmaker\w*|regulat\w*|charter|congress|lawsuit|policy|court)\b",
        blob,
    ):
        inferred_topic = "REGULATION"
    elif re.search(r"\b(?:etf|etfs)\b", blob):
        inferred_topic = "ETF"
    elif re.search(r"\b(?:futures|perps|perpetual|derivatives)\b", blob):
        inferred_topic = "FUTURES"
    elif re.search(
        r"\b(?:s&p|rating|risk assessment|risk score|research|report|survey)\b", blob
    ):
        inferred_topic = "RESEARCH"
    elif re.search(r"\b(?:outflow\w*|inflow\w*|whale\w*|flows)\b", blob):
        inferred_topic = "FLOWS"
    elif re.search(
        r"\b(?:exchange\w*|coinbase|binance|upbit|kraken|okx|bybit)\b", blob
    ):
        inferred_topic = "EXCHANGE"
    elif re.search(r"\b(?:layer\s*2|l2|arbitrum|optimism|base|rollup)\b", blob):
        inferred_topic = "LAYER2"

    parts = [
        p.strip().upper() for p in re.split(r"[·|/\-]", raw_badge or "") if p.strip()
    ]
    raw_asset = parts[0] if parts and parts[0] in _CRYPTO_BADGE_ASSETS else None
    raw_topic = (
        parts[1] if len(parts) >= 2 and parts[1] in _CRYPTO_BADGE_TOPICS else None
    )

    if inferred_asset != "CRYPTO":
        asset = inferred_asset
    else:
        asset = raw_asset or "CRYPTO"

    if raw_topic and (raw_topic != "LAYER2" or inferred_topic == "LAYER2"):
        topic = raw_topic
    else:
        topic = inferred_topic

    return f"{asset} · {topic}"[:36]


def _crypto_fallback_prompt(item: dict[str, Any]) -> str:
    """Return a varied, subject-matched English fallback prompt when crypto image_prompt is missing."""
    blob = f"{item.get('title', '')} {item.get('summary', '')}".lower()
    if re.search(r"\b(?:hack\w*|heist|exploit|stolen|breach|security)\b", blob):
        return "Empty dark high-security data center server corridor with glowing steel racks and subtle blue-red status lights, 35mm editorial photo"
    if re.search(
        r"\b(?:occ|sec|cftc|senator\w*|lawmaker\w*|regulat\w*|charter|congress|court)\b",
        blob,
    ):
        return "Grand neoclassical government financial institution facade at dusk, wet stone steps reflecting warm streetlights, empty plaza, 35mm architectural photo"
    if re.search(
        r"\b(?:exchange\w*|futures|perps|coinbase|binance|upbit|kraken)\b", blob
    ):
        return "Empty modern financial district skyscraper canyon at twilight blue hour with smooth traffic light trails on wet asphalt, 35mm architectural photo"
    if re.search(r"\b(?:outflow\w*|inflow\w*|whale\w*|vault|reserve|gold)\b", blob):
        return "Macro close-up of a heavy brushed-steel bank vault door slightly ajar with warm rim lighting in an empty chamber, 35mm editorial photo"
    return "Sleek golden metallic bitcoin sculpture on dark obsidian stone with soft emerald rim light, macro editorial photography"


def _generate_story_images(
    selected: list[dict[str, Any]],
    stories_by_idx: dict[int, dict[str, Any]],
    stage_dir: Path,
    domain_style: str,
    fmt: str,
    image_steps: int,
    seed_base: int,
) -> None:
    intro_prompt = (
        "Minimalist sleek dark financial district glass skyline at twilight blue hour, subtle calm deep navy sky negative space, clean architectural photography, no text, no logos"
        if domain_style == "crypto"
        else "Minimalist moody blue-hour skyline of a modern German city in Hesse at dusk, calm deep navy evening sky, soft subtle warm lights in the distance, clean editorial photography, no text"
    )
    img_jobs: list[tuple[str, Path]] = [
        (intro_prompt, stage_dir / "scene_00_intro.png")
    ]
    for i, item in enumerate(selected, start=1):
        st = stories_by_idx.get(i, {})
        img_prompt = (st.get("image_prompt") or "").strip()
        if not img_prompt:
            if domain_style == "crypto":
                img_prompt = _crypto_fallback_prompt(item)
            else:
                city = item.get("city", "Hessen")
                img_prompt = f"Empty modern clean German city street in {city}, warm natural daylight, European architecture, editorial photography"
        img_jobs.append((img_prompt, stage_dir / f"scene_{i:02d}_story.png"))
    generate_images_batch(img_jobs, fmt=fmt, steps=image_steps, seed_base=seed_base)


def _build_remotion_scenes(
    selected: list[dict[str, Any]],
    script: dict[str, Any],
    stories_by_idx: dict[int, dict[str, Any]],
    locale: dict[str, str],
    preset: dict[str, Any],
    resolved_preset: str,
    domain_style: str,
    resolved_voice: str,
    stage_dir: Path,
    run_id: str,
    fps: int,
) -> list[dict[str, Any]]:
    # Hook-First opening: start directly at t=0.0s on Story #1 (no slow TV intro card killing Shorts retention)
    scenes: list[dict[str, Any]] = []

    for i, item in enumerate(selected, start=1):
        st = stories_by_idx.get(i, {})
        if domain_style == "hessen":
            city = (item.get("city") or "Hessen").strip()
            topic_raw = (item.get("topic") or "Politics").strip()
            topic_de = TOPIC_LABEL_DE.get(topic_raw.lower(), "AKTUELL")
            badge = f"{city.upper()} · {topic_de}"[:36]
        elif domain_style == "crypto":
            badge = _normalize_crypto_badge(
                str(st.get("badge") or ""),
                title=str(st.get("headline") or item.get("title") or ""),
                summary=str(st.get("card_summary") or item.get("summary") or ""),
            )
        else:
            src_lbl = (
                (item.get("source") or item.get("source_name") or "MARKET")
                .strip()
                .upper()
            )
            badge = (st.get("badge") or src_lbl).strip().upper()[:36]

        headline = (st.get("headline") or item.get("title") or "").strip()
        raw_card_summary = (st.get("card_summary") or "").strip()
        if len(raw_card_summary) < 18 or raw_card_summary in {
            "-",
            "—",
            "–",
            "...",
            "N/A",
        }:
            raw_card_summary = (
                item.get("summary") or st.get("voiceover") or ""
            ).strip()
        card_summary = _truncate_sentences(raw_card_summary, max_chars=175)
        vo = (st.get("voiceover") or f"{headline}. {card_summary}").strip()
        source_name = (
            item.get("source_name") or item.get("source") or "Verified Feed"
        ).strip()

        tts_res = synthesize_local_piper(
            vo, stage_dir / f"audio_{i:02d}.wav", voice_id=resolved_voice
        )
        dur = max(tts_res.duration_sec + 0.65, 4.5)
        scenes.append(
            {
                "kind": "card",
                "badge": badge,
                "title": headline,
                "body": card_summary,
                "source": f"{locale['source_prefix']}: {source_name}",
                "imagePrompt": (st.get("image_prompt") or "").strip(),
                "mediaFile": f"{run_id}/scene_{i:02d}_story.png",
                "audioFile": f"{run_id}/audio_{i:02d}.wav",
                "durationFrames": math.ceil(dur * fps),
                "zoomDirection": "out" if i % 2 == 0 else "in",
                "subtitles": _build_word_karaoke_chunks(vo, tts_res.duration_sec),
            }
        )

    outro_vo = (script.get("outro_voiceover") or locale["outro_body"]).strip()
    outro_wav = synthesize_local_piper(
        outro_vo, stage_dir / "audio_99.wav", voice_id=resolved_voice
    )
    outro_dur = max(outro_wav.duration_sec + 0.65, 3.2)
    scenes.append(
        {
            "kind": "outro",
            "badge": locale["outro_badge"],
            "title": locale["outro_title"],
            "body": locale["outro_body"],
            "source": preset.get("website") or "",
            "mediaFile": f"{run_id}/scene_00_intro.png",
            "audioFile": f"{run_id}/audio_99.wav",
            "durationFrames": math.ceil(outro_dur * fps),
            "zoomDirection": "out",
            "subtitles": _build_word_karaoke_chunks(outro_vo, outro_wav.duration_sec),
        }
    )
    return scenes


def _render_remotion_artifacts(
    props_json: Path,
    out_thumb: Path,
    out_mp4: Path,
    stage_dir: Path,
    keep_stage_files: bool,
) -> None:
    print(f"[remotion] Rendering cover thumbnail -> {out_thumb}", flush=True)
    try:
        still_cmd = [
            "npx",
            "remotion",
            "still",
            "src/index.ts",
            "ReelCover",
            str(out_thumb),
            f"--props={props_json}",
            "--gl=egl",
        ]
        still_proc = subprocess.run(still_cmd, cwd=str(REMOTION_DIR))
        if still_proc.returncode != 0:
            print(
                f"[remotion] Warning: thumbnail render exited with {still_proc.returncode}",
                flush=True,
            )

        print(f"[remotion] Rendering animated video -> {out_mp4}", flush=True)
        cmd = [
            "npx",
            "remotion",
            "render",
            "src/index.ts",
            "HessenReel",
            str(out_mp4),
            f"--props={props_json}",
            "--concurrency=10",
            "--jpeg-quality=85",
            "--gl=egl",
        ]
        proc = subprocess.run(cmd, cwd=str(REMOTION_DIR))
        if proc.returncode != 0:
            raise RuntimeError(
                f"Remotion render failed with exit code {proc.returncode}"
            )
    finally:
        if not keep_stage_files and stage_dir.exists():
            shutil.rmtree(stage_dir, ignore_errors=True)


def run_animated_from_json(
    json_path: Path,
    preset_name: str = "auto",
    lang: str = "auto",
    count: int = 3,
    fmt: str = "9:16",
    voice_id: str = "auto",
    music: str = "auto",
    ollama_model: str | None = None,
    image_steps: int = DEFAULT_IMAGE_STEPS,
    show_subtitles: bool = True,
    ignore_history: bool = False,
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

    actual_day = (
        data.get("day_iso") if isinstance(data, dict) else None
    ) or datetime.now().strftime("%Y-%m-%d")
    try:
        dt = datetime.strptime(actual_day, "%Y-%m-%d")
    except ValueError:
        dt = datetime.now()
        actual_day = dt.strftime("%Y-%m-%d")

    seen_keys = set() if ignore_history else load_seen_keys(resolved_preset)
    selected = (
        _select_diverse_news(
            items_all, count=count, exclude_keys=seen_keys, max_police=1
        )
        if domain_style == "hessen"
        else _select_generic_news(items_all, count=count, exclude_keys=seen_keys)
    )
    if domain_style != "hessen" and len(selected) < count and not ignore_history:
        # Top up from unseen stories in the previous 3 daily JSON files in the same folder
        chosen_keys = set(seen_keys)
        for it in selected:
            chosen_keys.update(item_dedup_keys(it))
        prev_files = sorted(
            (
                p
                for p in src_path.parent.glob("news_items_*.json")
                if p.name < src_path.name
            ),
            reverse=True,
        )[:3]
        for prev_path in prev_files:
            if len(selected) >= count:
                break
            try:
                prev_raw = json.loads(prev_path.read_text(encoding="utf-8"))
                prev_items = (
                    prev_raw.get("items", [])
                    if isinstance(prev_raw, dict)
                    else prev_raw
                )
                extra = _select_generic_news(
                    prev_items, count=count - len(selected), exclude_keys=chosen_keys
                )
                for it in extra:
                    selected.append(it)
                    chosen_keys.update(item_dedup_keys(it))
            except Exception:
                continue
    if not selected:
        if not ignore_history:
            raise NoFreshNewsError(
                f"No fresh unseen items in {src_path.name} (or last 3 days) — skipping duplicate video."
            )
        raise ValueError(f"No eligible items available in {src_path}")

    detected_lang = (
        detect_language_from_items(selected)
        if lang == "auto"
        else lang.lower().split("-")[0]
    )
    resolved_voice = (
        default_piper_voice_for_lang(detected_lang) if voice_id == "auto" else voice_id
    )
    locale = _resolve_locale_copy(
        dt, detected_lang, domain_style, preset, resolved_preset, len(selected)
    )

    print(
        f"[pipeline] Input={src_path.name} | Preset={resolved_preset} | Lang={detected_lang.upper()} | Voice={resolved_voice}",
        flush=True,
    )

    script = rewrite_news_to_script(
        selected,
        date_spoken=locale["date_spoken"],
        lang=detected_lang,
        brand_name=preset.get("name") or preset.get("brand_name") or resolved_preset,
        domain_style=domain_style,
        model=ollama_model,
    )
    stories_by_idx = {
        int(s.get("index", i + 1)): s for i, s in enumerate(script.get("stories", []))
    }

    run_id = f"run_{resolved_preset}_{actual_day}_{datetime.now().strftime('%H%M%S')}"
    stage_dir = REMOTION_DIR / "public" / run_id
    stage_dir.mkdir(parents=True, exist_ok=True)

    logo_rel = ""
    logo_src = Path(preset.get("logo_path") or "")
    if logo_src.exists() and logo_src.is_file():
        shutil.copy2(logo_src, stage_dir / "logo.png")
        logo_rel = f"{run_id}/logo.png"

    music_src = resolve_music_track(preset, resolved_preset, music, dt)
    music_rel, music_vol = stage_music_bed(music_src, stage_dir, run_id)

    seed_base = (int(dt.strftime("%Y%m%d")) + len(resolved_preset) * 37) % 10000
    _generate_story_images(
        selected, stories_by_idx, stage_dir, domain_style, fmt, image_steps, seed_base
    )

    remotion_scenes = _build_remotion_scenes(
        selected,
        script,
        stories_by_idx,
        locale,
        preset,
        resolved_preset,
        domain_style,
        resolved_voice,
        stage_dir,
        run_id,
        fps,
    )
    first_card = next((s for s in remotion_scenes if s.get("kind") == "card"), None)
    cover_hook = (first_card.get("title") or "").strip() if first_card else ""
    visual = resolve_daily_visual_recipe(domain_style, dt, preset["theme"])
    print(
        f"[visual] Layout={visual['layoutVariant']} | Subtitles={visual['subtitleStyle']} | "
        f"Transition={visual['transitionStyle']} | Accent={visual['theme']['accent']}",
        flush=True,
    )

    props = {
        "brandName": preset.get("brand_name", resolved_preset.upper()),
        "dateLabel": locale["date_badge"],
        "website": preset.get("website", ""),
        "logoFile": logo_rel,
        "coverHook": cover_hook,
        "layoutVariant": visual["layoutVariant"],
        "subtitleStyle": visual["subtitleStyle"],
        "transitionStyle": visual["transitionStyle"],
        "storyCounterPrefix": visual["storyCounterPrefix"],
        "musicFile": music_rel,
        "musicVolume": music_vol,
        "showSubtitles": show_subtitles,
        "fps": fps,
        "width": width,
        "height": height,
        "theme": visual["theme"],
        "scenes": remotion_scenes,
    }

    out_dir = DEFAULT_OUTPUT_ROOT / f"{resolved_preset}_animated" / actual_day
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{resolved_preset}_{actual_day}_{detected_lang}_{fmt.replace(':', 'x')}"
    out_mp4 = out_dir / f"{stem}.mp4"
    out_srt = out_dir / f"{stem}.srt"
    out_thumb = out_dir / f"{stem}_thumbnail.png"
    out_caption = out_dir / f"{stem}_caption.txt"
    props_json = out_dir / f"{stem}_props.json"
    props_json.write_text(
        json.dumps(props, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    _write_master_srt(remotion_scenes, fps=fps, out_srt=out_srt)
    _write_upload_caption(
        out_txt=out_caption,
        brand_name=preset.get("name") or preset.get("brand_name") or resolved_preset,
        date_badge=locale["date_badge"],
        website=preset.get("website", ""),
        lang=detected_lang,
        domain_style=domain_style,
        remotion_scenes=remotion_scenes,
        music_attribution=get_music_attribution(music_src),
    )

    saved_assets_dir = out_dir / "assets"
    if saved_assets_dir.exists():
        shutil.rmtree(saved_assets_dir, ignore_errors=True)
    shutil.copytree(stage_dir, saved_assets_dir)

    _render_remotion_artifacts(
        props_json, out_thumb, out_mp4, stage_dir, keep_stage_files
    )

    if not ignore_history:
        record_posted_items(resolved_preset, selected, day_iso=actual_day)

    print(
        f"[remotion] ALL DONE in {time.time() - t_total:.1f}s -> {out_mp4}", flush=True
    )
    print(f"[remotion] THUMBNAIL: {out_thumb}", flush=True)
    print(f"[remotion] SRT:       {out_srt}", flush=True)
    print(f"[remotion] CAPTION:   {out_caption}", flush=True)
    return out_mp4


def run_full_local_hessen_reel(
    day_iso: str | None = None,
    count: int = 3,
    fmt: str = "9:16",
    voice_id: str = "auto",
    music: str = "auto",
    ollama_model: str | None = None,
    image_steps: int = DEFAULT_IMAGE_STEPS,
    show_subtitles: bool = True,
    ignore_history: bool = False,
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
        music=music,
        ollama_model=ollama_model,
        image_steps=image_steps,
        show_subtitles=show_subtitles,
        ignore_history=ignore_history,
        keep_stage_files=keep_stage_files,
    )
