from __future__ import annotations

import getpass
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import requests

GRAPH_API_VERSION = "v27.0"
GRAPH_API_BASE = f"https://graph.facebook.com/{GRAPH_API_VERSION}"

DEFAULT_SECRETS_DIR = Path("/mnt/s/Video_Studio/secrets")
DEFAULT_FB_TOKENS_FILE = DEFAULT_SECRETS_DIR / "facebook_pages_tokens.json"
DEFAULT_FB_UPLOAD_HISTORY = Path(
    "/mnt/s/Video_Studio/state/facebook_upload_history.json"
)
DEFAULT_OUTPUT_ROOT = Path("/mnt/s/Video_Studio/output")

META_APP_ID = "1622690782476451"

PAGE_PROFILES: dict[str, dict[str, Any]] = {
    "hessen": {
        "label": "Hessen Aktuell",
        "expected_page_id": "1411568702049237",
        "output_subdirs": ["hessen_aktuell_animated", "hessen_jobs_animated"],
    },
    "smartsignalhub": {
        "label": "Bitcoin Live Signals",
        "expected_page_id": "949608845119263",
        "output_subdirs": ["smartsignalhub_animated"],
    },
}


def format_reel_caption(
    caption_path: Path, fallback_title: str = "Daily Update"
) -> str:
    """Build a clean Facebook Reels caption (<=2200 chars, stripping YouTube-only #Shorts)."""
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

    title = (
        re.sub(r"\s+", " ", title_match.group(1)).strip()
        if title_match
        else fallback_title
    )
    desc = desc_match.group(1).strip() if desc_match else raw

    # Remove YouTube-specific #Shorts tag so Facebook Reels looks native
    title = re.sub(r"\s*#shorts\b", "", title, flags=re.IGNORECASE).strip()
    desc = re.sub(r"\s*#shorts\b", "", desc, flags=re.IGNORECASE).strip()

    combined = f"{title}\n\n{desc}".strip() if desc else title
    if "#reels" not in combined.lower():
        combined = f"{combined} #Reels"
    return combined[:2200]


def load_upload_history(
    path: Path = DEFAULT_FB_UPLOAD_HISTORY,
) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_upload_record(
    video_path: Path,
    page_key: str,
    page_id: str,
    video_id: str,
    path: Path = DEFAULT_FB_UPLOAD_HISTORY,
) -> None:
    history = load_upload_history(path)
    key = str(video_path.resolve())
    history[key] = {
        "page": page_key,
        "page_id": page_id,
        "video_id": video_id,
        "url": f"https://www.facebook.com/reel/{video_id}",
        "uploaded_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")


def find_latest_videos_for_page(
    page_key: str,
    output_root: Path = DEFAULT_OUTPUT_ROOT,
) -> list[Path]:
    """Return the most recent MP4 from each output folder belonging to page_key."""
    profile = PAGE_PROFILES[page_key]
    found: list[Path] = []
    for sub in profile["output_subdirs"]:
        base = output_root / sub
        if not base.exists():
            continue
        day_dirs = sorted((d for d in base.iterdir() if d.is_dir()), reverse=True)
        for d in day_dirs:
            mp4s = sorted(d.glob("*.mp4"))
            if mp4s:
                found.append(mp4s[-1])
                break
    return found


def _raise_for_meta_error(resp: requests.Response, context: str) -> dict[str, Any]:
    try:
        payload = resp.json()
    except Exception:
        resp.raise_for_status()
        raise RuntimeError(
            f"Meta API {context} returned non-JSON response ({resp.status_code})"
        )
    if not resp.ok or "error" in payload:
        err = payload.get("error", {})
        msg = err.get("message") or str(payload)
        code = err.get("code", resp.status_code)
        raise RuntimeError(f"Meta API error during {context} (code={code}): {msg}")
    return payload


def exchange_for_permanent_page_tokens(
    app_id: str,
    app_secret: str,
    short_user_token: str,
    timeout: int = 30,
) -> dict[str, dict[str, Any]]:
    """Exchange short-lived User Token -> 60-day User Token -> Never-expiring Page Tokens."""
    # 1. Exchange short user token for 60-day long-lived user token
    r_long = requests.get(
        f"{GRAPH_API_BASE}/oauth/access_token",
        params={
            "grant_type": "fb_exchange_token",
            "client_id": app_id,
            "client_secret": app_secret,
            "fb_exchange_token": short_user_token,
        },
        timeout=timeout,
    )
    long_data = _raise_for_meta_error(r_long, "long-lived user token exchange")
    long_user_token = long_data["access_token"]

    # 2. Fetch managed Pages with long-lived user token -> Meta returns NEVER-EXPIRING Page tokens
    r_pages = requests.get(
        f"{GRAPH_API_BASE}/me/accounts",
        params={
            "access_token": long_user_token,
            "fields": "id,name,access_token,instagram_business_account{id,username}",
            "limit": 100,
        },
        timeout=timeout,
    )
    pages_data = _raise_for_meta_error(r_pages, "fetching managed pages (/me/accounts)")
    accounts = pages_data.get("data") or []
    available_summary = (
        ", ".join(f"{p.get('name')} ({p.get('id')})" for p in accounts) or "none"
    )
    print(
        f"[facebook] Authorized pages returned by /me/accounts: {available_summary}",
        flush=True,
    )
    by_id = {str(p["id"]): p for p in accounts if p.get("id") and p.get("access_token")}
    by_name = {
        str(p.get("name", "")).strip().lower(): p
        for p in accounts
        if p.get("id") and p.get("access_token")
    }

    app_token = f"{app_id}|{app_secret}"
    r_user_dbg = requests.get(
        f"{GRAPH_API_BASE}/debug_token",
        params={"input_token": long_user_token, "access_token": app_token},
        timeout=timeout,
    )
    user_dbg = _raise_for_meta_error(r_user_dbg, "verifying long-lived user token").get(
        "data", {}
    )

    resolved: dict[str, dict[str, Any]] = {}
    for page_key, profile in PAGE_PROFILES.items():
        expected_id = profile["expected_page_id"]
        matched = by_id.get(expected_id) or by_name.get(
            profile["label"].strip().lower()
        )
        if not matched:
            # Fallback: Business-owned Pages sometimes require direct /{page_id}?fields=access_token lookup
            r_direct = requests.get(
                f"{GRAPH_API_BASE}/{expected_id}",
                params={
                    "fields": "id,name,access_token,instagram_business_account{id,username}",
                    "access_token": long_user_token,
                },
                timeout=timeout,
            )
            if r_direct.ok:
                direct_json = r_direct.json()
                if direct_json.get("access_token"):
                    matched = direct_json
                    print(
                        f"[facebook] Resolved {page_key} via direct Page lookup: "
                        f"{matched.get('name')} ({matched.get('id')})",
                        flush=True,
                    )
            else:
                try:
                    err_msg = (
                        r_direct.json()
                        .get("error", {})
                        .get("message", r_direct.text[:160])
                    )
                except Exception:
                    err_msg = r_direct.text[:160]
                print(
                    f"[facebook] Note: {page_key} ({expected_id}) not accessible yet: {err_msg}",
                    flush=True,
                )
        if not matched:
            continue
        actual_id = str(matched["id"])
        page_token = matched["access_token"]
        ig_info = matched.get("instagram_business_account") or {}
        # 3. Verify token validity & expiration via /debug_token
        r_dbg = requests.get(
            f"{GRAPH_API_BASE}/debug_token",
            params={"input_token": page_token, "access_token": app_token},
            timeout=timeout,
        )
        dbg = _raise_for_meta_error(r_dbg, f"verifying token for {page_key}").get(
            "data", {}
        )
        resolved[page_key] = {
            "page_id": actual_id,
            "name": matched.get("name") or profile["label"],
            "access_token": page_token,
            "is_valid": bool(dbg.get("is_valid", False)),
            "expires_at": int(dbg.get("expires_at", -1)),
            "scopes": list(dbg.get("scopes") or []),
            "instagram_user_id": str(ig_info.get("id") or ""),
            "instagram_username": str(ig_info.get("username") or ""),
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

    if not resolved:
        raise RuntimeError(
            "Neither Hessen Aktuell (1411568702049237) nor Bitcoin Live Signals (949608845119263) "
            f"was returned by /me/accounts. Authorized pages: {available_summary}"
        )
    resolved["_meta_user"] = {
        "access_token": long_user_token,
        "is_valid": bool(user_dbg.get("is_valid", False)),
        "expires_at": int(user_dbg.get("expires_at", -1)),
        "scopes": list(user_dbg.get("scopes") or []),
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    return resolved


def setup_facebook_tokens_interactive(
    tokens_path: Path = DEFAULT_FB_TOKENS_FILE,
    app_id: str = META_APP_ID,
) -> Path:
    """Securely prompt (hidden input) for App Secret + Short Token and save permanent Page Tokens."""
    print(f"[facebook] Meta App ID: {app_id} (VideoStudio Reels Publisher)", flush=True)
    print("[facebook] Input is hidden (will not echo to terminal or logs).", flush=True)
    app_secret = getpass.getpass("Paste Meta App Secret: ").strip()
    short_token = getpass.getpass(
        "Paste Graph API Explorer Short-Lived User Token: "
    ).strip()
    if not app_secret or not short_token:
        raise ValueError("Both App Secret and Short-Lived User Token are required.")

    raw_pages = exchange_for_permanent_page_tokens(
        app_id=app_id, app_secret=app_secret, short_user_token=short_token
    )
    meta_user = raw_pages.pop("_meta_user", None)
    pages = raw_pages

    existing_pages: dict[str, Any] = {}
    if tokens_path.exists():
        try:
            existing_pages = (
                json.loads(tokens_path.read_text(encoding="utf-8")).get("pages") or {}
            )
        except Exception:
            existing_pages = {}
    merged_pages = {**existing_pages, **pages}

    payload: dict[str, Any] = {
        "app_id": app_id,
        "graph_api_version": GRAPH_API_VERSION,
        "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "pages": merged_pages,
    }
    if meta_user:
        payload["meta_user"] = meta_user
    tokens_path.parent.mkdir(parents=True, exist_ok=True)
    tokens_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    try:
        os.chmod(tokens_path, 0o600)
    except OSError:
        pass

    for key, info in pages.items():
        exp = "NEVER EXPIRES" if info["expires_at"] == 0 else str(info["expires_at"])
        ig_note = (
            f" | IG=@{info['instagram_username']} ({info['instagram_user_id']})"
            if info.get("instagram_user_id")
            else ""
        )
        print(
            f"[facebook] Saved {key} -> {info['name']} ({info['page_id']}) | "
            f"valid={info['is_valid']} | expires={exp}{ig_note} | scopes={','.join(info['scopes'])}",
            flush=True,
        )
    return tokens_path


def load_page_token(
    page_key: str, tokens_path: Path = DEFAULT_FB_TOKENS_FILE
) -> tuple[str, str, str]:
    if not tokens_path.exists():
        raise FileNotFoundError(
            f"Facebook Page tokens file not found at {tokens_path}. "
            "Run: bash ~/workspace_tools/video_studio/run_facebook_upload.sh --setup"
        )
    data = json.loads(tokens_path.read_text(encoding="utf-8"))
    pages = data.get("pages") or {}
    info = pages.get(page_key)
    if not info or not info.get("access_token"):
        raise RuntimeError(
            f"No Facebook Page token configured for '{page_key}' in {tokens_path}."
        )
    return (
        str(info["page_id"]),
        str(info["access_token"]),
        str(info.get("name") or PAGE_PROFILES[page_key]["label"]),
    )


def verify_tokens(
    tokens_path: Path = DEFAULT_FB_TOKENS_FILE, timeout: int = 20
) -> bool:
    """Verify saved Page Access Tokens live against Meta Graph API."""
    all_ok = True
    for page_key in PAGE_PROFILES:
        try:
            page_id, token, label = load_page_token(page_key, tokens_path=tokens_path)
            r = requests.get(
                f"{GRAPH_API_BASE}/{page_id}",
                params={"fields": "id,name", "access_token": token},
                timeout=timeout,
            )
            info = _raise_for_meta_error(r, f"verify page {page_key}")
            print(
                f"[facebook] OK: {page_key} -> {info.get('name', label)} ({info.get('id', page_id)})",
                flush=True,
            )
        except Exception as exc:
            print(f"[facebook] FAIL: {page_key} -> {exc}", flush=True)
            all_ok = False
    return all_ok


def upload_reel_to_facebook(
    video_path: Path,
    page_key: str,
    dry_run: bool = False,
    force: bool = False,
    history_path: Path = DEFAULT_FB_UPLOAD_HISTORY,
    tokens_path: Path = DEFAULT_FB_TOKENS_FILE,
    timeout: int = 180,
) -> str | None:
    """Upload a vertical MP4 as a native Facebook Page Reel via Meta Graph API (3-step flow)."""
    src = Path(video_path).expanduser().resolve()
    if not src.exists():
        raise FileNotFoundError(f"Video file not found: {src}")

    history = load_upload_history(history_path)
    if not force and str(src) in history:
        prev = history[str(src)]
        print(
            f"[facebook] Already uploaded: {src.name} -> {prev.get('url')} (skipping)",
            flush=True,
        )
        return prev.get("video_id")

    profile = PAGE_PROFILES[page_key]
    caption_txt = src.with_name(f"{src.stem}_caption.txt")
    description = format_reel_caption(caption_txt, fallback_title=src.stem)

    if dry_run:
        print(
            f"[facebook][DRY-RUN] Page:    {profile['label']} ({profile['expected_page_id']})",
            flush=True,
        )
        print(
            f"[facebook][DRY-RUN] Video:   {src.name} ({src.stat().st_size / (1024 * 1024):.1f} MB)",
            flush=True,
        )
        print(
            f"[facebook][DRY-RUN] Caption: {description[:140].replace(chr(10), ' ')}...",
            flush=True,
        )
        return None

    page_id, page_token, page_name = load_page_token(page_key, tokens_path=tokens_path)
    file_size = src.stat().st_size

    # Step 1: Initialize Reel upload session
    print(
        f"[facebook] Uploading Reel {src.name} -> {page_name} ({page_id})...",
        flush=True,
    )
    r_start = requests.post(
        f"{GRAPH_API_BASE}/{page_id}/video_reels",
        data={"upload_phase": "start", "access_token": page_token},
        timeout=30,
    )
    start_data = _raise_for_meta_error(r_start, "reels upload_phase=start")
    video_id = str(start_data["video_id"])
    upload_url = str(start_data["upload_url"])

    # Step 2: Upload MP4 bytes directly to Meta's rupload endpoint
    with src.open("rb") as fh:
        r_up = requests.post(
            upload_url,
            headers={
                "Authorization": f"OAuth {page_token}",
                "offset": "0",
                "file_size": str(file_size),
                "Content-Type": "application/octet-stream",
            },
            data=fh,
            timeout=timeout,
        )
    _raise_for_meta_error(r_up, f"reels binary upload ({src.name})")

    # Step 3: Publish the Reel with caption + hashtags
    r_fin = requests.post(
        f"{GRAPH_API_BASE}/{page_id}/video_reels",
        data={
            "access_token": page_token,
            "video_id": video_id,
            "upload_phase": "finish",
            "video_state": "PUBLISHED",
            "description": description,
        },
        timeout=60,
    )
    _raise_for_meta_error(r_fin, f"reels upload_phase=finish ({video_id})")

    reel_url = f"https://www.facebook.com/reel/{video_id}"
    print(f"[facebook] Published Reel OK: {reel_url}", flush=True)
    save_upload_record(
        src, page_key=page_key, page_id=page_id, video_id=video_id, path=history_path
    )
    return video_id
