#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

STUDIO_ROOT = Path(__file__).resolve().parent
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

from adapters.hessen_aktuell import build_jobs_project, build_news_project
from engine.renderer import render_project
from engine.schema import VideoProject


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

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
