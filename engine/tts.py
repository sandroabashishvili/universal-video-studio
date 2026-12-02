from __future__ import annotations

import asyncio
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import edge_tts


@dataclass
class SubtitleCue:
    start_sec: float
    end_sec: float
    text: str


@dataclass
class SynthesisResult:
    audio_path: Path
    duration_sec: float
    cues: list[SubtitleCue]


def probe_duration(media_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(media_path),
    ]
    out = subprocess.check_output(cmd, text=True)
    data = json.loads(out)
    return float(data["format"]["duration"])


def _clean_text_for_tts(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text


def _group_word_events(word_events: list[tuple[float, float, str]], max_words: int = 5, max_chars: int = 34) -> list[SubtitleCue]:
    cues: list[SubtitleCue] = []
    buf_words: list[str] = []
    start: float | None = None
    end: float = 0.0

    for w_start, w_end, word in word_events:
        word = word.strip()
        if not word:
            continue
        candidate = " ".join(buf_words + [word])
        flush_for_punct = bool(buf_words) and buf_words[-1].endswith((".", "!", "?", ";", ":"))
        if buf_words and (len(buf_words) >= max_words or len(candidate) > max_chars or flush_for_punct):
            cues.append(SubtitleCue(start_sec=start or w_start, end_sec=max(end, (start or w_start) + 0.25), text=" ".join(buf_words)))
            buf_words = []
            start = None

        if start is None:
            start = w_start
        buf_words.append(word)
        end = w_end

    if buf_words and start is not None:
        cues.append(SubtitleCue(start_sec=start, end_sec=max(end, start + 0.30), text=" ".join(buf_words)))

    return cues


def _fallback_cues_from_text(text: str, duration_sec: float, max_words: int = 5, max_chars: int = 34) -> list[SubtitleCue]:
    words = text.split()
    if not words or duration_sec <= 0:
        return []

    chunks: list[str] = []
    buf: list[str] = []
    for w in words:
        candidate = " ".join(buf + [w])
        if buf and (len(buf) >= max_words or len(candidate) > max_chars):
            chunks.append(" ".join(buf))
            buf = [w]
        else:
            buf.append(w)
    if buf:
        chunks.append(" ".join(buf))

    total_chars = sum(max(len(c), 1) for c in chunks)
    cursor = 0.05
    usable = max(duration_sec - 0.12, 0.4)
    cues: list[SubtitleCue] = []
    for chunk in chunks:
        weight = max(len(chunk), 1) / total_chars
        seg_dur = max(usable * weight, 0.35)
        end = min(cursor + seg_dur, duration_sec - 0.02)
        cues.append(SubtitleCue(start_sec=cursor, end_sec=max(end, cursor + 0.2), text=chunk))
        cursor = end
    return cues


async def _synthesize_async(text: str, voice: str, rate: str, audio_path: Path) -> list[tuple[float, float, str]]:
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    word_events: list[tuple[float, float, str]] = []
    sentence_events: list[tuple[float, float, str]] = []

    audio_path.parent.mkdir(parents=True, exist_ok=True)
    with audio_path.open("wb") as f:
        async for chunk in communicate.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                f.write(chunk["data"])
            elif ctype == "WordBoundary":
                start = chunk["offset"] / 10_000_000.0
                dur = chunk["duration"] / 10_000_000.0
                word_events.append((start, start + dur, chunk.get("text", "")))
            elif ctype == "SentenceBoundary":
                start = chunk["offset"] / 10_000_000.0
                dur = chunk["duration"] / 10_000_000.0
                sentence_events.append((start, start + dur, chunk.get("text", "")))

    return word_events if word_events else sentence_events


def synthesize_scene_voice(text: str, voice: str, rate: str, audio_path: Path) -> SynthesisResult:
    cleaned = _clean_text_for_tts(text)
    if (voice.startswith("piper:") or voice.startswith("kokoro:")) and cleaned:
        from .tts_local import synthesize_local_piper

        return synthesize_local_piper(cleaned, audio_path=audio_path, voice_id=voice)
    if not cleaned:
        # Generate short silence if scene has no narration
        audio_path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                "-t", "3.0", "-c:a", "libmp3lame", "-q:a", "4", str(audio_path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return SynthesisResult(audio_path=audio_path, duration_sec=3.0, cues=[])

    events = asyncio.run(_synthesize_async(cleaned, voice=voice, rate=rate, audio_path=audio_path))
    duration = probe_duration(audio_path)

    if events:
        # If events came from SentenceBoundary (long strings), split each sentence cleanly
        expanded: list[tuple[float, float, str]] = []
        for s_start, s_end, seg_text in events:
            words = seg_text.split()
            if len(words) <= 1:
                expanded.append((s_start, s_end, seg_text))
            else:
                seg_dur = max(s_end - s_start, 0.3)
                sub_cues = _fallback_cues_from_text(seg_text, seg_dur)
                for sc in sub_cues:
                    expanded.append((s_start + sc.start_sec, s_start + sc.end_sec, sc.text))
        if len(events) > 0 and all(len(e[2].split()) <= 2 for e in events):
            cues = _group_word_events(events)
        else:
            cues = [SubtitleCue(a, b, t) for a, b, t in expanded]
    else:
        cues = _fallback_cues_from_text(cleaned, duration)

    return SynthesisResult(audio_path=audio_path, duration_sec=duration, cues=cues)


def _format_ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    hours = int(sec // 3600)
    minutes = int((sec % 3600) // 60)
    seconds = int(sec % 60)
    centis = int(round((sec - int(sec)) * 100))
    if centis >= 100:
        seconds += 1
        centis = 0
    return f"{hours}:{minutes:02d}:{seconds:02d}.{centis:02d}"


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


def write_ass_file(cues: Iterable[SubtitleCue], out_path: Path, width: int, height: int) -> Path:
    is_vertical = height > width
    font_size = 50 if is_vertical else 44
    margin_v = 230 if is_vertical else 75
    margin_lr = 70 if is_vertical else 110

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,{font_size},&H00FFFFFF,&H0000FFFF,&H00121826,&H96090F1A,-1,0,0,0,100,100,0,0,3,14,0,2,{margin_lr},{margin_lr},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for cue in cues:
        safe = cue.text.replace("{", "(").replace("}", ")").replace("\n", " ")
        lines.append(
            f"Dialogue: 0,{_format_ass_time(cue.start_sec)},{_format_ass_time(cue.end_sec)},Default,,0,0,0,,{safe}\n"
        )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("".join(lines), encoding="utf-8")
    return out_path


def write_srt_file(cues: Iterable[SubtitleCue], out_path: Path) -> Path:
    blocks: list[str] = []
    for idx, cue in enumerate(cues, start=1):
        blocks.append(
            f"{idx}\n{_format_srt_time(cue.start_sec)} --> {_format_srt_time(cue.end_sec)}\n{cue.text}\n"
        )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(blocks), encoding="utf-8")
    return out_path
