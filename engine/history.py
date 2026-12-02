from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_STATE_DIR = Path("/mnt/s/Video_Studio/state")
DEFAULT_HISTORY_PATH = DEFAULT_STATE_DIR / "posted_history.json"
MAX_ENTRIES_PER_PRESET = 600


def item_dedup_keys(item: dict[str, Any]) -> set[str]:
    """Return stable deduplication keys for a news/job item."""
    keys: set[str] = set()
    for field in ("item_id", "link", "source_url", "reference"):
        val = (item.get(field) or "").strip().lower()
        if val:
            keys.add(f"{field}:{val}")
    title = re.sub(r"[^a-z0-9äöüß]+", " ", (item.get("title") or "").lower()).strip()
    if title:
        keys.add(f"title:{title}")
    return keys


def _load_raw(path: Path = DEFAULT_HISTORY_PATH) -> dict[str, list[dict[str, Any]]]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def load_seen_keys(preset: str, path: Path = DEFAULT_HISTORY_PATH) -> set[str]:
    data = _load_raw(path)
    seen: set[str] = set()
    for entry in data.get(preset, []):
        for k in entry.get("keys", []):
            seen.add(str(k))
    return seen


def record_posted_items(
    preset: str,
    items: list[dict[str, Any]],
    day_iso: str,
    path: Path = DEFAULT_HISTORY_PATH,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = _load_raw(path)
    entries = list(data.get(preset, []))
    now_iso = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    for it in items:
        keys = sorted(item_dedup_keys(it))
        if not keys:
            continue
        entries.append(
            {
                "day_iso": day_iso,
                "recorded_at": now_iso,
                "title": (it.get("title") or "")[:120],
                "keys": keys,
            }
        )

    data[preset] = entries[-MAX_ENTRIES_PER_PRESET:]
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
