#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

STUDIO_ROOT = Path(__file__).resolve().parent
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

from adapters.hessen_aktuell import build_jobs_project, build_news_project  # noqa: E402
from engine.renderer import render_project  # noqa: E402
from engine.schema import VideoProject  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Universal Video Studio CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_render = sub.add_parser("render", help="Render a VideoProject JSON file to MP4")
    p_render.add_argument("json_path", type=Path, help="Path to scenes JSON file")
    p_render.add_argument("--threads", type=int, default=6, help="FFmpeg thread budget (default: 6)")

    p_hessen = sub.add_parser("hessen", help="Generate & render a Hessen Aktuell video")
    p_hessen.add_argument("--mode", choices=["news", "jobs"], default="news")
    p_hessen.add_argument("--date", default=None, help="YYYY-MM-DD for news mode (default: latest)")
    p_hessen.add_argument("--count", type=int, default=3, help="Number of items (default: 3)")
    p_hessen.add_argument("--format", choices=["9:16", "16:9", "1:1"], default="9:16")
    p_hessen.add_argument("--voice", default=None, help="Override edge-tts voice ID")
    p_hessen.add_argument("--save-json", type=Path, default=None, help="Save generated scenes JSON")
    p_hessen.add_argument("--no-render", action="store_true", help="Only generate scenes JSON")
    p_hessen.add_argument("--threads", type=int, default=6)

    p_anim = sub.add_parser(
        "hessen-animated",
        help="Full 100% local animated reel: Ollama script + GTX 1070 AI art + Piper voice + Remotion",
    )
    p_anim.add_argument("--date", default=None, help="YYYY-MM-DD (default: latest)")
    p_anim.add_argument("--count", type=int, default=3)
    p_anim.add_argument("--format", choices=["9:16", "16:9", "1:1"], default="9:16")
    p_anim.add_argument("--voice", default="auto")
    p_anim.add_argument("--music", default="auto", help="Background music path, 'auto' (S:\\Video_Studio\\music), or 'none'")
    p_anim.add_argument("--model", default=None, help="Override Ollama model name")
    p_anim.add_argument("--steps", type=int, default=20, help="Stable Diffusion steps")
    p_anim.add_argument("--no-subtitles", action="store_true", help="Disable burned-in subtitles (still exports .srt)")
    p_anim.add_argument("--ignore-history", action="store_true", help="Do not skip or record posted_history.json")
    p_anim.add_argument("--keep-stage", action="store_true")

    p_jobs = sub.add_parser(
        "hessen-jobs-animated",
        help="Full 100% local animated Hessen Jobs reel from jobs_latest.json",
    )
    p_jobs.add_argument("--count", type=int, default=3)
    p_jobs.add_argument("--format", choices=["9:16", "16:9", "1:1"], default="9:16")
    p_jobs.add_argument("--voice", default="auto")
    p_jobs.add_argument("--music", default="auto", help="Background music path, 'auto' (S:\\Video_Studio\\music), or 'none'")
    p_jobs.add_argument("--model", default=None, help="Override Ollama model name")
    p_jobs.add_argument("--steps", type=int, default=20, help="Stable Diffusion steps")
    p_jobs.add_argument("--no-subtitles", action="store_true", help="Disable burned-in subtitles (still exports .srt)")
    p_jobs.add_argument("--ignore-history", action="store_true", help="Do not skip or record posted_history.json")
    p_jobs.add_argument("--keep-stage", action="store_true")

    p_from = sub.add_parser(
        "from-json",
        help="Generate & render 100% local animated video from ANY news_items_*.json (auto-detects language & brand)",
    )
    p_from.add_argument("json_path", type=Path, help="Path to any news_items_*.json file")
    p_from.add_argument("--preset", default="auto", help="Preset name or 'auto' (default: auto)")
    p_from.add_argument("--lang", default="auto", choices=["auto", "de", "en"], help="Language or 'auto' from file")
    p_from.add_argument("--count", type=int, default=3)
    p_from.add_argument("--format", choices=["9:16", "16:9", "1:1"], default="9:16")
    p_from.add_argument("--voice", default="auto", help="Local voice ID or 'auto'")
    p_from.add_argument("--music", default="auto", help="Background music path, 'auto' (S:\\Video_Studio\\music), or 'none'")
    p_from.add_argument("--model", default=None, help="Override Ollama model")
    p_from.add_argument("--steps", type=int, default=20)
    p_from.add_argument("--no-subtitles", action="store_true", help="Disable burned-in subtitles (still exports .srt)")
    p_from.add_argument("--ignore-history", action="store_true", help="Do not skip or record posted_history.json")
    p_from.add_argument("--keep-stage", action="store_true")

    args = parser.parse_args()

    if args.command == "render":
        project = VideoProject.from_json_file(args.json_path)
        result = render_project(project, threads=args.threads)
        print(f"VIDEO_OK: {result.video_path}")
        print(f"DURATION: {result.duration_sec:.2f}s")
        if result.srt_path:
            print(f"SRT: {result.srt_path}")
        print(f"METADATA: {result.metadata_path}")
        return 0

    if args.command == "hessen":
        if args.mode == "news":
            project = build_news_project(day_iso=args.date, count=args.count, fmt=args.format, voice=args.voice)
        else:
            project = build_jobs_project(count=args.count, fmt=args.format, voice=args.voice)

        if args.save_json:
            project.save_json(args.save_json)
            print(f"SCENES_JSON_SAVED: {args.save_json}")

        if args.no_render:
            return 0

        result = render_project(project, threads=args.threads)
        print(f"VIDEO_OK: {result.video_path}")
        print(f"DURATION: {result.duration_sec:.2f}s")
        if result.srt_path:
            print(f"SRT: {result.srt_path}")
        print(f"METADATA: {result.metadata_path}")
        return 0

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
