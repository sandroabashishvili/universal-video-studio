from __future__ import annotations

import re
import wave
from pathlib import Path

from huggingface_hub import hf_hub_download
from piper import PiperVoice

from .tts import SynthesisResult, _fallback_cues_from_text, probe_duration

DEFAULT_TTS_MODELS_DIR = Path("/mnt/s/Video_Studio/models/tts")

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

# Backwards-compatible alias
LOCAL_GERMAN_VOICES = LOCAL_PIPER_VOICES

DEFAULT_VOICE_FOR_LANG: dict[str, str] = {
    "de": "piper:thorsten_emotional",
    "en": "piper:ryan_high",
}

_LOADED_PIPER_CACHE: dict[str, PiperVoice] = {}


def default_piper_voice_for_lang(lang: str) -> str:
    code = (lang or "de").lower().split("-")[0]
    return DEFAULT_VOICE_FOR_LANG.get(code, "piper:ryan_high")


def _ensure_piper_model(voice_id: str, models_dir: Path = DEFAULT_TTS_MODELS_DIR) -> Path:
    meta = LOCAL_PIPER_VOICES.get(voice_id, LOCAL_PIPER_VOICES["piper:thorsten_emotional"])
    models_dir.mkdir(parents=True, exist_ok=True)
    onnx_path = hf_hub_download(
        repo_id=meta["repo_id"],
        filename=meta["filename"],
        local_dir=str(models_dir),
    )
    hf_hub_download(
        repo_id=meta["repo_id"],
        filename=meta["filename"] + ".json",
        local_dir=str(models_dir),
    )
    return Path(onnx_path)


def synthesize_local_piper(
    text: str,
    audio_path: Path,
    voice_id: str = "piper:thorsten_emotional",
    models_dir: Path = DEFAULT_TTS_MODELS_DIR,
) -> SynthesisResult:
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

    duration = probe_duration(wav_path)
    cues = _fallback_cues_from_text(cleaned, duration, max_words=5, max_chars=34)
    return SynthesisResult(audio_path=wav_path, duration_sec=duration, cues=cues)
