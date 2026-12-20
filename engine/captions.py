from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

from engine.tts_local import SubtitleCue


def _format_srt_time(sec: float) -> str:
    sec = max(0.0, sec)
    hours = int(sec // 3600)
    minutes = int((sec % 3600) // 60)
    seconds = int(sec % 60)
    millis = int(round((sec - int(sec)) * 1000))
    if millis >= 1000:
        seconds += 1
        millis = 0
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def write_srt_file(cues: Iterable[SubtitleCue], out_path: Path) -> Path:
    blocks = [
        f"{idx}\n{_format_srt_time(cue.start_sec)} --> {_format_srt_time(cue.end_sec)}\n{cue.text}\n"
        for idx, cue in enumerate(cues, start=1)
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(blocks), encoding="utf-8")
    return out_path


def _build_word_karaoke_chunks(
    text: str, duration_sec: float, max_words: int = 5, max_chars: int = 28
) -> list[dict]:
    normalized = re.sub(r"\s+", " ", (text or "")).strip()
    words = [w for w in normalized.split(" ") if w and w not in {"—", "–", "-"}]
    if not words or duration_sec <= 0.1:
        return []

    usable_start = 0.08
    usable_dur = max(duration_sec - 0.18, 0.3)
    weights = [
        max(len(w), 2) + (3 if w.endswith((".", "!", "?", ",")) else 0) for w in words
    ]
    total_w = sum(weights)

    word_timings: list[dict] = []
    cursor = usable_start
    for w, wt in zip(words, weights):
        dur = usable_dur * (wt / total_w)
        word_timings.append(
            {
                "word": w,
                "startSec": round(cursor, 3),
                "endSec": round(cursor + dur, 3),
            }
        )
        cursor += dur

    chunks: list[dict] = []
    buf: list[dict] = []
    for item in word_timings:
        cand = " ".join([x["word"] for x in buf] + [item["word"]])
        prev_w = buf[-1]["word"] if buf else ""
        is_ordinal_num = bool(re.fullmatch(r"\d+\.", prev_w))
        flush_punct = (
            bool(buf)
            and (not is_ordinal_num)
            and prev_w.endswith((".", "!", "?", ";", ":"))
        )
        if (
            buf
            and (not is_ordinal_num)
            and (len(buf) >= max_words or len(cand) > max_chars or flush_punct)
        ):
            chunks.append(
                {
                    "startSec": buf[0]["startSec"],
                    "endSec": buf[-1]["endSec"],
                    "words": buf,
                }
            )
            buf = [item]
        else:
            buf.append(item)
    if buf:
        chunks.append(
            {
                "startSec": buf[0]["startSec"],
                "endSec": buf[-1]["endSec"],
                "words": buf,
            }
        )
    return chunks


def _write_master_srt(remotion_scenes: list[dict], fps: int, out_srt: Path) -> Path:
    cues: list[SubtitleCue] = []
    cursor_sec = 0.0
    for sc in remotion_scenes:
        for ch in sc.get("subtitles", []):
            words = [w["word"] for w in ch.get("words", []) if w.get("word")]
            if not words:
                continue
            s = cursor_sec + float(ch.get("startSec", 0.0))
            e = cursor_sec + float(ch.get("endSec", 0.5))
            cues.append(
                SubtitleCue(start_sec=s, end_sec=max(e, s + 0.2), text=" ".join(words))
            )
        cursor_sec += float(sc.get("durationFrames", 30)) / max(fps, 1)
    return write_srt_file(cues, out_srt)


def _clean_german_gender_spacing(text: str) -> str:
    """Fix stray spaces around German gender colons/stars (e.g. 'Teamleiter :innen' or 'Personalentwickler: in')."""
    return re.sub(
        r"\s*([:*_])\s*(in|innen|r)\b", r"\1\2", text or "", flags=re.IGNORECASE
    )


def _short_job_hook(raw_title: str, max_len: int = 48) -> str:
    """Clean gender tag suffixes and trim a German job title to a crisp, high-CTR hook."""
    cleaned = _clean_german_gender_spacing(raw_title or "")
    cleaned = re.sub(
        r"\s*\((?:m/w/d|w/m/d|d/m/w|m/w/x|w/m/x|d/w/m)\)",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,;:-")
    if len(cleaned) <= max_len:
        return cleaned
    trimmed = cleaned[:max_len].rsplit(" ", 1)[0].rstrip(" ,;:-/")
    trimmed = re.sub(
        r"\s+(?:und|oder|für|der|die|das|im|in|am|bei)$",
        "",
        trimmed,
        flags=re.IGNORECASE,
    )
    return trimmed or cleaned[:max_len].strip()


def _write_upload_caption(
    out_txt: Path,
    brand_name: str,
    date_badge: str,
    website: str,
    lang: str,
    domain_style: str,
    remotion_scenes: list[dict],
    music_attribution: str = "",
) -> Path:
    cards = [s for s in remotion_scenes if s.get("kind") == "card"]
    hook = cards[0]["title"] if cards else brand_name
    if domain_style == "crypto":
        title_line = f"{hook} — What Traders Are Watching"
    elif domain_style == "hessen_jobs":
        lead_job = _short_job_hook(hook, max_len=48)
        raw_city = (
            str(cards[0].get("badge") or "").split("·")[0].strip() if cards else ""
        )
        lead_city = "Gießen" if raw_city.upper() == "GIESSEN" else raw_city.title()
        extra = max(len(cards) - 1, 0)
        if lead_job and lead_city and extra > 0:
            title_line = f"{lead_job} ({lead_city}) + {extra} Jobs in Hessen"
        elif lead_job and lead_city:
            title_line = f"{lead_job} ({lead_city}) — Jobs in Hessen"
        else:
            title_line = f"{lead_job or hook} — Jobs in Hessen"
    elif domain_style == "hessen":
        title_line = f"{hook} — Hessen Aktuell"
    else:
        title_line = f"{hook} | {brand_name} ({date_badge})"
    bullets = "\n".join(f"• {c['title']} ({c['source']})" for c in cards)

    attr_block = (
        f"{music_attribution.strip()}\n\n" if (music_attribution or "").strip() else ""
    )
    if lang == "de" and domain_style == "hessen_jobs":
        tags = "#JobsInHessen #HessenJobs #ÖffentlicherDienst #Kassel #Frankfurt #Wiesbaden #Karriere #Shorts"
        body = (
            f"TITEL:\n{title_line}\n\n"
            f"BESCHREIBUNG:\n"
            f"Aktuelle Stellenangebote im öffentlichen Dienst vom {date_badge}:\n"
            f"{bullets}\n\n"
            f"Alle offenen Stellen & direkte Bewerbungslinks: https://{website}\n"
            f"Hinweis: Symbolbilder (KI-generiert) · Alle Stellen richten sich an alle Geschlechter (w/m/d).\n\n"
            f"{attr_block}{tags}\n"
        )
    elif lang == "de":
        tags = (
            "#HessenAktuell #Hessen #Kassel #Frankfurt #Wiesbaden #Nachrichten #Shorts"
            if domain_style == "hessen"
            else "#Nachrichten #Deutschland #Aktuell #Shorts"
        )
        body = (
            f"TITEL:\n{title_line}\n\n"
            f"BESCHREIBUNG:\n"
            f"Die wichtigsten Meldungen vom {date_badge}:\n"
            f"{bullets}\n\n"
            f"Alle Details & Originalquellen: https://{website}\n"
            f"Hinweis: Symbolbilder (KI-generiert).\n\n"
            f"{attr_block}{tags}\n"
        )
    else:
        tags = (
            "#Bitcoin #CryptoNews #Crypto #BitcoinLiveSignals #Trading #Shorts #MarketUpdate"
            if domain_style == "crypto"
            else "#News #DailyBriefing #Shorts"
        )
        note_line = (
            "Note: AI-generated illustrative visuals. Not financial advice — for informational purposes only."
            if domain_style == "crypto"
            else "Note: AI-generated illustrative visuals."
        )
        body = (
            f"TITLE:\n{title_line}\n\n"
            f"DESCRIPTION:\n"
            f"Key stories for {date_badge}:\n"
            f"{bullets}\n\n"
            f"Full details & live updates: https://{website}\n"
            f"{note_line}\n\n"
            f"{attr_block}{tags}\n"
        )
    out_txt.write_text(body, encoding="utf-8")
    return out_txt
