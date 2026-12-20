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
    parser.add_argument(
        "--music",
        default="auto",
        help="Background music path, 'auto' (S:\\Video_Studio\\music), or 'none'",
    )
    parser.add_argument("--model", default=None, help="Override Ollama model name")
    parser.add_argument(
        "--steps", type=int, default=DEFAULT_IMAGE_STEPS, help="Stable Diffusion steps"
    )
    parser.add_argument(
        "--no-subtitles",
        action="store_true",
        help="Disable burned-in subtitles (still exports .srt)",
    )
    parser.add_argument(
        "--ignore-history",
        action="store_true",
        help="Do not skip or record posted_history.json",
    )
    parser.add_argument("--keep-stage", action="store_true")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Universal 100% Local Video Studio CLI"
    )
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
    p_from.add_argument(
        "json_path", type=Path, help="Path to any news_items_*.json file"
    )
    p_from.add_argument(
        "--preset", default="auto", help="Preset name or 'auto' (default: auto)"
    )
    p_from.add_argument(
        "--lang",
        default="auto",
        choices=["auto", "de", "en"],
        help="Language or 'auto' from file",
    )
    _add_common_render_args(p_from)

    p_yt = sub.add_parser(
        "youtube-upload",
        help="Authorize or automatically upload rendered videos to YouTube via official Data API v3",
    )
    p_yt.add_argument(
        "--auth",
        choices=["hessen", "smartsignalhub"],
        default=None,
        help="Run one-time OAuth login for a channel",
    )
    p_yt.add_argument(
        "--channel",
        choices=["hessen", "smartsignalhub"],
        default=None,
        help="Target YouTube channel",
    )
    p_yt.add_argument(
        "--all",
        action="store_true",
        help="Upload latest pending videos for ALL configured channels",
    )
    p_yt.add_argument(
        "--video",
        type=Path,
        default=None,
        help="Upload one specific MP4 file instead of auto-selecting latest",
    )
    p_yt.add_argument(
        "--privacy",
        choices=["private", "unlisted", "public"],
        default="public",
        help="YouTube privacy status (default: public)",
    )
    p_yt.add_argument(
        "--publish-at",
        default=None,
        help="Schedule public release at ISO-8601 UTC time (e.g. 2026-12-14T07:30:00Z); automatically sets privacy=private",
    )
    p_yt.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview title, tags, and files without uploading",
    )
    p_yt.add_argument(
        "--force",
        action="store_true",
        help="Re-upload even if already recorded in youtube_upload_history.json",
    )

    p_fb = sub.add_parser(
        "facebook-upload",
        help="Configure permanent Page tokens or upload rendered Reels to Facebook Pages via Meta Graph API",
    )
    p_fb.add_argument(
        "--setup",
        action="store_true",
        help="Interactive hidden-input setup for never-expiring Page tokens",
    )
    p_fb.add_argument(
        "--verify",
        action="store_true",
        help="Verify saved Facebook Page Access Tokens against Graph API",
    )
    p_fb.add_argument(
        "--page",
        choices=["hessen", "smartsignalhub"],
        default=None,
        help="Target Facebook Page",
    )
    p_fb.add_argument(
        "--all",
        action="store_true",
        help="Upload latest pending Reels for ALL configured Facebook Pages",
    )
    p_fb.add_argument(
        "--video",
        type=Path,
        default=None,
        help="Upload one specific MP4 file instead of auto-selecting latest",
    )
    p_fb.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview caption and files without uploading",
    )
    p_fb.add_argument(
        "--force",
        action="store_true",
        help="Re-upload even if already recorded in facebook_upload_history.json",
    )

    p_ig = sub.add_parser(
        "instagram-upload",
        help="Verify linked Instagram Business accounts or publish Reels via Meta Graph API resumable upload",
    )
    p_ig.add_argument(
        "--verify",
        action="store_true",
        help="Verify linked Instagram Business accounts against Graph API",
    )
    p_ig.add_argument(
        "--page",
        choices=["hessen", "smartsignalhub"],
        default=None,
        help="Target linked brand profile",
    )
    p_ig.add_argument(
        "--all",
        action="store_true",
        help="Upload latest pending Reels for ALL linked Instagram accounts",
    )
    p_ig.add_argument(
        "--video",
        type=Path,
        default=None,
        help="Upload one specific MP4 file instead of auto-selecting latest",
    )
    p_ig.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview caption and files without uploading",
    )
    p_ig.add_argument(
        "--force",
        action="store_true",
        help="Re-upload even if already recorded in instagram_upload_history.json",
    )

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
        from engine.remotion_pipeline import NoFreshNewsError, run_animated_from_json

        try:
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
        except NoFreshNewsError as exc:
            print(f"SKIPPED_NO_FRESH_NEWS: {exc}", flush=True)
            return 0
        print(f"ANIMATED_VIDEO_OK: {out_mp4}")
        return 0

    if args.command == "youtube-upload":
        from publisher.youtube_uploader import (
            authorize_channel,
            find_latest_videos_for_channel,
            upload_video_to_youtube,
        )

        if args.auth:
            authorize_channel(args.auth)
            return 0

        channels = (
            ["hessen", "smartsignalhub"]
            if args.all
            else ([args.channel] if args.channel else [])
        )
        if not channels:
            parser.error("Specify --auth <channel>, --channel <channel>, or --all")

        for ch in channels:
            videos = (
                [args.video]
                if (args.video and len(channels) == 1)
                else find_latest_videos_for_channel(ch)
            )
            if not videos:
                print(f"[youtube] No rendered MP4 found for channel '{ch}'", flush=True)
                continue
            for vp in videos:
                upload_video_to_youtube(
                    video_path=vp,
                    channel_key=ch,
                    privacy=args.privacy,
                    publish_at=args.publish_at,
                    dry_run=args.dry_run,
                    force=args.force,
                )
        return 0

    if args.command == "facebook-upload":
        from publisher.facebook_uploader import (
            find_latest_videos_for_page,
            setup_facebook_tokens_interactive,
            upload_reel_to_facebook,
            verify_tokens,
        )

        if args.setup:
            setup_facebook_tokens_interactive()
            return 0

        if args.verify:
            return 0 if verify_tokens() else 1

        pages = (
            ["hessen", "smartsignalhub"]
            if args.all
            else ([args.page] if args.page else [])
        )
        if not pages:
            parser.error("Specify --setup, --verify, --page <page>, or --all")

        for pg in pages:
            videos = (
                [args.video]
                if (args.video and len(pages) == 1)
                else find_latest_videos_for_page(pg)
            )
            if not videos:
                print(f"[facebook] No rendered MP4 found for page '{pg}'", flush=True)
                continue
            for vp in videos:
                upload_reel_to_facebook(
                    video_path=vp,
                    page_key=pg,
                    dry_run=args.dry_run,
                    force=args.force,
                )
        return 0

    if args.command == "instagram-upload":
        from publisher.instagram_uploader import (
            find_latest_videos_for_instagram,
            upload_reel_to_instagram,
            verify_instagram_tokens,
        )

        if args.verify:
            return 0 if verify_instagram_tokens() else 1

        pages = (
            ["hessen", "smartsignalhub"]
            if args.all
            else ([args.page] if args.page else [])
        )
        if not pages:
            parser.error("Specify --verify, --page <page>, or --all")

        for pg in pages:
            videos = (
                [args.video]
                if (args.video and len(pages) == 1)
                else find_latest_videos_for_instagram(pg)
            )
            if not videos:
                print(f"[instagram] No rendered MP4 found for '{pg}'", flush=True)
                continue
            for vp in videos:
                upload_reel_to_instagram(
                    video_path=vp,
                    page_key=pg,
                    dry_run=args.dry_run,
                    force=args.force,
                )
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
