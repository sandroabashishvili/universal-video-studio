from __future__ import annotations

import json
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import requests

from publisher.facebook_uploader import (
    DEFAULT_FB_TOKENS_FILE,
    DEFAULT_OUTPUT_ROOT,
    GRAPH_API_BASE,
    PAGE_PROFILES,
    _raise_for_meta_error,
    find_latest_videos_for_page,
)

DEFAULT_IG_UPLOAD_HISTORY = Path(
    "/mnt/s/Video_Studio/state/instagram_upload_history.json"
)
RCLONE_TEMP_DIR = "gdrive:Backups/Video_Studio_Temp"


def format_instagram_caption(
    caption_path: Path, fallback_title: str = "Daily Update"
) -> str:
    """Build a compact, mobile-clean Instagram Reels caption (no dead URLs, no duplicate headline)."""
    if not caption_path.exists():
        return fallback_title[:2200]

    raw = caption_path.read_text(encoding="utf-8").strip()
    title_match = re.search(
        r"^(?:TITEL|TITLE):\s*\n(.+?)(?:\n\n|\Z)", raw, flags=re.MULTILINE | re.DOTALL
    )
    desc_match = re.search(
        r"^(?:BESCHREIBUNG|DESCRIPTION):\s*\n(.+)\Z",
        raw,
        flags=re.MULTILINE | re.DOTALL,
    )

    title_line = (
        re.sub(r"\s+", " ", title_match.group(1)).strip()
        if title_match
        else fallback_title
    )
    desc_text = desc_match.group(1).strip() if desc_match else raw
    is_german = (
        bool(re.search(r"^(?:TITEL|BESCHREIBUNG):", raw, flags=re.MULTILINE))
        or "Hinweis:" in desc_text
    )

    # Extract concise header ("Brand · Date") from "Headline | Brand (Date)" so first bullet is never duplicated
    if "|" in title_line:
        brand_part = title_line.split("|", 1)[1].strip()
        brand_part = re.sub(r"\s*\(([^)]+)\)\s*$", r" · \1", brand_part).strip()
        header = re.sub(r"\s*#shorts\b", "", brand_part, flags=re.IGNORECASE).strip()
    else:
        header = re.sub(r"\s*#shorts\b", "", title_line, flags=re.IGNORECASE).strip()

    bullets: list[str] = []
    notice_lines: list[str] = []
    for line in desc_text.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("•"):
            clean_b = re.sub(
                r"\s*\((?:Quelle|Source):[^)]*\)\s*$", "", s, flags=re.IGNORECASE
            ).strip()
            bullets.append(clean_b)
        elif s.startswith(("Hinweis:", "Note:", "Musik:", "Music:")):
            notice_lines.append(s)

    tags: list[str] = []
    seen_tags: set[str] = set()
    for tag in re.findall(r"#([A-Za-z0-9ÄÖÜäöüß_]+)", raw):
        if tag.lower() == "shorts":
            continue
        low = tag.lower()
        if low not in seen_tags:
            seen_tags.add(low)
            tags.append(f"#{tag}")
        if len(tags) >= 5:
            break
    if "#reels" not in seen_tags:
        tags.append("#Reels")

    cta = (
        "Alle Details & Originalquellen: Link in der Bio"
        if is_german
        else "Full details & live dashboard: Link in bio"
    )
    sections: list[str] = [header]
    if bullets:
        sections.append("\n".join(bullets))
    footer_lines = [cta, *notice_lines]
    sections.append("\n".join(footer_lines))
    if tags:
        sections.append(" ".join(tags))
    return "\n\n".join(sections)[:2200]


def load_ig_upload_history(
    path: Path = DEFAULT_IG_UPLOAD_HISTORY,
) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_ig_upload_record(
    video_path: Path,
    page_key: str,
    ig_user_id: str,
    ig_username: str,
    media_id: str,
    permalink: str = "",
    path: Path = DEFAULT_IG_UPLOAD_HISTORY,
) -> None:
    history = load_ig_upload_history(path)
    key = str(video_path.resolve())
    history[key] = {
        "page": page_key,
        "instagram_user_id": ig_user_id,
        "instagram_username": ig_username,
        "media_id": media_id,
        "url": permalink or f"https://www.instagram.com/{ig_username}/",
        "uploaded_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")


def load_instagram_credentials(
    page_key: str,
    tokens_path: Path = DEFAULT_FB_TOKENS_FILE,
) -> tuple[str, str, str] | None:
    """Return (ig_user_id, ig_username, never_expiring_page_token) for page_key, or None if unlinked."""
    if not tokens_path.exists():
        return None
    data = json.loads(tokens_path.read_text(encoding="utf-8"))
    pages = data.get("pages") or {}
    info = pages.get(page_key) or {}
    ig_id = str(info.get("instagram_user_id") or "").strip()
    if not ig_id:
        return None
    ig_username = str(
        info.get("instagram_username") or PAGE_PROFILES[page_key]["label"]
    ).strip()
    page_tok = str(info.get("access_token") or "").strip()
    user_tok = str((data.get("meta_user") or {}).get("access_token") or "").strip()
    token = page_tok or user_tok
    if not token:
        return None
    return ig_id, ig_username, token


def verify_instagram_tokens(
    tokens_path: Path = DEFAULT_FB_TOKENS_FILE, timeout: int = 20
) -> bool:
    """Verify configured Instagram Business accounts live against Meta Graph API."""
    found_any = False
    all_ok = True
    for page_key in PAGE_PROFILES:
        creds = load_instagram_credentials(page_key, tokens_path=tokens_path)
        if not creds:
            print(
                f"[instagram] SKIP: {page_key} has no linked Instagram Business account yet.",
                flush=True,
            )
            continue
        found_any = True
        ig_id, ig_username, token = creds
        try:
            r = requests.get(
                f"{GRAPH_API_BASE}/{ig_id}",
                params={"fields": "id,username,name", "access_token": token},
                timeout=timeout,
            )
            info = _raise_for_meta_error(r, f"verify instagram {page_key}")
            print(
                f"[instagram] OK: {page_key} -> @{info.get('username', ig_username)} ({info.get('id', ig_id)})",
                flush=True,
            )
        except Exception as exc:
            print(f"[instagram] FAIL: {page_key} -> {exc}", flush=True)
            all_ok = False
    if not found_any:
        print("[instagram] No Instagram Business accounts configured yet.", flush=True)
        return False
    return all_ok


def stage_video_to_temp_url(src: Path) -> tuple[str, str]:
    """Upload MP4 temporarily to user's Google Drive via rclone and return (remote_path, direct_https_url)."""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    remote_path = f"{RCLONE_TEMP_DIR}/{stamp}_{src.name}"
    try:
        subprocess.run(
            [
                "rclone",
                "copyto",
                "--contimeout",
                "20s",
                "--timeout",
                "60s",
                str(src),
                remote_path,
            ],
            check=True,
            timeout=420,
        )
        link = subprocess.check_output(
            [
                "rclone",
                "link",
                "--contimeout",
                "15s",
                "--timeout",
                "30s",
                "--low-level-retries",
                "8",
                remote_path,
            ],
            text=True,
            timeout=180,
        ).strip()
        match = re.search(r"[?&]id=([A-Za-z0-9_-]+)|/d/([A-Za-z0-9_-]+)", link)
        if not match:
            raise RuntimeError(
                f"Could not extract Google Drive file ID from rclone link: {link}"
            )
        file_id = match.group(1) or match.group(2)
        direct_url = f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t"
        return remote_path, direct_url
    except Exception:
        cleanup_temp_remote(remote_path)
        raise


def cleanup_temp_remote(remote_path: str) -> None:
    if not remote_path:
        return
    subprocess.run(
        ["rclone", "deletefile", remote_path],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _wait_for_container_ready(
    container_id: str,
    access_token: str,
    poll_interval: float = 4.0,
    max_wait_sec: float = 240.0,
    timeout: int = 20,
) -> None:
    deadline = time.monotonic() + max_wait_sec
    while time.monotonic() < deadline:
        r = requests.get(
            f"{GRAPH_API_BASE}/{container_id}",
            params={"fields": "status_code,status", "access_token": access_token},
            timeout=timeout,
        )
        data = _raise_for_meta_error(r, f"polling IG container {container_id}")
        status_code = str(data.get("status_code") or "").upper()
        if status_code in {"FINISHED", "PUBLISHED"}:
            return
        if status_code in {"ERROR", "EXPIRED"}:
            raise RuntimeError(f"Instagram container {container_id} failed: {data}")
        time.sleep(poll_interval)
    raise TimeoutError(
        f"Timed out waiting for Instagram container {container_id} to finish processing."
    )


def upload_reel_to_instagram(
    video_path: Path,
    page_key: str,
    dry_run: bool = False,
    force: bool = False,
    history_path: Path = DEFAULT_IG_UPLOAD_HISTORY,
    tokens_path: Path = DEFAULT_FB_TOKENS_FILE,
) -> str | None:
    """Publish a vertical MP4 to Instagram Reels via Meta Graph API async video_url + auto-cleanup."""
    src = Path(video_path).expanduser().resolve()
    if not src.exists():
        raise FileNotFoundError(f"Video file not found: {src}")

    history = load_ig_upload_history(history_path)
    if not force and str(src) in history:
        prev = history[str(src)]
        print(
            f"[instagram] Already uploaded: {src.name} -> {prev.get('url')} (skipping)",
            flush=True,
        )
        return prev.get("media_id")

    creds = load_instagram_credentials(page_key, tokens_path=tokens_path)
    caption_txt = src.with_name(f"{src.stem}_caption.txt")
    caption = format_instagram_caption(caption_txt, fallback_title=src.stem)

    if dry_run:
        target = f"@{creds[1]} ({creds[0]})" if creds else f"NOT LINKED ({page_key})"
        print(f"[instagram][DRY-RUN] Account: {target}", flush=True)
        print(
            f"[instagram][DRY-RUN] Video:   {src.name} ({src.stat().st_size / (1024 * 1024):.1f} MB)",
            flush=True,
        )
        print(
            f"[instagram][DRY-RUN] Caption: {caption[:140].replace(chr(10), ' ')}...",
            flush=True,
        )
        return None

    if not creds:
        print(
            f"[instagram] Skipping {src.name}: no linked Instagram account for '{page_key}'.",
            flush=True,
        )
        return None

    ig_id, ig_username, token = creds
    remote_path = ""
    print(
        f"[instagram] Publishing Reel {src.name} -> @{ig_username} ({ig_id})...",
        flush=True,
    )
    try:
        # Step 1: Stage temporarily to user's own Google Drive so Meta pulls asynchronously (avoids 30s rupload timeout)
        remote_path, direct_url = stage_video_to_temp_url(src)

        # Step 2: Create async REELS container
        r_create = requests.post(
            f"{GRAPH_API_BASE}/{ig_id}/media",
            data={
                "media_type": "REELS",
                "video_url": direct_url,
                "caption": caption,
                "share_to_feed": "true",
                "access_token": token,
            },
            timeout=30,
        )
        create_data = _raise_for_meta_error(
            r_create, "instagram create async reels container"
        )
        container_id = str(create_data["id"])

        # Step 3: Poll until Meta finishes background transcoding
        _wait_for_container_ready(container_id, access_token=token)

        # Step 4: Publish the Reel
        r_pub = requests.post(
            f"{GRAPH_API_BASE}/{ig_id}/media_publish",
            data={"creation_id": container_id, "access_token": token},
            timeout=60,
        )
        pub_data = _raise_for_meta_error(
            r_pub, f"instagram media_publish ({container_id})"
        )
        media_id = str(pub_data["id"])
    finally:
        cleanup_temp_remote(remote_path)

    permalink = ""
    try:
        r_link = requests.get(
            f"{GRAPH_API_BASE}/{media_id}",
            params={"fields": "permalink", "access_token": token},
            timeout=15,
        )
        if r_link.ok:
            permalink = str(r_link.json().get("permalink") or "")
    except Exception:
        pass

    final_url = permalink or f"https://www.instagram.com/{ig_username}/"
    print(
        f"[instagram] Published Reel OK: {final_url} (media_id={media_id})", flush=True
    )
    save_ig_upload_record(
        src,
        page_key=page_key,
        ig_user_id=ig_id,
        ig_username=ig_username,
        media_id=media_id,
        permalink=permalink,
        path=history_path,
    )
    return media_id


def find_latest_videos_for_instagram(
    page_key: str,
    output_root: Path = DEFAULT_OUTPUT_ROOT,
) -> list[Path]:
    return find_latest_videos_for_page(page_key, output_root=output_root)
