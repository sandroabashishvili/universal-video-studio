from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_MUSIC_DIR = Path("/mnt/s/Video_Studio/music")
DEFAULT_MUSIC_VOLUME = 0.07
RAW_FALLBACK_MUSIC_VOLUME = 0.04
_MUSIC_EXTS = {".mp3", ".wav", ".m4a", ".ogg"}


def resolve_music_track(
    preset: dict[str, Any],
    resolved_preset: str,
    music_arg: str | None,
    dt: datetime,
    music_dir: Path = DEFAULT_MUSIC_DIR,
) -> Path | None:
    """Resolve background music track from CLI flag, preset config, or local music pool."""
    arg = (music_arg or "auto").strip()
    if arg.lower() in {"none", "off", "false", "0"}:
        return None
    if arg.lower() != "auto":
        p = Path(arg).expanduser()
        return p if p.exists() and p.is_file() else None
    preset_music = (preset.get("music_path") or "").strip()
    if preset_music:
        p = Path(preset_music).expanduser()
        if p.exists() and p.is_file():
            return p
    if not music_dir.exists():
        return None
    tracks = sorted(
        f
        for f in music_dir.iterdir()
        if f.is_file() and f.suffix.lower() in _MUSIC_EXTS and f.stat().st_size > 4096
    )
    if not tracks:
        return None
    prefix = resolved_preset.split("_")[0].lower()
    matched = [f for f in tracks if prefix in f.stem.lower()]
    pool = matched or tracks
    offset = 1 if "jobs" in resolved_preset.lower() and len(pool) > 1 else 0
    return pool[(int(dt.strftime("%Y%m%d")) + offset) % len(pool)]


def get_music_attribution(music_src: Path | None) -> str:
    """Return optional CC-BY attribution credit from attributions.json beside music_src."""
    if music_src is None:
        return ""
    attr_file = music_src.parent / "attributions.json"
    if not attr_file.is_file():
        return ""
    try:
        data = json.loads(attr_file.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return str(data.get(music_src.name, "")).strip()
    except Exception:
        return ""
    return ""


def stage_music_bed(
    music_src: Path | None,
    stage_dir: Path,
    run_id: str,
) -> tuple[str, float]:
    """Normalize any background track to -16 LUFS with a vocal EQ pocket for subtle underscore."""
    if music_src is None:
        return "", DEFAULT_MUSIC_VOLUME

    dst_m4a = stage_dir / "bg_music.m4a"
    af = (
        "equalizer=f=2200:width_type=q:width=1.0:g=-4.5,"
        "lowpass=f=7500,"
        "loudnorm=I=-18:TP=-2:LRA=9"
    )
    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(music_src),
            "-vn",
            "-af",
            af,
            "-ar",
            "44100",
            "-ac",
            "2",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(dst_m4a),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if proc.returncode == 0 and dst_m4a.exists() and dst_m4a.stat().st_size > 4096:
        print(
            f"[pipeline] Background music: {music_src.name} (normalized -18 LUFS + vocal pocket, vol={DEFAULT_MUSIC_VOLUME})",
            flush=True,
        )
        return f"{run_id}/{dst_m4a.name}", DEFAULT_MUSIC_VOLUME

    dst_m4a.unlink(missing_ok=True)
    music_dst = stage_dir / f"bg_music{music_src.suffix.lower()}"
    shutil.copy2(music_src, music_dst)
    print(
        f"[pipeline] Background music: {music_src.name} (raw fallback, vol={RAW_FALLBACK_MUSIC_VOLUME})",
        flush=True,
    )
    return f"{run_id}/{music_dst.name}", RAW_FALLBACK_MUSIC_VOLUME
