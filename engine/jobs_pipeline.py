from __future__ import annotations

import json
import math
import re
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from adapters.hessen_aktuell import (
    GERMAN_MONTHS,
    JOBS_DATA_FILE,
    _clean_job_title_for_speech,
    _parse_deadline_date,
    _select_diverse_jobs,
    _truncate_sentences,
)
from engine.audio_bed import get_music_attribution, resolve_music_track, stage_music_bed
from engine.captions import (
    _build_word_karaoke_chunks,
    _write_master_srt,
    _write_upload_caption,
)
from engine.history import load_seen_keys, record_posted_items
from engine.image_gen import DEFAULT_IMAGE_STEPS, generate_images_batch
from engine.remotion_pipeline import REMOTION_DIR, _render_remotion_artifacts
from engine.schema import DEFAULT_OUTPUT_ROOT, FORMAT_DIMENSIONS, load_preset
from engine.scriptwriter import direct_job_visual_prompts
from engine.tts_local import default_piper_voice_for_lang, synthesize_local_piper
from engine.visual_style import resolve_daily_visual_recipe


def _format_spoken_german_date(raw: str) -> str:
    dl = _parse_deadline_date(raw)
    if dl is None:
        return ""
    return f"{dl.day}. {GERMAN_MONTHS[dl.month]}"


def _format_job_voiceover(
    location: str,
    employer: str,
    spoken_title: str,
    dept: str,
    deadline_spoken: str,
    pay: str,
) -> str:
    """Build natural German voiceover without repeating the city name."""
    emp = (employer or "Öffentlicher Dienst").strip()
    emp_low = emp.lower()
    if emp_low.startswith(("die ", "der ", "das ")):
        emp_phrase = emp
    elif emp_low.startswith(
        (
            "stadt ",
            "universitätsstadt ",
            "landeshauptstadt ",
            "wissenschaftsstadt ",
            "gemeinde ",
            "hochschule ",
            "universität ",
        )
    ):
        emp_phrase = f"Die {emp}"
    elif emp_low.startswith(("landkreis ", "magistrat ")):
        emp_phrase = f"Der {emp}"
    elif emp_low.startswith(("land ", "amt ", "ministerium ")):
        emp_phrase = f"Das {emp}"
    else:
        emp_phrase = emp

    loc = (location or "").strip()
    if loc and loc.lower() not in emp_low:
        emp_mid = emp_phrase[0].lower() + emp_phrase[1:] if emp_phrase.startswith(("Die ", "Der ", "Das ")) else emp_phrase
        opening = f"In {loc} sucht {emp_mid} aktuell: {spoken_title}."
    else:
        opening = f"{emp_phrase} sucht aktuell: {spoken_title}."

    vo_parts = [opening]
    if dept:
        vo_parts.append(f"Im Bereich {dept}.")
    if deadline_spoken:
        vo_parts.append(f"Bewerbungen sind noch bis zum {deadline_spoken} möglich.")
    elif pay:
        vo_parts.append(f"Die Vergütung erfolgt nach {pay}.")
    return " ".join(vo_parts)


def _build_job_scenes(
    selected: list[dict[str, Any]],
    img_jobs: list[tuple[str, Path]],
    date_badge: str,
    date_spoken: str,
    jobs_website: str,
    resolved_voice: str,
    stage_dir: Path,
    run_id: str,
    fps: int,
) -> list[dict[str, Any]]:
    # Hook-First opening: start directly at t=0.0s on Job #1 so Shorts viewers get immediate value
    scenes: list[dict[str, Any]] = []

    for i, job in enumerate(selected, start=1):
        location = (job.get("location") or "Hessen").strip()
        raw_title = (job.get("title") or "Stellenangebot").strip()
        title_display = re.sub(
            r"\s*([:*_])\s*(in|innen|r)\b", r"\1\2", raw_title, flags=re.IGNORECASE
        )
        employer = (job.get("employer") or "Öffentlicher Dienst").strip()
        dept = (job.get("department") or "").strip()
        pay = (job.get("pay_grade") or "").strip()
        deadline_raw = (job.get("deadline") or "").strip()
        source_name = (job.get("source_name") or employer).strip()

        meta_parts = [employer]
        if dept:
            meta_parts.append(dept)
        if pay:
            meta_parts.append(f"Vergütung: {pay}")
        if deadline_raw:
            meta_parts.append(f"Frist: {deadline_raw}")
        card_body = " · ".join(meta_parts)

        spoken_title = _clean_job_title_for_speech(title_display)
        deadline_spoken = _format_spoken_german_date(deadline_raw)
        vo = _format_job_voiceover(
            location=location,
            employer=employer,
            spoken_title=spoken_title,
            dept=dept,
            deadline_spoken=deadline_spoken,
            pay=pay,
        )

        tts_res = synthesize_local_piper(
            vo, stage_dir / f"audio_{i:02d}.wav", voice_id=resolved_voice
        )
        dur = max(tts_res.duration_sec + 0.65, 4.5)
        scenes.append(
            {
                "kind": "card",
                "badge": f"{location.upper()} · STELLENANGEBOT"[:36],
                "title": _truncate_sentences(title_display, max_chars=96),
                "body": _truncate_sentences(card_body, max_chars=175),
                "source": f"Quelle: {source_name}",
                "imagePrompt": img_jobs[i][0],
                "mediaFile": f"{run_id}/scene_{i:02d}_story.png",
                "audioFile": f"{run_id}/audio_{i:02d}.wav",
                "durationFrames": math.ceil(dur * fps),
                "zoomDirection": "out" if i % 2 == 0 else "in",
                "subtitles": _build_word_karaoke_chunks(vo, tts_res.duration_sec),
            }
        )

    outro_vo = "Jeden Morgen neue Jobs im öffentlichen Dienst in Hessen. Abonniere für das nächste Update und klick den Link im Profil!"
    outro_wav = synthesize_local_piper(
        outro_vo, stage_dir / "audio_99.wav", voice_id=resolved_voice
    )
    outro_dur = max(outro_wav.duration_sec + 0.65, 3.2)
    scenes.append(
        {
            "kind": "outro",
            "badge": "JETZT BEWERBEN",
            "title": "Alle Jobs & Bewerbungslinks",
            "body": "Geprüfte Stellenangebote im öffentlichen Dienst in Hessen.",
            "source": jobs_website,
            "mediaFile": f"{run_id}/scene_00_intro.png",
            "audioFile": f"{run_id}/audio_99.wav",
            "durationFrames": math.ceil(outro_dur * fps),
            "zoomDirection": "out",
            "subtitles": _build_word_karaoke_chunks(outro_vo, outro_wav.duration_sec),
        }
    )
    return scenes


def run_full_local_hessen_jobs_reel(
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
    """Render a 100% local animated Hessen Jobs Short from jobs_latest.json."""
    t_total = time.time()
    if not JOBS_DATA_FILE.exists():
        raise FileNotFoundError(f"Jobs JSON not found: {JOBS_DATA_FILE}")

    data = json.loads(JOBS_DATA_FILE.read_text(encoding="utf-8"))
    items_all = data.get("items", [])
    if not items_all:
        raise ValueError(f"No job items available in {JOBS_DATA_FILE}")

    dt = datetime.now()
    actual_day = dt.strftime("%Y-%m-%d")
    date_badge = dt.strftime("%d.%m.%Y")
    date_spoken = f"{dt.day}. {GERMAN_MONTHS[dt.month]}"
    total_open = int(data.get("count") or len(items_all))

    seen_keys = set() if ignore_history else load_seen_keys("hessen_jobs")
    selected = _select_diverse_jobs(
        items_all, count=count, exclude_keys=seen_keys, today_dt=dt, min_days_left=3
    )
    if not selected:
        raise ValueError(f"No active job items available in {JOBS_DATA_FILE}")

    preset = load_preset("hessen_aktuell")
    width, height = FORMAT_DIMENSIONS.get(fmt, (1080, 1920))
    fps = 30
    resolved_voice = (
        default_piper_voice_for_lang("de") if voice_id == "auto" else voice_id
    )
    jobs_website = f"{preset.get('website', 'sandro-abashishvili.de/hessen-aktuell').rstrip('/')}/jobs"

    print(
        f"[pipeline] Input={JOBS_DATA_FILE.name} | Preset=hessen_jobs | Lang=DE | Voice={resolved_voice} | TotalOpen={total_open}",
        flush=True,
    )

    directed = direct_job_visual_prompts(selected, model=ollama_model)

    run_id = f"run_hessen_jobs_{actual_day}_{datetime.now().strftime('%H%M%S')}"
    stage_dir = REMOTION_DIR / "public" / run_id
    stage_dir.mkdir(parents=True, exist_ok=True)

    logo_rel = ""
    logo_src = Path(preset.get("logo_path") or "")
    if logo_src.exists() and logo_src.is_file():
        shutil.copy2(logo_src, stage_dir / "logo.png")
        logo_rel = f"{run_id}/logo.png"

    music_src = resolve_music_track(preset, "hessen_aktuell", music, dt)
    music_rel, music_vol = stage_music_bed(music_src, stage_dir, run_id)

    intro_prompt = (
        "Minimalist moody blue-hour architectural view of a modern German civic building and plaza in Hesse at dusk, "
        "calm deep navy evening sky, subtle warm office window lights, clean editorial photography, no text"
    )
    img_jobs: list[tuple[str, Path]] = [
        (intro_prompt, stage_dir / "scene_00_intro.png")
    ]
    for i, job in enumerate(selected, start=1):
        city = (job.get("location") or "Hessen").strip()
        p = (
            directed.get(i)
            or f"Modern bright German municipal office interior in {city}, clean contemporary architecture, natural daylight, editorial photography, no text"
        )
        img_jobs.append((p, stage_dir / f"scene_{i:02d}_story.png"))

    seed_base = (int(dt.strftime("%Y%m%d")) + 709) % 10000
    generate_images_batch(img_jobs, fmt=fmt, steps=image_steps, seed_base=seed_base)

    remotion_scenes = _build_job_scenes(
        selected,
        img_jobs,
        date_badge,
        date_spoken,
        jobs_website,
        resolved_voice,
        stage_dir,
        run_id,
        fps,
    )
    first_card = next((s for s in remotion_scenes if s.get("kind") == "card"), None)
    raw_hook = (first_card.get("title") or "").strip() if first_card else ""
    from engine.captions import _short_job_hook

    clean_hook = _short_job_hook(raw_hook, max_len=44)
    cover_hook = (
        clean_hook
        if clean_hook
        else f"{len(selected)} neue Jobs im öffentlichen Dienst"
    )
    visual = resolve_daily_visual_recipe("hessen_jobs", dt, preset["theme"])
    print(
        f"[visual] Layout={visual['layoutVariant']} | Subtitles={visual['subtitleStyle']} | "
        f"Transition={visual['transitionStyle']} | Accent={visual['theme']['accent']}",
        flush=True,
    )

    props = {
        "brandName": "HESSEN AKTUELL · JOBS",
        "dateLabel": date_badge,
        "website": jobs_website,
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

    out_dir = DEFAULT_OUTPUT_ROOT / "hessen_jobs_animated" / actual_day
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"hessen_jobs_{actual_day}_de_{fmt.replace(':', 'x')}"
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
        brand_name="Hessen Aktuell · Jobs",
        date_badge=date_badge,
        website=jobs_website,
        lang="de",
        domain_style="hessen_jobs",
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
        record_posted_items("hessen_jobs", selected, day_iso=actual_day)

    print(
        f"[remotion] ALL DONE in {time.time() - t_total:.1f}s -> {out_mp4}", flush=True
    )
    print(f"[remotion] THUMBNAIL: {out_thumb}", flush=True)
    print(f"[remotion] SRT:       {out_srt}", flush=True)
    print(f"[remotion] CAPTION:   {out_caption}", flush=True)
    return out_mp4
