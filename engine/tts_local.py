from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import requests
import soundfile as sf
from huggingface_hub import hf_hub_download
from piper import PiperVoice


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
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(media_path),
        ],
        text=True,
    )
    return float(json.loads(out)["format"]["duration"])


def _fallback_cues_from_text(
    text: str,
    duration_sec: float,
    max_words: int = 5,
    max_chars: int = 34,
) -> list[SubtitleCue]:
    words = [w for w in (text or "").split() if w not in {"—", "–", "-"}]
    if not words or duration_sec <= 0:
        return []
    chunks: list[str] = []
    buf: list[str] = []
    for w in words:
        cand = " ".join(buf + [w])
        if buf and (len(buf) >= max_words or len(cand) > max_chars):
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
        seg_dur = max(usable * (max(len(chunk), 1) / total_chars), 0.35)
        end = min(cursor + seg_dur, duration_sec - 0.02)
        cues.append(
            SubtitleCue(start_sec=cursor, end_sec=max(end, cursor + 0.2), text=chunk)
        )
        cursor = end
    return cues


DEFAULT_TTS_MODELS_DIR = Path("/mnt/s/Video_Studio/models/tts")

KOKORO_RELEASE_BASE = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
)
KOKORO_MODEL_FILE = "kokoro-v1.0.onnx"
KOKORO_VOICES_FILE = "voices-v1.0.bin"

LOCAL_PIPER_VOICES: dict[str, dict[str, str]] = {
    "piper:thorsten_emotional": {
        "repo_id": "rhasspy/piper-voices",
        "filename": "de/de_DE/thorsten_emotional/medium/de_DE-thorsten_emotional-medium.onnx",
        "lang": "de",
        "label": "Thorsten Emotional (DE · Local Piper)",
    },
    "piper:thorsten_high": {
        "repo_id": "rhasspy/piper-voices",
        "filename": "de/de_DE/thorsten/high/de_DE-thorsten-high.onnx",
        "lang": "de",
        "label": "Thorsten High (DE · Local Piper)",
    },
    "piper:ryan_high": {
        "repo_id": "rhasspy/piper-voices",
        "filename": "en/en_US/ryan/high/en_US-ryan-high.onnx",
        "lang": "en",
        "label": "Ryan High (EN · Local Piper)",
    },
    "piper:lessac_high": {
        "repo_id": "rhasspy/piper-voices",
        "filename": "en/en_US/lessac/high/en_US-lessac-high.onnx",
        "lang": "en",
        "label": "Lessac High (EN · Local Piper)",
    },
}

LOCAL_KOKORO_VOICES: dict[str, dict[str, str]] = {
    "kokoro:am_michael": {
        "voice": "am_michael",
        "lang": "en-us",
        "pack": "en",
        "label": "Michael (EN · Kokoro-82M Male)",
    },
    "kokoro:af_heart": {
        "voice": "af_heart",
        "lang": "en-us",
        "pack": "en",
        "label": "Heart (EN · Kokoro-82M Female)",
    },
    "kokoro:am_adam": {
        "voice": "am_adam",
        "lang": "en-us",
        "pack": "en",
        "label": "Adam (EN · Kokoro-82M Male)",
    },
    "kokoro:af_sarah": {
        "voice": "af_sarah",
        "lang": "en-us",
        "pack": "en",
        "label": "Sarah (EN · Kokoro-82M Female)",
    },
    "kokoro:martin": {
        "voice": "martin",
        "lang": "de",
        "pack": "de_martin",
        "label": "Martin (DE · Kokoro-82M Male)",
    },
}

LOCAL_GERMAN_VOICES = LOCAL_PIPER_VOICES

DEFAULT_VOICE_FOR_LANG: dict[str, str] = {
    "de": "kokoro:martin",
    "en": "kokoro:am_michael",
}

_LOADED_PIPER_CACHE: dict[str, PiperVoice] = {}
_LOADED_KOKORO: dict[str, object] = {}


def default_piper_voice_for_lang(lang: str) -> str:
    code = (lang or "de").lower().split("-")[0]
    return DEFAULT_VOICE_FOR_LANG.get(code, "kokoro:am_michael")


def _download_file(url: str, dest: Path) -> Path:
    if dest.exists() and dest.stat().st_size > 1024:
        return dest
    if not url.startswith("https://"):
        raise ValueError(f"Only HTTPS model downloads are permitted: {url}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"[tts_local] Downloading {dest.name} -> {dest} ...", flush=True)
    with requests.get(url, stream=True, timeout=180) as resp:
        resp.raise_for_status()
        with tmp.open("wb") as fh:
            for chunk in resp.iter_content(chunk_size=1024 * 256):
                if chunk:
                    fh.write(chunk)
    shutil.move(str(tmp), str(dest))
    return dest


def _ensure_kokoro(pack: str = "en", models_dir: Path = DEFAULT_TTS_MODELS_DIR):
    if pack in _LOADED_KOKORO:
        return _LOADED_KOKORO[pack]
    from kokoro_onnx import Kokoro

    if pack == "de_martin":
        kdir = models_dir / "kokoro_martin"
        kdir.mkdir(parents=True, exist_ok=True)
        model_path = hf_hub_download(
            repo_id="Godelaune/Kokoro-82M-ONNX-German-Martin",
            filename="kokoro-martin.onnx",
            revision="a1cba7fbf0e72fbae38f0a3a48ce0dc8e6077804",
            local_dir=str(kdir),
        )
        voices_path = hf_hub_download(
            repo_id="Godelaune/Kokoro-82M-ONNX-German-Martin",
            filename="voices-martin.npz",
            revision="a1cba7fbf0e72fbae38f0a3a48ce0dc8e6077804",
            local_dir=str(kdir),
        )
        # Ensure official German normalizer files are downloaded too
        for helper in ("german_text_rules.py", "onnx-docker/tts_normalizer.py"):
            try:
                hf_hub_download(
                    repo_id="Godelaune/Kokoro-82M-ONNX-German-Martin",
                    filename=helper,
                    revision="a1cba7fbf0e72fbae38f0a3a48ce0dc8e6077804",
                    local_dir=str(kdir),
                )
            except Exception:
                pass
        _LOADED_KOKORO[pack] = Kokoro(str(model_path), str(voices_path))
        return _LOADED_KOKORO[pack]

    kdir = models_dir / "kokoro_en"
    model_path = _download_file(
        f"{KOKORO_RELEASE_BASE}/{KOKORO_MODEL_FILE}", kdir / KOKORO_MODEL_FILE
    )
    voices_path = _download_file(
        f"{KOKORO_RELEASE_BASE}/{KOKORO_VOICES_FILE}", kdir / KOKORO_VOICES_FILE
    )
    _LOADED_KOKORO[pack] = Kokoro(str(model_path), str(voices_path))
    return _LOADED_KOKORO[pack]


def _ensure_piper_model(
    voice_id: str, models_dir: Path = DEFAULT_TTS_MODELS_DIR
) -> Path:
    meta = LOCAL_PIPER_VOICES.get(
        voice_id, LOCAL_PIPER_VOICES["piper:thorsten_emotional"]
    )
    models_dir.mkdir(parents=True, exist_ok=True)
    onnx_path = hf_hub_download(
        repo_id=meta["repo_id"],
        filename=meta["filename"],
        revision="670c4b326e8dfbdbbe6c14a9c5f56d4bb93dcd05",
        local_dir=str(models_dir),
    )
    hf_hub_download(
        repo_id=meta["repo_id"],
        filename=meta["filename"] + ".json",
        revision="670c4b326e8dfbdbbe6c14a9c5f56d4bb93dcd05",
        local_dir=str(models_dir),
    )
    return Path(onnx_path)


def _master_voice_wav(wav_path: Path) -> None:
    """Warm broadcast audio polish: removes metallic TTS harshness and normalizes loudness."""
    tmp_path = wav_path.with_suffix(".mastered.wav")
    af = (
        "highpass=f=75,"
        "equalizer=f=180:width_type=q:width=1.2:g=2.2,"
        "equalizer=f=3400:width_type=q:width=1.4:g=-2.8,"
        "equalizer=f=7200:width_type=q:width=1.2:g=-2.0,"
        "acompressor=threshold=-18dB:ratio=2.4:attack=15:release=120:makeup=2,"
        "loudnorm=I=-16:TP=-1.5:LRA=11"
    )
    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(wav_path),
            "-af",
            af,
            "-ar",
            "44100",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(tmp_path),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if proc.returncode == 0 and tmp_path.exists():
        shutil.move(str(tmp_path), str(wav_path))
    elif tmp_path.exists():
        tmp_path.unlink(missing_ok=True)


_DE_ONES = {
    0: "",
    1: "eins",
    2: "zwei",
    3: "drei",
    4: "vier",
    5: "fünf",
    6: "sechs",
    7: "sieben",
    8: "acht",
    9: "neun",
    10: "zehn",
    11: "elf",
    12: "zwölf",
    13: "dreizehn",
    14: "vierzehn",
    15: "fünfzehn",
    16: "sechzehn",
    17: "siebzehn",
    18: "achtzehn",
    19: "neunzehn",
}
_DE_TENS = {
    20: "zwanzig",
    30: "dreißig",
    40: "vierzig",
    50: "fünfzig",
    60: "sechzig",
    70: "siebzig",
    80: "achtzig",
    90: "neunzig",
}


def _german_year_to_words(year: int) -> str:
    """Convert 2000..2099 into spoken German cardinal words so dates never become ordinals."""
    rest = year - 2000
    if rest == 0:
        return "zweitausend"
    if rest < 20:
        return f"zweitausend{_DE_ONES[rest]}"
    ones = rest % 10
    tens = rest - ones
    if ones == 0:
        return f"zweitausend{_DE_TENS[tens]}"
    one_word = "ein" if ones == 1 else _DE_ONES[ones]
    return f"zweitausend{one_word}und{_DE_TENS[tens]}"


def _strip_espeak_lang_tags(phonemes: str) -> str:
    """Remove espeak-ng inline language markers like (en)/(de) that Kokoro would pronounce aloud."""
    return re.sub(r"\([a-z]{2,3}(?:-[a-z]{2,3})?\)", "", phonemes)


def _normalize_german_for_kokoro(
    text: str, models_dir: Path = DEFAULT_TTS_MODELS_DIR
) -> str:
    # 1. Convert 4-digit years (2000-2099) to cardinal words BEFORE German normalizer turns "2025." into an ordinal
    pre = re.sub(
        r"\b(20\d{2})\b", lambda m: _german_year_to_words(int(m.group(1))), text
    )
    # 2. Phonetic fixes strictly for German TTS (never alters screen cards or SRT text)
    de_replacements = (
        (r"\bT-Wagen\b", "Tee-Wagen"),
        (r"\bAlstom\b", "Alstomm"),
        (r"\bTVöD\b", "TV-ÖD"),
        (r"\bAmtfluencer\b", "Amt-Fluenser"),
        (r"\bUpdate\b", "Apdejt"),
    )
    for pattern, repl in de_replacements:
        pre = re.sub(pattern, repl, pre)

    kdir = models_dir / "kokoro_martin"
    norm_dir = kdir / "onnx-docker"
    if (norm_dir / "tts_normalizer.py").exists():
        for p in (str(norm_dir), str(kdir)):
            if p not in sys.path:
                sys.path.insert(0, p)
        try:
            from tts_normalizer import normalize_tts_text  # type: ignore

            return normalize_tts_text(pre)
        except Exception:
            pass
    return pre


def _normalize_english_for_kokoro(text: str) -> str:
    """Normalize currencies, compact suffixes, and percentages strictly for English TTS speech."""
    out = text
    scale_map = {"k": "thousand", "m": "million", "b": "billion", "t": "trillion"}

    # $1.5M / $52K / $1T / $87B -> "1.5 million dollars"
    out = re.sub(
        r"\$(\d+(?:[.,]\d+)?)\s*([kKmMbBtT])\b",
        lambda m: f"{m.group(1)} {scale_map[m.group(2).lower()]} dollars",
        out,
    )
    # $1 trillion / $87 billion / $20.5 million / $500 thousand -> "1 trillion dollars"
    out = re.sub(
        r"\$(\d+(?:[.,]\d+)?)\s+(thousand|million|billion|trillion)\b",
        r"\1 \2 dollars",
        out,
        flags=re.IGNORECASE,
    )
    # $52,000 / $40,833.50 -> "52,000 dollars"
    out = re.sub(r"\$(\d[\d,]*(?:\.\d+)?)\b", r"\1 dollars", out)
    # €2.8M / €150 -> "2.8 million euros" / "150 euros"
    out = re.sub(
        r"€(\d+(?:[.,]\d+)?)\s*([kKmMbBtT])\b",
        lambda m: f"{m.group(1)} {scale_map[m.group(2).lower()]} euros",
        out,
    )
    out = re.sub(r"€(\d[\d,]*(?:\.\d+)?)\b", r"\1 euros", out)
    # 87% -> "87 percent"
    out = re.sub(r"(\d+(?:\.\d+)?)%", r"\1 percent", out)
    return out


def _split_sentences_clean(text: str) -> list[str]:
    # Split only at real sentence endings, never on German ordinal dates like "1. Dezember"
    parts = re.split(r"(?<!\b\d\.)(?<!\b\d\d\.)(?<=[.!?])\s+(?=\S)", text.strip())
    return [p.strip() for p in parts if p and p.strip()]


def synthesize_local_kokoro(
    text: str,
    audio_path: Path,
    voice_id: str = "kokoro:am_michael",
    models_dir: Path = DEFAULT_TTS_MODELS_DIR,
    speed: float | None = None,
    master_audio: bool = True,
) -> SynthesisResult:
    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    audio_path.parent.mkdir(parents=True, exist_ok=True)
    meta = LOCAL_KOKORO_VOICES.get(voice_id, LOCAL_KOKORO_VOICES["kokoro:am_michael"])
    pack = meta.get("pack", "en")

    kokoro = _ensure_kokoro(pack=pack, models_dir=models_dir)
    use_speed = speed if speed is not None else (1.10 if pack == "de_martin" else 1.02)

    spoken_text = (
        _normalize_german_for_kokoro(cleaned, models_dir=models_dir)
        if pack == "de_martin"
        else _normalize_english_for_kokoro(cleaned)
    )
    sentences = _split_sentences_clean(spoken_text) or [spoken_text]

    # Synthesize sentence-by-sentence with natural 0.28s pause between sentences (critical for German Kokoro!)
    pause_sec = 0.28 if pack == "de_martin" else 0.18
    chunks_audio: list[np.ndarray] = []
    sr = 24000
    for idx, sent in enumerate(sentences):
        safe = re.sub(r'[«‹–""„“]', ",", sent).strip()
        if not safe:
            continue
        if pack == "de_martin":
            raw_ph = kokoro.tokenizer.phonemize(safe, lang=meta["lang"])
            clean_ph = _strip_espeak_lang_tags(raw_ph).strip()
            if not clean_ph:
                continue
            seg, sr = kokoro.create(
                clean_ph, voice=meta["voice"], speed=use_speed, is_phonemes=True
            )
        else:
            seg, sr = kokoro.create(
                safe, voice=meta["voice"], speed=use_speed, lang=meta["lang"]
            )
        chunks_audio.append(np.asarray(seg, dtype=np.float32))
        if idx < len(sentences) - 1:
            chunks_audio.append(np.zeros(int(sr * pause_sec), dtype=np.float32))

    samples = (
        np.concatenate(chunks_audio)
        if chunks_audio
        else np.zeros(int(sr * 1.0), dtype=np.float32)
    )
    wav_path = audio_path.with_suffix(".wav")
    sf.write(str(wav_path), samples, sr)

    if master_audio:
        _master_voice_wav(wav_path)

    duration = probe_duration(wav_path)
    cues = _fallback_cues_from_text(cleaned, duration, max_words=5, max_chars=34)
    return SynthesisResult(audio_path=wav_path, duration_sec=duration, cues=cues)


def synthesize_local_piper(
    text: str,
    audio_path: Path,
    voice_id: str = "piper:thorsten_emotional",
    models_dir: Path = DEFAULT_TTS_MODELS_DIR,
    master_audio: bool = True,
) -> SynthesisResult:
    if voice_id.startswith("kokoro:"):
        return synthesize_local_kokoro(
            text=text,
            audio_path=audio_path,
            voice_id=voice_id,
            models_dir=models_dir,
            master_audio=master_audio,
        )

    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    audio_path.parent.mkdir(parents=True, exist_ok=True)

    if voice_id not in _LOADED_PIPER_CACHE:
        onnx_path = _ensure_piper_model(voice_id, models_dir=models_dir)
        _LOADED_PIPER_CACHE[voice_id] = PiperVoice.load(str(onnx_path))

    voice = _LOADED_PIPER_CACHE[voice_id]
    wav_path = audio_path.with_suffix(".wav")
    with wave.open(str(wav_path), "wb") as wf:
        if hasattr(voice, "synthesize_wav"):
            voice.synthesize_wav(cleaned, wf)
        else:
            voice.synthesize(cleaned, wf)

    if master_audio:
        _master_voice_wav(wav_path)

    duration = probe_duration(wav_path)
    cues = _fallback_cues_from_text(cleaned, duration, max_words=5, max_chars=34)
    return SynthesisResult(audio_path=wav_path, duration_sec=duration, cues=cues)
