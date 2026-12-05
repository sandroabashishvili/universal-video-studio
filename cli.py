#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

STUDIO_ROOT = Path(__file__).resolve().parent
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

from engine.image_gen import DEFAULT_IMAGE_STEPS  # noqa: E402


def _add_common_render_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--count", type=int, default=3)
    parser.add_argument("--format", choices=["9:16", "16:9", "1:1"], default="9:16")
    parser.add_argument("--voice", default="auto", help="Local voice ID or 'auto'")
    parser.add_argument("--music", default="auto", help="Background music path, 'auto' (S:\\Video_Studio\\music), or 'none'")
    parser.add_argument("--model", default=None, help="Override Ollama model name")
    parser.add_argument("--steps", type=int, default=DEFAULT_IMAGE_STEPS, help="Stable Diffusion steps")
    parser.add_argument("--no-subtitles", action="store_true", help="Disable burned-in subtitles (still exports .srt)")
    parser.add_argument("--ignore-history", action="store_true", help="Do not skip or record posted_history.json")
    parser.add_argument("--keep-stage", action="store_true")


def main() -> int:
    parser = argparse.ArgumentParser(description="Universal 100% Local Video Studio CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_anim = sub.add_parser(
        "hessen-animated",
        help="Full 100% local animated Hessen News reel (Ollama + GTX 1070 + Kokoro + Remotion)",
    )
    p_anim.add_argument("--date", default=None, help="YYYY-MM-DD (default: latest)")
    _add_common_render_args(p_anim)

    p_jobs = sub.add_parser(
        "hessen-jobs-animated",
        help="Full 100% local animated Hessen Jobs reel from jobs_latest.json",
    )
    _add_common_render_args(p_jobs)

    p_from = sub.add_parser(
        "from-json",
        help="Generate & render 100% local animated video from ANY news_items_*.json (auto-detects language & brand)",
    )
    p_from.add_argument("json_path", type=Path, help="Path to any news_items_*.json file")
    p_from.add_argument("--preset", default="auto", help="Preset name or 'auto' (default: auto)")
    p_from.add_argument("--lang", default="auto", choices=["auto", "de", "en"], help="Language or 'auto' from file")
    _add_common_render_args(p_from)

    args = parser.parse_args()

    if args.command == "hessen-animated":
        from engine.remotion_pipeline import run_full_local_hessen_reel

        out_mp4 = run_full_local_hessen_reel(
            day_iso=args.date,
            count=args.count,
            fmt=args.format,
            voice_id=args.voice,
            music=args.music,
            ollama_model=args.model,
            image_steps=args.steps,
            show_subtitles=not args.no_subtitles,
            ignore_history=args.ignore_history,
            keep_stage_files=args.keep_stage,
        )
        print(f"ANIMATED_VIDEO_OK: {out_mp4}")
        return 0

    if args.command == "hessen-jobs-animated":
        from engine.jobs_pipeline import run_full_local_hessen_jobs_reel

        out_mp4 = run_full_local_hessen_jobs_reel(
            count=args.count,
            fmt=args.format,
            voice_id=args.voice,
            music=args.music,
            ollama_model=args.model,
            image_steps=args.steps,
            show_subtitles=not args.no_subtitles,
            ignore_history=args.ignore_history,
            keep_stage_files=args.keep_stage,
        )
        print(f"ANIMATED_VIDEO_OK: {out_mp4}")
        return 0

    if args.command == "from-json":
        from engine.remotion_pipeline import run_animated_from_json

        out_mp4 = run_animated_from_json(
            json_path=args.json_path,
            preset_name=args.preset,
            lang=args.lang,
            count=args.count,
            fmt=args.format,
            voice_id=args.voice,
            music=args.music,
            ollama_model=args.model,
            image_steps=args.steps,
            show_subtitles=not args.no_subtitles,
            ignore_history=args.ignore_history,
            keep_stage_files=args.keep_stage,
        )
        print(f"ANIMATED_VIDEO_OK: {out_mp4}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
