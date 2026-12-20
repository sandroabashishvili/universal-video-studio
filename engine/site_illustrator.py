"""Generate 100% local, story-matched 16:9 WebP editorial illustrations for static news/jobs sites.

Reuses Universal Video Studio's local Ollama Visual Director (gemma3:12b) and GTX 1070
Realistic Vision V5.1 pipeline with strict cross-process GPU locking (flock) and cross-day
asset caching so repeated items are copied in milliseconds without touching the GPU.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import shutil
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from .image_gen import generate_images_batch
from .scriptwriter import (
    DEFAULT_OLLAMA_MODEL,
    _direct_visual_scenes,
    _strip_bureau_prefixes,
    ensure_ollama_running,
    pick_best_model,
)

DEFAULT_GPU_LOCK = Path.home() / ".cache" / "video_studio_gpu.lock"
DEFAULT_WEB_STEPS = 20
DEFAULT_CHUNK_SIZE = 6


def item_illustration_key(item: dict[str, Any]) -> str:
    """Return deterministic 12-char sha256 key matching both SmartSignalHub and Hessen Aktuell."""
    identity = (
        str(item.get("link") or "").strip()
        or str(item.get("source_url") or "").strip()
        or str(item.get("item_id") or "").strip()
        or str(item.get("job_id") or "").strip()
        or str(item.get("title") or "").strip()
    )
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()[:12]


def item_illustration_filename(item: dict[str, Any]) -> str:
    return f"ai_{item_illustration_key(item)}.webp"


def _fallback_prompt(item: dict[str, Any], site_type: str) -> str:
    if site_type == "crypto":
        return (
            "Modern glass financial district skyscraper facade at dusk, warm golden sunlight "
            "reflecting on steel architecture, clean empty plaza, 35mm architectural photograph"
        )
    if site_type == "hessen_jobs":
        return (
            "Clean modern German municipal office interior with wooden desk, large windows, "
            "natural daylight, empty tidy workspace, 35mm architectural photograph"
        )
    return (
        "Historic German town square in Hesse with half-timbered houses and clean stone "
        "pavement in soft morning daylight, empty street, 35mm editorial photograph"
    )


def _compact_item_for_director(
    item: dict[str, Any], index: int, site_type: str
) -> dict[str, Any]:
    title = _strip_bureau_prefixes(str(item.get("title") or ""))
    summary = _strip_bureau_prefixes(str(item.get("summary") or ""))[:320]
    hint_parts = [
        str(item.get("city") or "").strip(),
        str(item.get("topic") or "").strip(),
        str(item.get("category") or "").strip(),
        str(item.get("employer") or "").strip(),
        str(item.get("department") or "").strip(),
        str(item.get("source") or item.get("source_name") or "").strip(),
    ]
    badge_hint = " · ".join(p for p in hint_parts if p)[:120]
    return {
        "index": index,
        "badge_hint": badge_hint,
        "title": title,
        "summary": summary or badge_hint,
        "site_type": site_type,
    }


@contextmanager
def gpu_lock(
    lock_path: Path = DEFAULT_GPU_LOCK, non_blocking: bool = False
) -> Iterator[bool]:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("w", encoding="utf-8") as handle:
        flags = fcntl.LOCK_EX | (fcntl.LOCK_NB if non_blocking else 0)
        try:
            fcntl.flock(handle.fileno(), flags)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _find_cached_image(filename: str, cache_dirs: list[Path]) -> Path | None:
    for directory in cache_dirs:
        candidate = directory / filename
        if candidate.is_file() and candidate.stat().st_size > 2048:
            return candidate
    return None


def _load_items(input_path: Path) -> list[dict[str, Any]]:
    payload = json.loads(input_path.read_text(encoding="utf-8"))
    if isinstance(payload, list):
        return [it for it in payload if isinstance(it, dict)]
    if isinstance(payload, dict):
        for key in ("items", "jobs", "stories"):
            val = payload.get(key)
            if isinstance(val, list):
                return [it for it in val if isinstance(it, dict)]
    return []


def illustrate_items(
    items: list[dict[str, Any]],
    *,
    output_dir: Path,
    site_type: str = "crypto",
    cache_dirs: list[Path] | None = None,
    max_items: int = 12,
    steps: int = DEFAULT_WEB_STEPS,
    model: str | None = None,
    lock_path: Path = DEFAULT_GPU_LOCK,
    non_blocking_lock: bool = False,
) -> dict[str, int]:
    """Ensure local 16:9 WebP AI illustrations exist for the given items.

    Returns counts: {"total", "existing", "cached", "generated", "skipped_busy"}.
    """
    selected = items[:max_items] if max_items > 0 else list(items)
    output_dir.mkdir(parents=True, exist_ok=True)
    search_caches = [
        d
        for d in (cache_dirs or [])
        if d.is_dir() and d.resolve() != output_dir.resolve()
    ]

    existing = 0
    cached = 0
    missing: list[tuple[dict[str, Any], Path]] = []
    seen_files: set[str] = set()

    for item in selected:
        filename = item_illustration_filename(item)
        if filename in seen_files:
            continue
        seen_files.add(filename)
        target = output_dir / filename
        if target.is_file() and target.stat().st_size > 2048:
            existing += 1
            continue
        found = _find_cached_image(filename, search_caches)
        if found is not None:
            shutil.copy2(found, target)
            cached += 1
            continue
        missing.append((item, target))

    if not missing:
        print(
            f"[site_illustrator] All {len(seen_files)} illustrations ready "
            f"(existing={existing}, cached={cached}, generated=0).",
            flush=True,
        )
        return {
            "total": len(seen_files),
            "existing": existing,
            "cached": cached,
            "generated": 0,
            "skipped_busy": 0,
        }

    with gpu_lock(lock_path=lock_path, non_blocking=non_blocking_lock) as acquired:
        if not acquired:
            print(
                "[site_illustrator] GPU lock busy (video render active); skipping generation.",
                flush=True,
            )
            return {
                "total": len(seen_files),
                "existing": existing,
                "cached": cached,
                "generated": 0,
                "skipped_busy": len(missing),
            }

        t_start = time.time()
        print(
            f"[site_illustrator] Generating {len(missing)} new 16:9 WebP illustrations "
            f"(site_type={site_type}, existing={existing}, cached={cached})...",
            flush=True,
        )

        # Phase 1: Design ALL English editorial prompts with Ollama, then immediately unload Ollama.
        prompts_for_gpu: list[tuple[str, Path]] = []
        with ensure_ollama_running() as available:
            chosen_model = pick_best_model(
                available, preferred=model or DEFAULT_OLLAMA_MODEL
            )
            for offset in range(0, len(missing), DEFAULT_CHUNK_SIZE):
                chunk = missing[offset : offset + DEFAULT_CHUNK_SIZE]
                compact = [
                    _compact_item_for_director(it, idx + 1, site_type)
                    for idx, (it, _) in enumerate(chunk)
                ]
                directed = _direct_visual_scenes(
                    compact_items=compact,
                    domain_style=site_type,
                    chosen_model=chosen_model,
                    timeout=240,
                )
                for idx, (it, out_path) in enumerate(chunk):
                    prompt = (directed.get(idx + 1) or "").strip() or _fallback_prompt(
                        it, site_type
                    )
                    prompts_for_gpu.append((prompt, out_path))

        # Phase 2: Render all missing illustrations in ONE Stable Diffusion model load.
        seed_base = (
            int(hashlib.sha256(str(output_dir).encode("utf-8")).hexdigest()[:6], 16)
            % 100000
        )
        generated_paths = generate_images_batch(
            prompts=prompts_for_gpu,
            fmt="web16:9",
            steps=steps,
            seed_base=seed_base,
        )

        print(
            f"[site_illustrator] Done: generated={len(generated_paths)}, cached={cached}, "
            f"existing={existing} in {time.time() - t_start:.1f}s.",
            flush=True,
        )
        return {
            "total": len(seen_files),
            "existing": existing,
            "cached": cached,
            "generated": len(generated_paths),
            "skipped_busy": 0,
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate local 16:9 WebP AI illustrations for website news/jobs."
    )
    parser.add_argument(
        "--input",
        required=True,
        type=Path,
        help="Input JSON file containing items/jobs list",
    )
    parser.add_argument(
        "--output-dir",
        required=True,
        type=Path,
        help="Destination directory for ai_<hash>.webp files",
    )
    parser.add_argument(
        "--site-type",
        choices=("crypto", "hessen_news", "hessen_jobs"),
        default="crypto",
    )
    parser.add_argument(
        "--cache-dir",
        action="append",
        default=[],
        type=Path,
        help="Optional previous-day cache directories (repeatable)",
    )
    parser.add_argument(
        "--max-items", type=int, default=12, help="Max items to illustrate (0 = all)"
    )
    parser.add_argument(
        "--steps",
        type=int,
        default=DEFAULT_WEB_STEPS,
        help="Diffusion steps (default 20)",
    )
    parser.add_argument("--model", default=None, help="Optional Ollama model override")
    parser.add_argument(
        "--non-blocking",
        action="store_true",
        help="Exit cleanly if GPU lock is currently held",
    )
    args = parser.parse_args(argv)

    if not args.input.is_file():
        print(f"[site_illustrator] Input file not found: {args.input}", file=sys.stderr)
        return 1

    items = _load_items(args.input)
    if not items:
        print(f"[site_illustrator] No items found in {args.input}", flush=True)
        return 0

    illustrate_items(
        items,
        output_dir=args.output_dir,
        site_type=args.site_type,
        cache_dirs=list(args.cache_dir),
        max_items=args.max_items,
        steps=args.steps,
        model=args.model,
        non_blocking_lock=args.non_blocking,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
