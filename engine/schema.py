from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

STUDIO_ROOT = Path(__file__).resolve().parent.parent
PRESETS_DIR = STUDIO_ROOT / "presets"
DEFAULT_OUTPUT_ROOT = Path("/mnt/s/Video_Studio/output")

FORMAT_DIMENSIONS: dict[str, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
}

VOICE_CATALOG: dict[str, list[dict[str, str]]] = {
    "de-DE": [
        {"id": "de-DE-ConradNeural", "label": "Conrad (DE · Männlich)"},
        {"id": "de-DE-KatjaNeural", "label": "Katja (DE · Weiblich)"},
        {"id": "de-DE-KillianNeural", "label": "Killian (DE · Männlich)"},
        {"id": "de-DE-AmalaNeural", "label": "Amala (DE · Weiblich)"},
    ],
    "ka-GE": [
        {"id": "ka-GE-GiorgiNeural", "label": "Giorgi (KA · კაცი)"},
        {"id": "ka-GE-EkaNeural", "label": "Eka (KA · ქალი)"},
    ],
    "en-US": [
        {"id": "en-US-AndrewNeural", "label": "Andrew (EN · Male)"},
        {"id": "en-US-AvaNeural", "label": "Ava (EN · Female)"},
        {"id": "en-US-GuyNeural", "label": "Guy (EN · Male)"},
    ],
    "ru-RU": [
        {"id": "ru-RU-DmitryNeural", "label": "Dmitry (RU · Мужской)"},
        {"id": "ru-RU-SvetlanaNeural", "label": "Svetlana (RU · Женский)"},
    ],
}


@dataclass
class ThemeConfig:
    bg_top: str = "#0B1324"
    bg_bottom: str = "#111F38"
    accent: str = "#E11D48"
    accent_secondary: str = "#38BDF8"
    card_bg: str = "#0B1220"
    text_primary: str = "#F8FAFC"
    text_secondary: str = "#CBD5E1"


@dataclass
class SceneSpec:
    kind: str = "card"  # "intro" | "card" | "outro"
    badge: str = ""
    title: str = ""
    body: str = ""
    source: str = ""
    voiceover: str = ""
    media_path: str = ""
    min_duration: float = 3.0
    pause_after: float = 0.45
    zoom_direction: str = "in"  # "in" | "out"


@dataclass
class VideoProject:
    project_id: str = "demo_video"
    brand_name: str = "HESSEN AKTUELL"
    date_label: str = ""
    website: str = ""
    logo_path: str = ""
    format: str = "9:16"
    fps: int = 30
    language: str = "de-DE"
    voice: str = "de-DE-ConradNeural"
    speech_rate: str = "+4%"
    subtitles: bool = True
    music_path: str = ""
    music_volume: float = 0.11
    transition_duration: float = 0.30
    output_dir: str = ""
    output_filename: str = ""
    theme: ThemeConfig = field(default_factory=ThemeConfig)
    scenes: list[SceneSpec] = field(default_factory=list)

    @property
    def resolution(self) -> tuple[int, int]:
        return FORMAT_DIMENSIONS.get(self.format, FORMAT_DIMENSIONS["9:16"])

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VideoProject":
        raw = dict(data)
        preset_name = raw.pop("preset", None)
        merged: dict[str, Any] = {}
        if preset_name:
            merged.update(load_preset(preset_name))

        theme_data = dict(merged.get("theme", {}))
        theme_data.update(raw.pop("theme", {}) or {})
        merged.update({k: v for k, v in raw.items() if k != "scenes"})

        scenes_raw = data.get("scenes", [])
        scenes = [
            SceneSpec(
                kind=s.get("kind", "card"),
                badge=s.get("badge", ""),
                title=s.get("title", ""),
                body=s.get("body", ""),
                source=s.get("source", ""),
                voiceover=s.get("voiceover", ""),
                media_path=s.get("media_path", "") or s.get("media", ""),
                min_duration=float(s.get("min_duration", 3.0)),
                pause_after=float(s.get("pause_after", 0.45)),
                zoom_direction=s.get("zoom_direction", "in"),
            )
            for s in scenes_raw
        ]

        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in merged.items() if k in valid_fields and k not in {"theme", "scenes"}}
        valid_theme = {f.name for f in ThemeConfig.__dataclass_fields__.values()}
        theme = ThemeConfig(**{k: v for k, v in theme_data.items() if k in valid_theme})

        return cls(**filtered, theme=theme, scenes=scenes)

    @classmethod
    def from_json_file(cls, path: Path) -> "VideoProject":
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls.from_dict(data)

    def save_json(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")


def load_preset(name: str) -> dict[str, Any]:
    path = PRESETS_DIR / f"{name}.json"
    if not path.exists():
        raise FileNotFoundError(f"Preset not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def list_presets() -> list[str]:
    if not PRESETS_DIR.exists():
        return []
    return sorted(p.stem for p in PRESETS_DIR.glob("*.json"))
