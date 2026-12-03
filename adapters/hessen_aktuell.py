from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from engine.history import item_dedup_keys
from engine.schema import SceneSpec, VideoProject

HESSEN_ROOT = Path("/home/sandro/portfolio_projects/hessen_aktuell")
NEWS_DATA_DIR = HESSEN_ROOT / "shared/data/news"
JOBS_DATA_FILE = HESSEN_ROOT / "shared/data/jobs/jobs_latest.json"
TOPIC_ASSETS_DIR = HESSEN_ROOT / "shared/assets/news/topics"
JOB_ASSETS_DIR = HESSEN_ROOT / "shared/assets/jobs"

GERMAN_MONTHS = {
    1: "Januar",
    2: "Februar",
    3: "März",
    4: "April",
    5: "Mai",
    6: "Juni",
    7: "Juli",
    8: "August",
    9: "September",
    10: "Oktober",
    11: "November",
    12: "Dezember",
}

TOPIC_LABEL_DE = {
    "politics": "POLITIK & KOMMUNE",
    "economy": "WIRTSCHAFT",
    "events": "EVENTS & KULTUR",
    "police": "POLIZEI",
    "safety": "SICHERHEIT",
    "transport": "VERKEHR",
}

TOPIC_ASSET_PREFIX = {
    "politics": "politics",
    "economy": "economy",
    "events": "events",
    "police": "police",
    "safety": "safety",
    "transport": "transport",
}


def _find_latest_news_json(day_iso: str | None = None) -> Path:
    if day_iso:
        candidate = NEWS_DATA_DIR / f"news_items_{day_iso}.json"
        if candidate.exists():
            return candidate
        raise FileNotFoundError(f"News JSON not found for {day_iso}: {candidate}")
    files = sorted(NEWS_DATA_DIR.glob("news_items_*.json"))
    if not files:
        raise FileNotFoundError(f"No news_items_*.json found in {NEWS_DATA_DIR}")
    return files[-1]


def _pick_topic_image(topic: str, variant_idx: int) -> str:
    key = (topic or "politics").strip().lower()
    prefix = TOPIC_ASSET_PREFIX.get(key, "politics")
    num = (variant_idx % 4) + 1
    png = TOPIC_ASSETS_DIR / f"{prefix}-0{num}.png"
    if png.exists():
        return str(png)
    fallback = sorted(TOPIC_ASSETS_DIR.glob("*.png"))
    return str(fallback[variant_idx % len(fallback)]) if fallback else ""


_DANGLING_END_WORDS = {
    "der", "die", "das", "des", "dem", "den", "ein", "eine", "einer", "eines",
    "für", "mit", "von", "vom", "zum", "zur", "zu", "im", "in", "am", "an",
    "auf", "bei", "nach", "über", "unter", "vor", "und", "oder", "sowie", "als",
    "the", "of", "for", "with", "from", "to", "in", "on", "at", "and", "or",
}


def _truncate_sentences(text: str, max_chars: int = 195) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    if len(cleaned) <= max_chars:
        return cleaned
    # Avoid splitting on German ordinal dates like "13. Dezember" or abbreviations like "bzw."
    sentences = re.split(r"(?<!\b\d\.)(?<!\b\d\d\.)(?<!\bNr\.)(?<!\bSt\.)(?<!\bDr\.)(?<!\bbzw\.)(?<=[.!?])\s+", cleaned)
    picked = ""
    for s in sentences:
        cand = f"{picked} {s}".strip()
        if len(cand) <= max_chars:
            picked = cand
        elif not picked:
            cut = s[: max_chars - 1].rsplit(" ", 1)[0].rstrip(",;:-")
            words = cut.split()
            while len(words) > 4 and words[-1].lower().rstrip(",;:") in _DANGLING_END_WORDS:
                words.pop()
            picked = " ".join(words).rstrip(",;:-") + "…"
            break
        else:
            break
    return picked


def _is_generic_stub(item: dict) -> bool:
    summary = (item.get("summary") or "").lower()
    title = (item.get("title") or "").lower()
    status = (item.get("summary_status") or "").lower()
    if "details stehen auf der originalseite" in summary:
        return True
    if summary.startswith("aktuelle meldungen zu "):
        return True
    if "fallback" in status or "stub" in status:
        return True
    if title.endswith(" presse") and len(summary) < 100:
        return True
    return False


def _is_police_item(item: dict) -> bool:
    topic = (item.get("topic") or "").strip().lower()
    src = (item.get("source_name") or "").strip().lower()
    family = (item.get("source_family") or "").strip().lower()
    title = (item.get("title") or "").strip().upper()
    if topic == "police" or "polizei" in src or "police" in family:
        return True
    if title.startswith(("POL-", "BPOL-")):
        return True
    return False


def _select_diverse_news(
    items: list[dict],
    count: int = 3,
    exclude_keys: set[str] | None = None,
    max_police: int = 1,
) -> list[dict]:
    from engine.history import item_dedup_keys

    real_items = [it for it in items if not _is_generic_stub(it)]
    pool = real_items if len(real_items) >= count else items

    if exclude_keys:
        unseen = [it for it in pool if not (item_dedup_keys(it) & exclude_keys)]
        if len(unseen) >= count:
            pool = unseen
        elif unseen:
            # Put unseen items first, keep seen ones only as last-resort backfill
            seen_fallback = [it for it in pool if it not in unseen]
            pool = unseen + seen_fallback

    # Prefer rich summaries, practical citizen news, recent published_date, non-police first
    def score(it: dict) -> tuple[int, int, int, int, str]:
        is_unseen = 1 if (not exclude_keys or not (item_dedup_keys(it) & exclude_keys)) else 0
        summary = (it.get("summary") or "").strip()
        title = (it.get("title") or "").strip()
        good_summary = 1 if len(summary) >= 75 else 0
        non_police = 0 if _is_police_item(it) else 1
        practical = 1 if any(
            k in (title + " " + summary).lower()
            for k in ["euro", "zuschuss", "förder", "verkehr", "bahn", "schule", "stadt", "angebot", "warn", "wetter", "kultur", "denkmal", "energie"]
        ) else 0
        return (is_unseen, good_summary, non_police, practical, it.get("published_date") or "")

    ranked = sorted(pool, key=score, reverse=True)
    chosen: list[dict] = []
    used_cities: set[str] = set()
    used_topics: set[str] = set()
    used_ids: set[str] = set()
    police_count = 0

    def can_take(it: dict, require_new_city: bool, require_new_topic: bool, enforce_police_cap: bool) -> bool:
        iid = it.get("item_id") or it.get("title")
        if iid in used_ids:
            return False
        if enforce_police_cap and _is_police_item(it) and police_count >= max_police:
            return False
        city = (it.get("city") or "").strip().lower()
        topic = (it.get("topic") or "").strip().lower()
        if require_new_city and city in used_cities:
            return False
        if require_new_topic and topic in used_topics:
            return False
        return True

    def take(it: dict) -> None:
        nonlocal police_count
        chosen.append(it)
        used_cities.add((it.get("city") or "").strip().lower())
        used_topics.add((it.get("topic") or "").strip().lower())
        used_ids.add(it.get("item_id") or it.get("title"))
        if _is_police_item(it):
            police_count += 1

    passes = [
        (True, True, True),
        (True, False, True),
        (False, False, True),
        (False, False, False),  # Last resort only if fewer than `count` non-police items exist
    ]
    for req_city, req_topic, cap_police in passes:
        for it in ranked:
            if len(chosen) >= count:
                break
            if can_take(it, req_city, req_topic, cap_police):
                take(it)

    return chosen


def build_news_project(
    day_iso: str | None = None,
    count: int = 3,
    fmt: str = "9:16",
    voice: str | None = None,
) -> VideoProject:
    src_path = _find_latest_news_json(day_iso)
    data = json.loads(src_path.read_text(encoding="utf-8"))
    actual_day = data.get("day_iso") or datetime.now().strftime("%Y-%m-%d")
    dt = datetime.strptime(actual_day, "%Y-%m-%d")
    date_badge = dt.strftime("%d.%m.%Y")
    date_spoken = f"{dt.day}. {GERMAN_MONTHS[dt.month]}"

    selected = _select_diverse_news(data.get("items", []), count=count)
    if not selected:
        raise ValueError(f"No news items found in {src_path}")

    scenes: list[SceneSpec] = [
        SceneSpec(
            kind="intro",
            badge=f"TAGESÜBERBLICK · {date_badge}",
            title="Hessen Aktuell",
            body=f"{len(selected)} wichtige Meldungen aus der Region",
            voiceover=f"Hessen Aktuell am {date_spoken}. Hier sind {len(selected)} wichtige Meldungen aus der Region.",
            media_path=_pick_topic_image("events", 0),
            min_duration=3.2,
            pause_after=0.4,
            zoom_direction="in",
        )
    ]

    for idx, item in enumerate(selected):
        city = (item.get("city") or "Hessen").strip()
        topic_raw = (item.get("topic") or "Politics").strip()
        topic_de = TOPIC_LABEL_DE.get(topic_raw.lower(), topic_raw.upper())
        title = (item.get("title") or "").strip()
        summary_short = _truncate_sentences(item.get("summary") or "", max_chars=180)
        source_name = (item.get("source_name") or "Offizielle Mitteilung").strip()

        spoken_parts = [f"Meldung {idx + 1} aus {city}: {title}."]
        if summary_short and summary_short.lower() != title.lower():
            spoken_parts.append(summary_short)

        scenes.append(
            SceneSpec(
                kind="card",
                badge=f"{city.upper()} · {topic_de}",
                title=title,
                body=summary_short,
                source=f"Quelle: {source_name}",
                voiceover=" ".join(spoken_parts),
                media_path=_pick_topic_image(topic_raw, idx + 1),
                min_duration=4.5,
                pause_after=0.5,
                zoom_direction="out" if idx % 2 else "in",
            )
        )

    scenes.append(
        SceneSpec(
            kind="outro",
            badge="MEHR AUS HESSEN",
            title="Alle Details & Quellen",
            body="Täglich aktualisierte Regionalmeldungen und öffentliche Stellenangebote aus Hessen.",
            source="sandro-abashishvili.de/hessen-aktuell",
            voiceover="Alle Details und Originalquellen findest du auf Hessen Aktuell. Folge für das tägliche Update!",
            media_path=_pick_topic_image("economy", 2),
            min_duration=3.8,
            pause_after=0.7,
            zoom_direction="in",
        )
    )

    payload: dict = {
        "preset": "hessen_aktuell",
        "project_id": "hessen_aktuell_news",
        "date_label": date_badge,
        "format": fmt,
        "output_filename": f"hessen_news_{actual_day}_{fmt.replace(':', 'x')}.mp4",
        "scenes": [s.__dict__ for s in scenes],
    }
    if voice:
        payload["voice"] = voice
    return VideoProject.from_dict(payload)


def _parse_deadline_date(raw: str) -> datetime | None:
    text = (raw or "").strip()
    if not text:
        return None
    for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text[:10], fmt)
        except ValueError:
            continue
    return None


def _clean_job_title_for_speech(title: str) -> str:
    """Turn German job ad gender notation and abbreviations into natural spoken German."""
    t = re.sub(r"\(\s*[mwdfx]\s*/\s*[mwdfx](?:\s*/\s*[mwdfx])?\s*\)", "", title or "", flags=re.I)
    t = re.sub(r"\bDipl\.\s*-?\s*", "Diplom-", t)
    t = re.sub(r"\s*[:*/_]\s*innen\b", "innen", t)
    t = re.sub(r"\s*[:*/_]\s*in\b", "in", t)
    t = re.sub(r"\s*/\s*", " oder ", t)
    t = re.sub(r"\s*\(\s*\)", "", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" ,;:-")
    return t or "eine neue Position"


def _select_diverse_jobs(
    items: list[dict],
    count: int = 3,
    exclude_keys: set[str] | None = None,
    today_dt: datetime | None = None,
    min_days_left: int = 3,
) -> list[dict]:
    """Select active jobs across distinct Hessian cities with >= min_days_left before deadline."""
    ref_day = (today_dt or datetime.now()).replace(hour=0, minute=0, second=0, microsecond=0)

    def days_left(it: dict) -> int | None:
        dl = _parse_deadline_date(it.get("deadline") or "")
        return (dl - ref_day).days if dl is not None else None

    active = [it for it in items if (days_left(it) is None or (days_left(it) or 0) >= min_days_left)]
    pool = active if len(active) >= count else [it for it in items if (days_left(it) is None or (days_left(it) or 0) >= 1)]
    if len(pool) < count:
        pool = list(items)

    def score(it: dict) -> tuple[int, int, int, int, int]:
        unseen = 1 if (not exclude_keys or not (item_dedup_keys(it) & exclude_keys)) else 0
        has_dept = 1 if (it.get("department") or "").strip() else 0
        has_pay = 1 if (it.get("pay_grade") or "").strip() else 0
        has_emp = 1 if (it.get("employment_type") or "").strip() else 0
        dl = days_left(it)
        good_window = 1 if (dl is not None and min_days_left <= dl <= 45) else 0
        return (unseen, has_pay, has_dept, has_emp, good_window)

    ranked = sorted(pool, key=score, reverse=True)
    chosen: list[dict] = []
    used_cities: set[str] = set()
    used_ids: set[str] = set()

    for it in ranked:
        if len(chosen) >= count:
            break
        city = (it.get("location") or "Hessen").strip().lower()
        jid = (it.get("item_id") or it.get("title") or "").strip().lower()
        if city not in used_cities and jid not in used_ids:
            chosen.append(it)
            used_cities.add(city)
            used_ids.add(jid)

    if len(chosen) < count:
        for it in ranked:
            if len(chosen) >= count:
                break
            jid = (it.get("item_id") or it.get("title") or "").strip().lower()
            if jid not in used_ids:
                chosen.append(it)
                used_ids.add(jid)

    return chosen


def _pick_job_image(title: str, department: str, idx: int) -> str:
    text = f"{title} {department}".lower()
    mapping = [
        (["it", "digital", "software", "informatik", "system"], "jobs-it-digital.webp"),
        (["ingenieur", "bau", "architekt", "planung"], "jobs-bau-ingenieurwesen.webp"),
        (["technik", "handwerk", "meister", "elektro", "kfz", "betrieb"], "jobs-technik-betrieb.webp"),
        (["pflege", "gesund", "sozial", "kita", "erzieher", "arzt"], "jobs-gesundheit-soziales.webp"),
        (["ausbildung", "studium", "praktik", "trainee"], "jobs-studium-einstieg.webp"),
        (["kultur", "bibliothek", "kommunikation", "presse"], "jobs-kultur-kommunikation.webp"),
        (["garten", "natur", "forst", "umwelt"], "jobs-natur-handwerk.webp"),
    ]
    for keywords, fname in mapping:
        if any(k in text for k in keywords):
            p = JOB_ASSETS_DIR / fname
            if p.exists():
                return str(p)
    default_p = JOB_ASSETS_DIR / "jobs-verwaltung.webp"
    if default_p.exists():
        return str(default_p)
    files = sorted(JOB_ASSETS_DIR.glob("*.webp"))
    return str(files[idx % len(files)]) if files else ""


def build_jobs_project(count: int = 3, fmt: str = "9:16", voice: str | None = None) -> VideoProject:
    if not JOBS_DATA_FILE.exists():
        raise FileNotFoundError(f"Jobs JSON not found: {JOBS_DATA_FILE}")
    data = json.loads(JOBS_DATA_FILE.read_text(encoding="utf-8"))
    today_iso = datetime.now().strftime("%Y-%m-%d")
    dt = datetime.now()
    date_badge = dt.strftime("%d.%m.%Y")
    date_spoken = f"{dt.day}. {GERMAN_MONTHS[dt.month]}"

    items = data.get("items", [])
    chosen: list[dict] = []
    used_employers: set[str] = set()
    for it in items:
        if len(chosen) >= count:
            break
        emp = (it.get("employer") or "").strip().lower()
        if emp not in used_employers:
            chosen.append(it)
            used_employers.add(emp)
    if len(chosen) < count:
        for it in items:
            if len(chosen) >= count:
                break
            if it not in chosen:
                chosen.append(it)

    scenes: list[SceneSpec] = [
        SceneSpec(
            kind="intro",
            badge=f"JOBS IN HESSEN · {date_badge}",
            title="Aktuelle Stellen",
            body=f"{len(chosen)} offizielle Stellenangebote im öffentlichen Dienst",
            voiceover=f"Aktuelle Jobs in Hessen am {date_spoken}. Hier sind {len(chosen)} offizielle Stellenangebote.",
            media_path=_pick_job_image("verwaltung", "", 0),
            min_duration=3.2,
            pause_after=0.4,
            zoom_direction="in",
        )
    ]

    for idx, job in enumerate(chosen):
        title = (job.get("title") or "Stellenangebot").strip()
        employer = (job.get("employer") or "Öffentlicher Dienst").strip()
        location = (job.get("location") or "Hessen").strip()
        pay = (job.get("pay_grade") or "").strip()
        deadline = (job.get("deadline") or "").strip()
        dept = (job.get("department") or "").strip()

        details = [employer]
        if pay:
            details.append(f"Vergütung: {pay}")
        if deadline:
            details.append(f"Frist: {deadline}")
        body = " · ".join(details)

        spoken = f"Stelle {idx + 1} in {location}: {title} bei {employer}."
        if pay:
            spoken += f" Vergütung nach {pay}."

        scenes.append(
            SceneSpec(
                kind="card",
                badge=f"{location.upper()} · JOB",
                title=title,
                body=body,
                source=f"Quelle: {job.get('source_name') or employer}",
                voiceover=spoken,
                media_path=_pick_job_image(title, dept, idx + 1),
                min_duration=4.2,
                pause_after=0.45,
                zoom_direction="out" if idx % 2 else "in",
            )
        )

    scenes.append(
        SceneSpec(
            kind="outro",
            badge="JETZT BEWERBEN",
            title="Alle Jobs & Links",
            body="Über 100 geprüfte offizielle Stellenangebote aus ganz Hessen.",
            source="sandro-abashishvili.de/hessen-aktuell/jobs",
            voiceover="Alle Bewerbungslinks und weitere Stellen findest du auf Hessen Aktuell im Bereich Jobs.",
            media_path=_pick_job_image("it", "", 2),
            min_duration=3.8,
            pause_after=0.7,
            zoom_direction="in",
        )
    )

    payload: dict = {
        "preset": "hessen_aktuell",
        "project_id": "hessen_aktuell_jobs",
        "date_label": date_badge,
        "format": fmt,
        "output_filename": f"hessen_jobs_{today_iso}_{fmt.replace(':', 'x')}.mp4",
        "scenes": [s.__dict__ for s in scenes],
    }
    if voice:
        payload["voice"] = voice
    return VideoProject.from_dict(payload)
