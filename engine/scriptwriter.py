from __future__ import annotations

import json
import re
import subprocess
import time
from contextlib import contextmanager
from typing import Any, Iterator

import requests

OLLAMA_BASE = "http://127.0.0.1:11434"
OLLAMA_URL = f"{OLLAMA_BASE}/api/generate"
DEFAULT_OLLAMA_MODEL = "qwen2.5:7b"

_DE_MARKERS = {
    "der", "die", "das", "und", "für", "mit", "von", "auf", "den", "des",
    "dem", "ein", "eine", "einer", "wird", "werden", "nicht", "auch", "aus",
    "bei", "über", "nach", "stadt", "hessen", "polizei", "uhr", "euro",
}
_EN_MARKERS = {
    "the", "and", "for", "with", "from", "that", "this", "will", "have",
    "has", "are", "was", "after", "into", "over", "market", "bitcoin",
    "crypto", "price", "trading", "exchange", "million", "billion", "new",
}


def detect_language_from_items(items: list[dict[str, Any]]) -> str:
    """Fast, zero-dependency language detector ('de' or 'en') from news items."""
    text = " ".join(
        f"{it.get('title', '')} {it.get('summary', '')}" for it in items[:8]
    ).lower()
    if any(ch in text for ch in "äöüß"):
        de_umlaut_bonus = 6
    else:
        de_umlaut_bonus = 0
    tokens = re.findall(r"[a-zäöüß]+", text)
    de_hits = sum(1 for t in tokens if t in _DE_MARKERS) + de_umlaut_bonus
    en_hits = sum(1 for t in tokens if t in _EN_MARKERS)
    return "de" if de_hits >= en_hits else "en"


def list_ollama_models(base_url: str = OLLAMA_BASE) -> list[str]:
    try:
        r = requests.get(f"{base_url}/api/tags", timeout=3)
        r.raise_for_status()
        data = r.json()
        return [m.get("name", "") for m in data.get("models", []) if m.get("name")]
    except Exception:
        return []


@contextmanager
def ensure_ollama_running(base_url: str = OLLAMA_BASE) -> Iterator[list[str]]:
    """Start a temporary ollama serve if not running, and stop it cleanly afterwards."""
    existing = list_ollama_models(base_url)
    if existing:
        yield existing
        return

    proc = subprocess.Popen(
        ["ollama", "serve"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        models: list[str] = []
        for _ in range(30):
            models = list_ollama_models(base_url)
            if models:
                break
            time.sleep(0.5)
        if not models:
            raise RuntimeError("Ollama started, but no local models were found.")
        yield models
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def pick_best_model(available: list[str], preferred: str | None = None) -> str:
    if preferred and preferred in available:
        return preferred
    for candidate in ["gemma3:4b", "gemma3:12b", "qwen2.5:7b", "llama3.1:8b", "qwen2.5-coder:7b"]:
        for m in available:
            if m == candidate or m.startswith(candidate + ":"):
                return m
    return available[0]


def _strip_bureau_prefixes(text: str) -> str:
    return re.sub(r"^(?:POL|FW|BPOL)-[A-ZÄÖÜ]{1,4}\s*:\s*", "", (text or "").strip()).strip()


def rewrite_news_to_script(
    items: list[dict[str, Any]],
    date_spoken: str,
    lang: str = "de",
    brand_name: str = "Hessen Aktuell",
    domain_style: str = "hessen",
    model: str | None = None,
    timeout: int = 180,
) -> dict[str, Any]:
    """Use local Ollama to turn raw news items into lively narration (DE or EN) + clean visual prompts."""
    compact_items = [
        {
            "index": i + 1,
            "badge_hint": it.get("city") or it.get("topic") or it.get("source") or it.get("source_name") or "",
            "title": _strip_bureau_prefixes(it.get("title", "")),
            "summary": _strip_bureau_prefixes(it.get("summary", ""))[:420],
            "source_name": it.get("source_name") or it.get("source") or "",
        }
        for i, it in enumerate(items)
    ]

    if lang == "en":
        example_stories = ",\n".join(
            f"""    {{
      "index": {i + 1},
      "badge": "SHORT CATEGORY OR ASSET TAG (e.g. BITCOIN · ETF, CRYPTO · EXCHANGE)",
      "headline": "Punchy English headline for story {i + 1} (max 58 chars)",
      "card_summary": "Crisp 1-2 sentence English summary for story {i + 1} (max 145 chars, complete sentences)",
      "voiceover": "Natural broadcast English narration for story {i + 1} (22-30 words, 2 short crisp sentences)",
      "image_prompt": "Cinematic editorial photograph matching story {i + 1}, moody modern finance/technology aesthetic, no text, no charts with letters, no close-up faces"
    }}"""
            for i in range(len(compact_items))
        )

        visual_guidance = (
            "Modern financial/crypto editorial photography: glowing golden metallic coin sculptures, "
            "sleek dark architectural skyscrapers at twilight, modern glass trading floors from afar, "
            "abstract fiber-optic light trails, vault doors, central bank neoclassical facades. "
            "NO text, NO letters, NO numbers, NO readable screens/charts, NO close-up faces or hands."
            if domain_style == "crypto"
            else "Realistic cinematic editorial scenes matching each story. NO text, NO letters, NO displays, NO close-up faces or hands."
        )

        prompt = f"""You are a senior TV and social-media news editor for "{brand_name}".
Date: {date_spoken}.

Turn ALL {len(compact_items)} news items below into a punchy, authoritative 45-second English video script.

STRICT RULES:
1. LANGUAGE: Every single field MUST be natural, broadcast-quality ENGLISH.
2. COUNT: The JSON array "stories" MUST contain exactly {len(compact_items)} items (index 1 to {len(compact_items)}) — one for EACH story!
3. FACTS: Never invent numbers, prices, or facts not present in the provided items. Spell out abbreviations naturally for speech (e.g. "$500,000" -> "500 thousand dollars", "Nov. 30" -> "November 30th", "Dec. 1" -> "December 1st").
4. PACE: Each story voiceover must be 22 to 30 words (2 crisp sentences).
5. IMAGE PROMPTS ("image_prompt"): {visual_guidance}

Respond ONLY with valid JSON in this exact structure:
{{
  "intro_voiceover": "Welcome to {brand_name} for {date_spoken}. Here are three key stories moving the market today.",
  "stories": [
{example_stories}
  ],
  "outro_voiceover": "Full breakdown and live signals are available on {brand_name}. Follow for daily updates."
}}

NEWS ITEMS:
{json.dumps(compact_items, ensure_ascii=False, indent=2)}
"""
        fallback_outro = f"Full details and live updates are on {brand_name}. Follow for tomorrow's briefing."
    else:
        example_stories = ",\n".join(
            f"""    {{
      "index": {i + 1},
      "badge": "STADT · THEMA (z.B. KASSEL · KULTUR)",
      "headline": "Präzise, korrekte deutsche Überschrift für Meldung {i + 1} (max 56 Zeichen)",
      "card_summary": "Kurze, grammatikalisch vollständige Zusammenfassung für Meldung {i + 1} (max 140 Zeichen)",
      "voiceover": "Natürlicher deutscher Sprechertext für Meldung {i + 1} (22-30 Wörter, 2 kurze Sätze)",
      "image_prompt": "Specific English photo description showing the EXACT main object/place of story {i + 1} in Germany (e.g. historic stone monument building, modern city tram on rails, parked white hatchback car on street at dusk), cinematic photography, no text, no close-up faces"
    }}"""
            for i in range(len(compact_items))
        )

        prompt = f"""Du bist ein erfahrener deutscher TV-Nachrichtenredakteur für "{brand_name}".
Datum heute: {date_spoken}.

Erstelle aus ALLEN {len(compact_items)} Meldungen unten ein präzises, lebendiges deutsches Video-Skript.

WICHTIGE REGELN FÜR TEXT:
1. SPRACHE: intro_voiceover, badge, headline, card_summary, voiceover und outro_voiceover MÜSSEN zu 100% auf korrektem, natürlichem DEUTSCH sein!
2. ANZAHL: "stories" MUSS genau {len(compact_items)} Einträge enthalten (index 1 bis {len(compact_items)}).
3. FAKTEN & SINN: Verändere NIEMALS die Bedeutung! Ein "Zusammenstoß" ist ein "Unfall", KEIN "Streit"! Jeder Satz in card_summary und voiceover MUSS grammatikalisch vollständig enden (mit Verb und Punkt!).
4. SPRECHERFREUNDLICH: Keine Abkürzungen ("z.B." -> "zum Beispiel", "bzw." -> "beziehungsweise", "Pkw" -> "Auto"). 22 bis 30 Wörter pro Meldung.

SEHR WICHTIG — BILD-PROMPTS ("image_prompt", auf ENGLISCH):
5. JEDES Bild MUSS das KONKRETE HAUPTMOTIV genau dieser Meldung zeigen — KEINE allgemeinen Wälder, Flüsse, Kanäle oder Wiesen, außer die Meldung handelt wirklich von Natur!
   Beispiele für exakte Zuordnung:
   - Denkmal / Altbau / Kultur / Museum -> "historic German heritage building facade and ornate stone architecture in Kassel, golden daylight, architectural photography"
   - Straßenbahn / Unfall / Verkehr -> "modern German city tram moving on steel street rails in Frankfurt urban intersection, moody overcast daylight, documentary street photography"
   - Auto aufgebrochen / Einbruch / Polizei -> "white Volkswagen hatchback car parked along a quiet German cobblestone residential street at dusk, subtle distant blue police light glow on wet asphalt"
   - Balkonkraftwerk / Strom / Energie -> "black solar panel mounted on a modern German apartment balcony railing in warm sunlight"
   - Schule / Bibliothek / Rathaus -> das konkrete Gebäude / Klassenraum / Bücherregale in warmem Licht.
6. Keine Buchstaben, keine Schilder mit Text, keine Bildschirme, keine Nahaufnahmen von Gesichtern oder Händen.

Antworte AUSSCHLIESSLICH mit gültigem JSON exakt in dieser Struktur:
{{
  "intro_voiceover": "Willkommen bei {brand_name} am {date_spoken}. Hier sind drei wichtige Meldungen aus der Region.",
  "stories": [
{example_stories}
  ],
  "outro_voiceover": "Alle Details und Quellen findest du auf {brand_name}. Bis zum nächsten Update!"
}}

MELDUNGEN:
{json.dumps(compact_items, ensure_ascii=False, indent=2)}
"""
        fallback_outro = f"Alle Details und Originalquellen findest du auf {brand_name}. Bis zum nächsten Update!"

    with ensure_ollama_running() as available:
        chosen_model = pick_best_model(available, preferred=model)
        last_err: Exception | None = None
        for attempt in range(1, 3):
            print(f"[scriptwriter] Generating {lang.upper()} script with local Ollama ({chosen_model}, attempt {attempt})...", flush=True)
            resp = requests.post(
                OLLAMA_URL,
                json={
                    "model": chosen_model,
                    "prompt": prompt,
                    "format": "json",
                    "stream": False,
                    "keep_alive": 0,
                    "options": {"temperature": 0.3, "num_ctx": 4096},
                },
                timeout=timeout,
            )
            resp.raise_for_status()
            raw_text = (resp.json().get("response") or "").strip()
            match = re.search(r"\{.*\}", raw_text, flags=re.DOTALL)
            if not match:
                last_err = ValueError(f"Ollama returned non-JSON response: {raw_text[:200]}")
                continue
            parsed = json.loads(match.group(0))
            stories = parsed.get("stories")
            if not isinstance(stories, list) or len(stories) < len(compact_items):
                last_err = ValueError(
                    f"Expected {len(compact_items)} stories, got {len(stories) if isinstance(stories, list) else 0}"
                )
                continue
            outro = (parsed.get("outro_voiceover") or "").strip()
            if not outro or (lang == "de" and any(w in outro.lower() for w in ["stay tuned", "subscribe", "more news"])):
                parsed["outro_voiceover"] = fallback_outro
            return parsed

        raise last_err or RuntimeError("Ollama script generation failed")
