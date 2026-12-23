from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import requests

OLLAMA_BASE = "http://127.0.0.1:11434"
OLLAMA_URL = f"{OLLAMA_BASE}/api/generate"
DEFAULT_OLLAMA_MODEL = "gemma3:12b"


def resolve_ollama_binary() -> str:
    """Prefer OLLAMA_BIN or the newest user-installed ~/.local/opt/ollama-*/bin/ollama, else PATH."""
    env_bin = (os.environ.get("OLLAMA_BIN") or "").strip()
    if env_bin and Path(env_bin).is_file() and os.access(env_bin, os.X_OK):
        return env_bin

    opt_dir = Path.home() / ".local" / "opt"
    if opt_dir.is_dir():
        candidates: list[tuple[tuple[int, ...], Path]] = []
        for entry in opt_dir.glob("ollama-*/bin/ollama"):
            if entry.is_file() and os.access(entry, os.X_OK):
                nums = tuple(
                    int(n) for n in re.findall(r"\d+", entry.parent.parent.name)
                )
                candidates.append((nums, entry))
        if candidates:
            candidates.sort(key=lambda pair: pair[0], reverse=True)
            return str(candidates[0][1])

    return shutil.which("ollama") or "ollama"


_DE_MARKERS = {
    "der",
    "die",
    "das",
    "und",
    "für",
    "mit",
    "von",
    "auf",
    "den",
    "des",
    "dem",
    "ein",
    "eine",
    "einer",
    "wird",
    "werden",
    "nicht",
    "auch",
    "aus",
    "bei",
    "über",
    "nach",
    "stadt",
    "hessen",
    "polizei",
    "uhr",
    "euro",
}
_EN_MARKERS = {
    "the",
    "and",
    "for",
    "with",
    "from",
    "that",
    "this",
    "will",
    "have",
    "has",
    "are",
    "was",
    "after",
    "into",
    "over",
    "market",
    "bitcoin",
    "crypto",
    "price",
    "trading",
    "exchange",
    "million",
    "billion",
    "new",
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

    ollama_bin = resolve_ollama_binary()
    proc = subprocess.Popen(
        [ollama_bin, "serve"],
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
    for candidate in [
        "gemma3:12b",
        "gemma3:4b",
        "qwen3:8b",
        "qwen2.5:7b",
        "llama3.1:8b",
    ]:
        for m in available:
            if m == candidate or m.startswith(candidate + ":"):
                return m
    return available[0]


def _strip_bureau_prefixes(text: str) -> str:
    return re.sub(
        r"^(?:POL|FW|BPOL)-[A-ZÄÖÜ]{1,4}\s*:\s*", "", (text or "").strip()
    ).strip()


_DE_PROMPT_STOPWORDS = {
    "keine",
    "kein",
    "einem",
    "einer",
    "eines",
    "eine",
    "einen",
    "oder",
    "und",
    "mit",
    "für",
    "von",
    "vom",
    "zum",
    "zur",
    "stadtteil",
    "parkanlage",
    "gebäude",
    "straße",
    "nahaufnahmen",
    "texte",
    "fachwerk",
    "steinfassade",
    "meldungen",
}


def _transliterate_umlauts(text: str) -> str:
    """Transliterate German proper-noun umlauts to ASCII for English CLIP encoders."""
    return (
        text.replace("Ä", "Ae")
        .replace("Ö", "Oe")
        .replace("Ü", "Ue")
        .replace("ä", "ae")
        .replace("ö", "oe")
        .replace("ü", "ue")
        .replace("ß", "ss")
    )


def _looks_german_prompt(text: str) -> bool:
    low = (text or "").lower()
    if any(ch in low for ch in "äöüß"):
        return True
    cleaned = re.sub(r"\b\w+(?:-\w+)+\b", " ", low)
    tokens = set(re.findall(r"[a-zäöüß]+", cleaned))
    return len(tokens & _DE_PROMPT_STOPWORDS) >= 2


def _extract_meaningful_numbers(text: str) -> set[str]:
    """Extract normalized numbers (ignoring trivial 1..9 counters unless decimal/percent/year)."""
    out: set[str] = set()
    for raw in re.findall(r"\b\d+(?:[.,]\d+)*%?", text or ""):
        clean = raw.rstrip("%")
        digits_only = re.sub(r"[.,]", "", clean)
        if not digits_only:
            continue
        # Ignore trivial single-digit story/list counters like "1", "2", "3" unless decimal or percent
        if (
            len(digits_only) == 1
            and "." not in clean
            and "," not in clean
            and not raw.endswith("%")
        ):
            continue
        out.add(digits_only)
    return out


def _find_ungrounded_numbers(
    source_item: dict[str, Any], story: dict[str, Any], date_spoken: str = ""
) -> set[str]:
    """Return numeric tokens invented by the LLM that do not appear in the source item."""
    source_blob = (
        " ".join(
            str(source_item.get(k) or "")
            for k in (
                "title",
                "summary",
                "employer",
                "department",
                "pay_grade",
                "deadline",
                "published_date",
                "date",
            )
        )
        + f" {date_spoken}"
    )
    src_nums = _extract_meaningful_numbers(source_blob)
    gen_blob = " ".join(
        str(story.get(k) or "") for k in ("headline", "card_summary", "voiceover")
    )
    gen_nums = _extract_meaningful_numbers(gen_blob)
    return gen_nums - src_nums


def _has_people_or_text_wall(prompt: str) -> bool:
    """Detect human figures, faces, crowds, security/military triggers, or text-heavy chart terms that degrade SD 1.5 realism."""
    return bool(
        re.search(
            r"\b(?:people|person|persons|humans?|men|women|man|woman|child|children|kids?|seniors?|"
            r"pedestrians?|commuters?|visitors?|crowds?|passengers?|workers?|employees?|staff|officers?|"
            r"policemen|policewomen|police\s+officer|paramedics?|doctors?|nurses?|students?|teachers?|"
            r"players?|athletes?|dancers?|politicians?|officials?|mayor|couple|family|portrait|faces?|hands?|"
            r"security|guards?|soldiers?|military|uniforms?|figures?|silhouettes?|dress|"
            r"charts?|graphs?|spreadsheets?|ledgers?|tickers?|data\s+sheets?|data\s+boards?|screens?\s+showing)\b",
            prompt,
            flags=re.IGNORECASE,
        )
    )


def _clean_visual_prompt_for_sd15(prompt: str, max_words: int = 40) -> str:
    """Strip abstract commentary clauses and keep prompt concrete and well under CLIP's 77-token limit."""
    p = re.sub(r"\s+", " ", str(prompt or "")).strip()
    p = re.sub(
        r",?\s*[^,]*(?:\blogos?\b|\btrademarks?\b|\bwatermark\b|\bwarning sticker\b|\bsignage\b)[^,]*",
        "",
        p,
        flags=re.IGNORECASE,
    )
    p = re.sub(
        r",?\s*\b(?:without|no)\s+(?:any\s+)?(?:people|humans?|persons?|crowds?|text|screens?)\b",
        "",
        p,
        flags=re.IGNORECASE,
    )
    # Remove abstract non-visual commentary clauses that waste CLIP tokens or trigger weird hallucinations
    p = re.sub(
        r",?\s*\b(?:emphasizing|conveying|showcasing|symbolizing|representing|highlighting|evoking|depicting\s+a\s+sense\s+of|reflecting\s+a\s+sense\s+of)\b[^,]*",
        "",
        p,
        flags=re.IGNORECASE,
    )
    # Remove redundant boilerplate already appended by image_gen._build_styled_prompt()
    p = re.sub(
        r",?\s*\b(?:35mm\s+lens|editorial\s+photo(?:graphy|journalism)?|editorial\s+financial\s+photography)\b",
        "",
        p,
        flags=re.IGNORECASE,
    )
    p = re.sub(r"\b\w*[*:]innen\b|\b\w*[*:]in\b", "", p, flags=re.IGNORECASE)
    p = _transliterate_umlauts(p)
    p = re.sub(r"\s*,\s*,+", ", ", p)
    p = re.sub(r"\s+", " ", p).strip(" ,.")
    words = p.split()
    if len(words) > max_words:
        p = " ".join(words[:max_words]).rstrip(" ,.;:")
    return p


def _direct_visual_scenes(
    compact_items: list[dict[str, Any]],
    domain_style: str,
    chosen_model: str,
    timeout: int = 180,
) -> dict[int, str]:
    """Dedicated English-only Visual Director that designs lively, varied editorial photo scenes."""
    if domain_style == "crypto":
        style_note = (
            "Lively, high-contrast editorial financial & tech photography strictly depicting each story's "
            "real subject with ZERO people: dark glowing server corridors with blue fiber-optic cables for "
            "network/hack stories, vibrant empty financial district streets at twilight with traffic light "
            "trails for exchanges/futures, grand neoclassical institutional buildings for regulation/lawmakers, "
            "heavy open steel bank vault doors with brass dial locks for flows/reserves, and gleaming physical "
            "golden Bitcoin coins on warm-lit hardware wallets ONLY for direct Bitcoin price/coin stories. "
            "Mix macro still-life, dramatic dusk skylines, and warm interior scenes — NEVER repeat golden coins on hack stories."
        )
    elif domain_style == "hessen_jobs":
        style_note = (
            "Warm, authentic German workplace & architectural photography matching each exact profession with "
            "ZERO people: sunlit empty municipal office desk with laptop and blueprints, modern hospital "
            "examination room or parked red German ambulance, lush sunlit city park with neatly trimmed paths, "
            "clean technical workshop with tools and hard hat, bright university library atrium, or museum gallery."
        )
    else:
        style_note = (
            "Lively German editorial photojournalism in Hesse matching each story's exact subject with ZERO "
            "people: empty historic cobblestone squares and glowing market stalls, red/yellow trams and S-Bahn "
            "trains at lit stations, modern vehicles on wet streets with subtle blue emergency light reflections "
            "(no logos or readable plates), sunlit parks, wildlife/birds/nature, empty sports halls with ball and "
            "goal net, modern university lecture halls, or municipal buildings — rich variety of framing and light."
        )
    example_visuals = ",\n".join(
        f'    {{"index": {i + 1}, "image_prompt": "Detailed 16-24 word ENGLISH editorial photo description for story {i + 1} (architecture/objects/vehicles/nature ONLY, zero people, no text, no German)"}}'
        for i in range(len(compact_items))
    )
    director_prompt = f"""You are a senior magazine Photo Editor designing vivid, varied ENGLISH photo prompts for Stable Diffusion (which ONLY understands English).

Read ALL {len(compact_items)} items below (which may be in German or English) and design ONE unique, vivid, realistic ENGLISH photograph prompt for EACH of the {len(compact_items)} items.

STRICT RULES:
1. EXACT COUNT: Return EXACTLY {len(compact_items)} items in "visuals" (index 1 through {len(compact_items)}).
2. ENGLISH ONLY: Translate EVERY German term into plain English. NEVER copy raw German words, gender asterisks (*in), or umlauts (ä/ö/ü/ß) into "image_prompt".
3. STRICT SUBJECT MATCH: Base every prompt strictly on THAT specific item's title, topic, and summary (concrete foreground subject, authentic setting, natural or golden-hour/evening lighting, 35mm lens — 16 to 24 English words).
4. STRICTLY ZERO PEOPLE / FACES / CROWDS: NEVER include people, pedestrians, commuters, crowds, police officers, players, dancers, students, politicians, couples, faces, or hands (SD 1.5 distorts faces and limbs). Instead depict the authentic EMPTY setting, architecture, vehicles, equipment, objects, interiors, parks, nature, or animals/birds! (e.g., for sports -> sunlit wooden gym with handball and goal net; for police/crime -> wet German city street at blue hour with subtle blue emergency light reflections; for university -> sunlit modern campus courtyard or lecture hall desk with books; for politics -> historic German town hall facade or oak council chamber).
5. NO TEXT WALLS OR CHARTS: NEVER describe spreadsheets, stock tickers, data tables, graphs, newspapers, documents, engraved text on coins/bars, readable license plates, uniform lettering, or screens displaying readable numbers/text.
6. HIGH VISUAL VARIETY & BALANCED LIGHTING (ANTI-MONOTONY): Every item MUST use a distinctly different subject, framing (macro close-up object, wide architectural vista, golden-hour dusk, bright interior, nature/transport), and color palette. Ensure rich, well-lit visibility — NEVER generate pitch-black minimal frames or two generic glass office buildings in the same batch.
7. PHOTOGRAPHY STYLE: {style_note}
8. LEGAL & BRAND SAFETY:
   - NEVER include corporate brand logos (VW, Mercedes, DB, Binance, Coinbase logos), readable signs, watermarks, or graphic violence. (Physical Bitcoin coin symbol is public domain and allowed.)
9. CONCRETE CAMERA-VISIBLE OBJECTS ONLY (STRICT CLIP LIMIT):
   - Describe ONLY physical objects, surfaces, architecture, and lighting that a camera lens can literally see — keep each prompt concise (16 to 28 words, NEVER over 35 words).
   - NEVER write abstract commentary phrases ("emphasizing security", "conveying movement", "showcasing development", "symbolizing", "sense of...") and NEVER use the word "security", "guard", "soldier", or "military".

Respond ONLY with valid JSON:
{{
  "visuals": [
{example_visuals}
  ]
}}

ITEMS:
{json.dumps(compact_items, ensure_ascii=False, indent=2)}
"""
    try:
        for attempt in range(1, 3):
            print(
                f"[art_director] Designing English visual scenes with {chosen_model} (attempt {attempt})...",
                flush=True,
            )
            resp = requests.post(
                OLLAMA_URL,
                json={
                    "model": chosen_model,
                    "prompt": director_prompt,
                    "format": "json",
                    "stream": False,
                    "keep_alive": "2m" if attempt == 1 else 0,
                    "options": {
                        "temperature": 0.35 if attempt == 1 else 0.5,
                        "num_ctx": 4096,
                    },
                },
                timeout=timeout,
            )
            resp.raise_for_status()
            raw_text = (resp.json().get("response") or "").strip()
            match = re.search(r"\{.*\}", raw_text, flags=re.DOTALL)
            if not match:
                continue
            parsed = json.loads(match.group(0))
            visuals = parsed.get("visuals") or parsed.get("prompts") or []
            if not isinstance(visuals, list) or len(visuals) < len(compact_items):
                continue
            out: dict[int, str] = {}
            for i, entry in enumerate(visuals[: len(compact_items)]):
                idx = int(entry.get("index", i + 1))
                p = _clean_visual_prompt_for_sd15(str(entry.get("image_prompt") or ""))
                if p:
                    out[idx] = p
            vals = list(out.values())
            has_german = any(_looks_german_prompt(v) for v in vals)
            has_dups = len({v.lower()[:55] for v in vals}) < len(vals)
            has_people = any(_has_people_or_text_wall(v) for v in vals)
            if (
                len(out) >= len(compact_items)
                and not has_german
                and not has_dups
                and not has_people
            ):
                for k in sorted(out):
                    print(f"[art_director] Scene {k}: {out[k]}", flush=True)
                return out
            print(
                f"[art_director] Retry check: count={len(out)}/{len(compact_items)} "
                f"has_german={has_german} has_dups={has_dups} has_people={has_people}",
                flush=True,
            )
            if attempt == 2 and out:
                for k in sorted(out):
                    if _has_people_or_text_wall(out[k]):
                        out[k] = (
                            "Quiet sunlit German architectural landmark and historic city street in Hesse, "
                            "empty stone plaza, natural editorial daylight, 35mm architectural photograph"
                        )
                    print(f"[art_director] Scene {k} (final): {out[k]}", flush=True)
                return out
        return {}
    finally:
        try:
            requests.post(
                OLLAMA_URL, json={"model": chosen_model, "keep_alive": 0}, timeout=5
            )
        except Exception:
            pass


def _story_count_phrase(count: int, lang: str) -> str:
    if lang == "en":
        words = {
            1: "one story",
            2: "two stories",
            3: "three stories",
            4: "four stories",
            5: "five stories",
        }
        return words.get(count, f"{count} stories")
    words_de = {
        1: "eine Meldung",
        2: "zwei Meldungen",
        3: "drei Meldungen",
        4: "vier Meldungen",
        5: "fünf Meldungen",
    }
    return words_de.get(count, f"{count} Meldungen")


def rewrite_news_to_script(
    items: list[dict[str, Any]],
    date_spoken: str,
    lang: str = "de",
    brand_name: str = "Hessen Aktuell",
    domain_style: str = "hessen",
    model: str | None = None,
    timeout: int = 240,
) -> dict[str, Any]:
    """Use local Ollama to turn raw news items into lively narration (DE or EN) + clean visual prompts."""
    compact_items = [
        {
            "index": i + 1,
            "badge_hint": it.get("city")
            or it.get("topic")
            or it.get("source")
            or it.get("source_name")
            or "",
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

        en_count_phrase = _story_count_phrase(len(compact_items), "en")
        en_intro_example = (
            f"Bitcoin Daily, {date_spoken}: {en_count_phrase} moving the market."
            if domain_style == "crypto"
            else f"{brand_name}, {date_spoken}: {en_count_phrase} today."
        )
        prompt = f"""You are a senior TV and social-media news editor for "{brand_name}".
Date: {date_spoken}.

Turn ALL {len(compact_items)} news items below into a punchy, authoritative 45-second English video script.

STRICT RULES:
1. LANGUAGE: Every single field MUST be natural, broadcast-quality ENGLISH.
2. COUNT: The JSON array "stories" MUST contain exactly {len(compact_items)} items (index 1 to {len(compact_items)}) — one for EACH story!
3. FACTS & ORIGINAL WORDING: Use ONLY facts, numbers, and dates explicitly present in the provided items — NEVER invent prices, predictions, or extra context. Paraphrase concisely in your own broadcast words instead of copying source sentences verbatim. Spell out abbreviations naturally for speech (e.g. "$500,000" -> "500 thousand dollars", "Nov. 30" -> "November 30th", "Dec. 1" -> "December 1st").
4. PACE: Each story voiceover must be 22 to 30 words (2 crisp sentences).
5. IMAGE PROMPTS ("image_prompt"): {visual_guidance}

Respond ONLY with valid JSON in this exact structure:
{{
  "intro_voiceover": "{en_intro_example}",
  "stories": [
{example_stories}
  ],
  "outro_voiceover": "Live signals and full news on {brand_name}. Follow for daily updates."
}}

NEWS ITEMS:
{json.dumps(compact_items, ensure_ascii=False, indent=2)}
"""
        fallback_outro = (
            f"Live signals and full news on {brand_name}. Follow for daily updates."
        )
    else:
        example_stories = ",\n".join(
            f"""    {{
      "index": {i + 1},
      "badge": "STADT · THEMA",
      "headline": "Präzise, korrekte deutsche Überschrift für Meldung {i + 1} (max 56 Zeichen)",
      "card_summary": "Ein kurzer, grammatikalisch vollständiger deutscher Satz zu Meldung {i + 1} (max 145 Zeichen)",
      "voiceover": "Natürlicher deutscher Sprechertext für Meldung {i + 1} (22-30 Wörter, 2 kurze vollständige Sätze)",
      "image_prompt": "Unique 14-22 word English editorial photo description depicting the EXACT concrete subject of story {i + 1}, no text, no close-up faces"
    }}"""
            for i in range(len(compact_items))
        )

        de_count_phrase = _story_count_phrase(len(compact_items), "de")
        prompt = f"""Du bist ein erfahrener deutscher TV-Nachrichtenredakteur für "{brand_name}".
Datum heute: {date_spoken}.

Erstelle aus ALLEN {len(compact_items)} Meldungen unten ein präzises, lebendiges deutsches Video-Skript.

WICHTIGE REGELN FÜR TEXT:
1. SPRACHE & GRAMMATIK: intro_voiceover, badge, headline, card_summary, voiceover und outro_voiceover MÜSSEN zu 100% auf korrektem, natürlichem DEUTSCH sein! Achte streng auf korrekte Artikel (der/die/das, z.B. "Die Denkmalausweisung", "Der Ausbau", "Das Projekt").
2. ANZAHL: "stories" MUSS genau {len(compact_items)} Einträge enthalten (index 1 bis {len(compact_items)}).
3. FAKTEN, BEDEUTUNG & KEINE ERFINDUNGEN: Nutze AUSSCHLIESSLICH Fakten, Zahlen und Daten aus den gegebenen Meldungen — erfinde NIEMALS Zahlen, Prognosen oder Zusatzinfos! Verfälsche keine zentralen Adjektive oder Warnungen (z.B. bleibe bei "unseriös" statt "unsicher", bei "Warnung" statt "Hinweis"). Formuliere knapp in eigenen Worten. Jeder Satz in card_summary (max 145 Zeichen!) und voiceover MUSS grammatikalisch vollständig mit Verb und Punkt enden!
4. SPRECHERFREUNDLICH: Keine Abkürzungen ("z.B." -> "zum Beispiel", "bzw." -> "beziehungsweise", "Pkw" -> "Auto"). 22 bis 30 Wörter pro Meldung.

SEHR WICHTIG — EINZIGARTIGE BILD-PROMPTS ("image_prompt", auf ENGLISCH):
5. Lies für JEDE Meldung einzeln den Titel und Text und beschreibe NUR das KONKRETE HAUPTMOTIV genau dieser Meldung auf Englisch (14-22 Wörter):
   - Geht es um Glasfaser/Internet/Baustelle? Beschreibe Glasfaserkabel, Baustelle oder ruhige Wohnstraße mit moderner Technik — KEIN Schloss und KEINE Straßenbahn!
   - Geht es um Stadtgrün/Park/Stadtentwicklung? Beschreibe grüne Parkanlage, Bäume, modernen Stadtplatz — KEINE Straßenbahn!
   - Geht es um Denkmal/Kultur/Historie? Beschreibe historische Fachwerk- oder Steinfassade — KEINE Straßenbahn!
   - Geht es um Verkehr/Bus/Bahn? Beschreibe genau das genannte Verkehrsmittel!
   - Geht es um Polizei/Unfall/Auto? Beschreibe die konkrete Straßensituation bei Dämmerung!
6. VERBOTEN: Kopiere niemals denselben image_prompt für zwei Meldungen! Jede der {len(compact_items)} Meldungen MUSS ein komplett anderes Hauptmotiv haben!
7. Keine Buchstaben, keine Schilder mit Text, keine Bildschirme, keine Nahaufnahmen von Gesichtern oder Händen.

Antworte AUSSCHLIESSLICH mit gültigem JSON exakt in dieser Struktur:
{{
  "intro_voiceover": "{brand_name} am {date_spoken}: {de_count_phrase} aus der Region.",
  "stories": [
{example_stories}
  ],
  "outro_voiceover": "Alle Quellen auf {brand_name}. Bis zum nächsten Update!"
}}

MELDUNGEN:
{json.dumps(compact_items, ensure_ascii=False, indent=2)}
"""
        fallback_outro = f"Alle Quellen auf {brand_name}. Bis zum nächsten Update!"

    with ensure_ollama_running() as available:
        chosen_model = pick_best_model(available, preferred=model)
        last_err: Exception | None = None
        for attempt in range(1, 3):
            print(
                f"[scriptwriter] Generating {lang.upper()} script with local Ollama ({chosen_model}, attempt {attempt})...",
                flush=True,
            )
            resp = requests.post(
                OLLAMA_URL,
                json={
                    "model": chosen_model,
                    "prompt": prompt,
                    "format": "json",
                    "stream": False,
                    "keep_alive": "2m",
                    "options": {
                        "temperature": 0.2 if attempt == 1 else 0.15,
                        "num_ctx": 4096,
                    },
                },
                timeout=timeout,
            )
            resp.raise_for_status()
            raw_text = (resp.json().get("response") or "").strip()
            match = re.search(r"\{.*\}", raw_text, flags=re.DOTALL)
            if not match:
                last_err = ValueError(
                    f"Ollama returned non-JSON response: {raw_text[:200]}"
                )
                continue
            parsed = json.loads(match.group(0))
            stories = parsed.get("stories")
            if not isinstance(stories, list) or len(stories) < len(compact_items):
                last_err = ValueError(
                    f"Expected {len(compact_items)} stories, got {len(stories) if isinstance(stories, list) else 0}"
                )
                continue
            # Deterministic fact check: reject invented numbers not present in source JSON
            hallucinated: list[str] = []
            for i, st in enumerate(stories[: len(compact_items)]):
                ungrounded = _find_ungrounded_numbers(
                    items[i], st, date_spoken=date_spoken
                )
                if ungrounded:
                    hallucinated.append(f"story {i + 1}: {sorted(ungrounded)}")
            if hallucinated and attempt == 1:
                print(
                    f"[scriptwriter] Ungrounded number(s) detected ({'; '.join(hallucinated)}); retrying strictly from facts...",
                    flush=True,
                )
                continue
            outro = (parsed.get("outro_voiceover") or "").strip()
            if not outro or (
                lang == "de"
                and any(
                    w in outro.lower() for w in ["stay tuned", "subscribe", "more news"]
                )
            ):
                parsed["outro_voiceover"] = fallback_outro

            # Dedicated English Art Director pass (also unloads Ollama via keep_alive=0)
            directed = _direct_visual_scenes(
                compact_items=compact_items,
                domain_style=domain_style,
                chosen_model=chosen_model,
                timeout=timeout,
            )
            for i, st in enumerate(stories):
                idx = int(st.get("index", i + 1))
                if idx in directed:
                    st["image_prompt"] = directed[idx]
                elif _looks_german_prompt(str(st.get("image_prompt") or "")):
                    # Never let German text reach Stable Diffusion CLIP encoder
                    st["image_prompt"] = ""
            return parsed

        raise last_err or RuntimeError("Ollama script generation failed")


def direct_job_visual_prompts(
    jobs: list[dict[str, Any]],
    model: str | None = None,
    timeout: int = 180,
) -> dict[int, str]:
    """Run the English Art Director for municipal job openings (workplace scenes, zero text)."""
    compact = [
        {
            "index": i + 1,
            "city": (j.get("location") or "Hessen").strip(),
            "title": (j.get("title") or "").strip(),
            "employer": (j.get("employer") or "").strip(),
            "department": (j.get("department") or "").strip(),
        }
        for i, j in enumerate(jobs)
    ]
    with ensure_ollama_running() as available:
        chosen_model = pick_best_model(available, preferred=model)
        return _direct_visual_scenes(
            compact_items=compact,
            domain_style="hessen_jobs",
            chosen_model=chosen_model,
            timeout=timeout,
        )
