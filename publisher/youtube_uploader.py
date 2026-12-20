from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_SECRETS_DIR = Path("/mnt/s/Video_Studio/secrets")
DEFAULT_CLIENT_SECRET = DEFAULT_SECRETS_DIR / "youtube_client_secret.json"
DEFAULT_UPLOAD_HISTORY = Path("/mnt/s/Video_Studio/state/youtube_upload_history.json")
DEFAULT_OUTPUT_ROOT = Path("/mnt/s/Video_Studio/output")

YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/youtube.readonly",
]

CHANNEL_PROFILES: dict[str, dict[str, Any]] = {
    "hessen": {
        "label": "Hessen Aktuell",
        "expected_channel_id": "UCcJoANobqS4iNJYIMPjkudQ",
        "token_file": "youtube_token_hessen.json",
        "default_language": "de",
        "category_id": "25",  # News & Politics
        "output_subdirs": ["hessen_aktuell_animated", "hessen_jobs_animated"],
    },
    "smartsignalhub": {
        "label": "Bitcoin Live Signals",
        "expected_channel_id": "UCJwaOJjOB8deVttOv1zsgIw",
        "token_file": "youtube_token_smartsignalhub.json",
        "default_language": "en",
        "category_id": "25",  # News & Politics
        "output_subdirs": ["smartsignalhub_animated"],
    },
}


def _align_title_with_shorts_midpoint(
    caption_path: Path, title: str, description: str
) -> str:
    """YouTube Shorts ignores API custom thumbnails and picks a ~50% midpoint frame (Story #2 in a 3-story clip).

    When a sibling *_props.json has 3+ story cards, align the YouTube title with the middle card so the
    title and YouTube's auto-selected Shorts thumbnail always match.
    """
    if not caption_path.name.endswith("_caption.txt"):
        return title
    props_path = caption_path.with_name(
        caption_path.name.replace("_caption.txt", "_props.json")
    )
    if not props_path.exists():
        return title
    try:
        props = json.loads(props_path.read_text(encoding="utf-8"))
    except Exception:
        return title
    cards = [
        s
        for s in props.get("scenes", [])
        if isinstance(s, dict) and s.get("kind") == "card"
    ]
    if len(cards) < 3:
        return title

    mid = cards[len(cards) // 2]
    mid_title = re.sub(r"\s+", " ", str(mid.get("title") or "")).strip()
    if not mid_title:
        return title

    # Clean stray space before German gender colons/stars
    mid_title = re.sub(
        r"\s+([:*_](?:in|innen|r|n)\b)", r"\1", mid_title, flags=re.IGNORECASE
    )
    badge = str(mid.get("badge") or "")
    low_name = caption_path.name.lower()
    if "hessen_jobs" in low_name or "STELLENANGEBOT" in badge.upper():
        cleaned = re.sub(
            r"\s*\((?:m/w/d|w/m/d|d/m/w|m/w/x|w/m/x|d/w/m)\)",
            "",
            mid_title,
            flags=re.IGNORECASE,
        )
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,;:-")
        if len(cleaned) > 48:
            cleaned = cleaned[:48].rsplit(" ", 1)[0].rstrip(" ,;:-/")
        raw_city = badge.split("·")[0].strip()
        city = "Gießen" if raw_city.upper() == "GIESSEN" else raw_city.title()
        extra = len(cards) - 1
        if cleaned and city:
            return f"{cleaned} ({city}) + {extra} Jobs in Hessen"
        return f"{cleaned or mid_title} — Jobs in Hessen"
    if (
        "smartsignalhub" in low_name
        or "crypto" in low_name
        or "#Bitcoin" in description
    ):
        return f"{mid_title} — What Traders Are Watching"
    if "hessen" in low_name:
        return f"{mid_title} — Hessen Aktuell"
    return mid_title


def parse_caption_file(
    caption_path: Path, fallback_title: str = "Daily Update"
) -> dict[str, Any]:
    """Parse generated *_caption.txt into YouTube title (<=100 chars), description, and tags."""
    if not caption_path.exists():
        return {"title": fallback_title[:100], "description": "", "tags": []}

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
    description = desc_match.group(1).strip() if desc_match else raw
    title = _align_title_with_shorts_midpoint(caption_path, title, description)
    is_german = (
        bool(re.search(r"^(?:TITEL|BESCHREIBUNG):", raw, flags=re.MULTILINE))
        or "Hinweis:" in description
    )
    profile_cta = "Link im Kanalprofil" if is_german else "Link in channel profile"

    # YouTube Shorts disables clickable URLs inside descriptions; point viewers to clickable channel profile links
    # while keeping Creative Commons / license attribution URLs intact.
    def _replace_non_license_url(match: re.Match[str]) -> str:
        url = match.group(0)
        if "creativecommons.org" in url.lower():
            return url
        return profile_cta

    description = re.sub(r"https?://[^\s)]+", _replace_non_license_url, description)

    # Always keep #Shorts intact at the end without ever truncating a word or hashtag mid-token
    base_title = re.sub(r"\s*#shorts\b", "", title, flags=re.IGNORECASE).strip(" |,-")
    max_base = 88  # leaves room for " #Shorts" (<= 96 chars total, safely under YouTube's 100-char limit)
    if len(base_title) > max_base:
        trimmed = base_title[: max_base - 3]
        if " " in trimmed:
            trimmed = trimmed.rsplit(" ", 1)[0]
        base_title = trimmed.rstrip(" |,-/:;") + "..."
    title = f"{base_title} #Shorts"

    tags: list[str] = []
    seen: set[str] = set()
    for tag in re.findall(r"#([A-Za-z0-9ÄÖÜäöüß_]+)", raw):
        low = tag.lower()
        if low not in seen:
            seen.add(low)
            tags.append(tag)
        if sum(len(t) + 1 for t in tags) > 420:
            tags.pop()
            break

    return {"title": title, "description": description[:4900], "tags": tags}


def load_upload_history(
    path: Path = DEFAULT_UPLOAD_HISTORY,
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
    channel_key: str,
    video_id: str,
    privacy: str,
    path: Path = DEFAULT_UPLOAD_HISTORY,
) -> None:
    history = load_upload_history(path)
    key = str(video_path.resolve())
    history[key] = {
        "channel": channel_key,
        "video_id": video_id,
        "url": f"https://youtu.be/{video_id}",
        "privacy": privacy,
        "uploaded_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")


def find_latest_videos_for_channel(
    channel_key: str,
    output_root: Path = DEFAULT_OUTPUT_ROOT,
) -> list[Path]:
    """Return the most recent MP4 from each output folder belonging to channel_key."""
    profile = CHANNEL_PROFILES[channel_key]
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


def _get_authenticated_service(
    channel_key: str,
    client_secret_path: Path = DEFAULT_CLIENT_SECRET,
    secrets_dir: Path = DEFAULT_SECRETS_DIR,
    force_reauth: bool = False,
):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    profile = CHANNEL_PROFILES[channel_key]
    token_path = secrets_dir / profile["token_file"]
    creds = None

    if token_path.exists() and not force_reauth:
        creds = Credentials.from_authorized_user_file(str(token_path), YOUTUBE_SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token and not force_reauth:
            creds.refresh(Request())
        else:
            if not client_secret_path.exists():
                raise FileNotFoundError(
                    f"YouTube OAuth client secret not found at {client_secret_path}. "
                    "Download your Desktop OAuth JSON from Google Cloud Console and save it there."
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                str(client_secret_path), YOUTUBE_SCOPES
            )
            print(
                f"[youtube] Opening local OAuth login for '{profile['label']}' "
                f"(select Brand Account '{profile['label']}' in browser!)...",
                flush=True,
            )
            creds = flow.run_local_server(
                port=0,
                open_browser=False,
                authorization_prompt_message="Please visit this URL to authorize this application: {url}",
                prompt="select_account consent",
            )
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(creds.to_json(), encoding="utf-8")

    service = build("youtube", "v3", credentials=creds)
    me = service.channels().list(part="snippet", mine=True).execute()
    items = me.get("items") or []
    if not items:
        raise RuntimeError(
            f"Authorized Google account has no YouTube channel for '{channel_key}'."
        )

    actual_id = items[0]["id"]
    actual_title = items[0]["snippet"]["title"]
    expected_id = profile["expected_channel_id"]
    if expected_id and actual_id != expected_id:
        raise RuntimeError(
            f"Channel mismatch for '{channel_key}': authorized '{actual_title}' ({actual_id}), "
            f"expected '{profile['label']}' ({expected_id}). Re-run with --auth {channel_key} and pick the right channel."
        )
    print(f"[youtube] Verified channel: {actual_title} ({actual_id})", flush=True)
    return service


def authorize_channel(
    channel_key: str,
    client_secret_path: Path = DEFAULT_CLIENT_SECRET,
    secrets_dir: Path = DEFAULT_SECRETS_DIR,
) -> None:
    _get_authenticated_service(
        channel_key=channel_key,
        client_secret_path=client_secret_path,
        secrets_dir=secrets_dir,
        force_reauth=True,
    )


def upload_video_to_youtube(
    video_path: Path,
    channel_key: str,
    privacy: str = "public",
    publish_at: str | None = None,
    dry_run: bool = False,
    force: bool = False,
    history_path: Path = DEFAULT_UPLOAD_HISTORY,
    client_secret_path: Path = DEFAULT_CLIENT_SECRET,
    secrets_dir: Path = DEFAULT_SECRETS_DIR,
) -> str | None:
    """Upload MP4 + SRT captions + optional thumbnail to YouTube with duplicate protection."""
    src = Path(video_path).expanduser().resolve()
    if not src.exists():
        raise FileNotFoundError(f"Video file not found: {src}")

    history = load_upload_history(history_path)
    if not force and str(src) in history:
        prev = history[str(src)]
        print(
            f"[youtube] Already uploaded: {src.name} -> {prev.get('url')} (skipping)",
            flush=True,
        )
        return prev.get("video_id")

    profile = CHANNEL_PROFILES[channel_key]
    caption_txt = src.with_name(f"{src.stem}_caption.txt")
    srt_file = src.with_suffix(".srt")
    thumb_file = src.with_name(f"{src.stem}_thumbnail.png")

    effective_privacy = "private" if publish_at else privacy
    meta = parse_caption_file(caption_txt, fallback_title=src.stem)
    if dry_run:
        print(
            f"[youtube][DRY-RUN] Channel: {profile['label']} ({profile['expected_channel_id']})",
            flush=True,
        )
        sched_note = f" | PublishAt: {publish_at}" if publish_at else ""
        print(
            f"[youtube][DRY-RUN] Video:   {src.name} | Privacy: {effective_privacy}{sched_note}",
            flush=True,
        )
        print(f"[youtube][DRY-RUN] Title:   {meta['title']}", flush=True)
        print(f"[youtube][DRY-RUN] Tags:    {', '.join(meta['tags'][:8])}", flush=True)
        print(
            f"[youtube][DRY-RUN] SRT:     {srt_file.exists()} | Thumb: {thumb_file.exists()}",
            flush=True,
        )
        return None

    from googleapiclient.http import MediaFileUpload

    service = _get_authenticated_service(
        channel_key=channel_key,
        client_secret_path=client_secret_path,
        secrets_dir=secrets_dir,
    )

    status_block: dict[str, Any] = {
        "privacyStatus": effective_privacy,
        "embeddable": True,
        "publicStatsViewable": True,
        "selfDeclaredMadeForKids": False,
    }
    if publish_at:
        status_block["publishAt"] = publish_at

    body = {
        "snippet": {
            "title": meta["title"],
            "description": meta["description"],
            "tags": meta["tags"],
            "categoryId": profile["category_id"],
            "defaultLanguage": profile["default_language"],
            "defaultAudioLanguage": profile["default_language"],
        },
        "status": status_block,
    }

    sched_log = f", publishAt={publish_at}" if publish_at else ""
    print(
        f"[youtube] Uploading {src.name} -> {profile['label']} (privacy={effective_privacy}{sched_log})...",
        flush=True,
    )
    media = MediaFileUpload(
        str(src), mimetype="video/mp4", chunksize=4 * 1024 * 1024, resumable=True
    )
    req = service.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        status, response = req.next_chunk()
        if status:
            print(
                f"[youtube] Upload progress: {int(status.progress() * 100)}%",
                flush=True,
            )

    video_id = response["id"]
    print(f"[youtube] Uploaded OK: https://youtu.be/{video_id}", flush=True)

    if srt_file.exists():
        try:
            cap_media = MediaFileUpload(
                str(srt_file), mimetype="application/octet-stream"
            )
            service.captions().insert(
                part="snippet",
                body={
                    "snippet": {
                        "videoId": video_id,
                        "language": profile["default_language"],
                        "name": "Original",
                        "isDraft": False,
                    }
                },
                media_body=cap_media,
            ).execute()
            print(
                f"[youtube] Attached SRT subtitles ({profile['default_language']})",
                flush=True,
            )
        except Exception as exc:
            print(f"[youtube] Warning: SRT upload skipped ({exc})", flush=True)

    if thumb_file.exists():
        try:
            thumb_media = MediaFileUpload(str(thumb_file), mimetype="image/png")
            service.thumbnails().set(videoId=video_id, media_body=thumb_media).execute()
            print("[youtube] Attached custom thumbnail", flush=True)
        except Exception as exc:
            print(
                f"[youtube] Note: custom thumbnail skipped (verify channel phone if needed): {exc}",
                flush=True,
            )

    save_upload_record(
        src,
        channel_key=channel_key,
        video_id=video_id,
        privacy=privacy,
        path=history_path,
    )
    return video_id
