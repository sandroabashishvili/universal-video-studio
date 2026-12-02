from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

STUDIO_ROOT = Path(__file__).resolve().parent.parent
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

from adapters.hessen_aktuell import _is_generic_stub, _is_police_item, _select_diverse_news, _truncate_sentences  # noqa: E402
from engine.history import item_dedup_keys, load_seen_keys, record_posted_items  # noqa: E402
from engine.remotion_pipeline import _build_word_karaoke_chunks, _is_promo_pr  # noqa: E402
from engine.schema import VideoProject, list_presets, load_preset  # noqa: E402
from engine.scriptwriter import _strip_bureau_prefixes, detect_language_from_items  # noqa: E402


class VideoStudioUnitTests(unittest.TestCase):
    def test_presets_load_cleanly(self) -> None:
        presets = list_presets()
        self.assertIn("hessen_aktuell", presets)
        self.assertIn("smartsignalhub", presets)
        for name in presets:
            data = load_preset(name)
            self.assertIn("theme", data)
            self.assertEqual(data.get("music_path", ""), "")

    def test_language_auto_detection(self) -> None:
        de_items = [{"title": "Stadt Kassel fördert Balkonkraftwerke", "summary": "Noch in diesem Jahr gibt es 150 Euro Zuschuss."}]
        en_items = [{"title": "Ripple 1 Billion XRP Unlock", "summary": "Four escrow contracts mature on December 1 impacting the market."}]
        self.assertEqual(detect_language_from_items(de_items), "de")
        self.assertEqual(detect_language_from_items(en_items), "en")

    def test_bureau_prefix_strip_and_sentence_truncation(self) -> None:
        self.assertEqual(_strip_bureau_prefixes("POL-F: Unfall im Ostend"), "Unfall im Ostend")
        self.assertEqual(_strip_bureau_prefixes("POL-WI: Warnung"), "Warnung")
        s = "Ab Sonntag, 13. Dezember fahren alle Busse wieder regulär. Weitere Infos folgen."
        out = _truncate_sentences(s, max_chars=70)
        self.assertNotIn("13.", out[-4:])

    def test_karaoke_does_not_split_german_ordinal_date(self) -> None:
        chunks = _build_word_karaoke_chunks("Willkommen bei Hessen Aktuell am 1. Dezember.", duration_sec=4.0)
        joined_chunks = [" ".join(w["word"] for w in c["words"]) for c in chunks]
        self.assertFalse(any(line.strip() == "1." for line in joined_chunks), f"Ordinal date split alone: {joined_chunks}")

    def test_promo_and_stub_filters(self) -> None:
        self.assertTrue(_is_promo_pr({"title": "Exchange Celebrates 7th Anniversary Lucky Draw", "summary": "Prize pool"}))
        self.assertFalse(_is_promo_pr({"title": "KuCoin delists Monero", "summary": "Spot trading ends Nov. 30"}))
        self.assertTrue(_is_generic_stub({"title": "Polizei Presse", "summary": "Details stehen auf der Originalseite."}))

    def test_police_cap_and_history_dedup(self) -> None:
        sample = [
            {"item_id": "p1", "city": "Frankfurt", "topic": "Police", "source_name": "Polizei Frankfurt", "title": "POL-F: Fall 1", "summary": "A" * 90, "published_date": "2026-12-01"},
            {"item_id": "p2", "city": "Darmstadt", "topic": "Police", "source_name": "Polizei Darmstadt", "title": "POL-DA: Fall 2", "summary": "B" * 90, "published_date": "2026-12-01"},
            {"item_id": "c1", "city": "Kassel", "topic": "Events", "source_name": "Stadt Kassel", "title": "Kultur in Kassel", "summary": "C" * 90, "published_date": "2026-12-01"},
            {"item_id": "c2", "city": "Wiesbaden", "topic": "Transport", "source_name": "Stadt Wiesbaden", "title": "Buslinie neu", "summary": "D" * 90, "published_date": "2026-12-01"},
            {"item_id": "c3", "city": "Marburg", "topic": "Politics", "source_name": "Stadt Marburg", "title": "Energie Projekt", "summary": "E" * 90, "published_date": "2026-12-01"},
            {"item_id": "c4", "city": "Fulda", "topic": "Economy", "source_name": "Stadt Fulda", "title": "Ausbildung in Fulda", "summary": "F" * 90, "published_date": "2026-12-01"},
            {"item_id": "c5", "city": "Gießen", "topic": "Education", "source_name": "Stadt Gießen", "title": "Campus Ausbau", "summary": "G" * 90, "published_date": "2026-12-01"},
        ]
        day1 = _select_diverse_news(sample, count=3, max_police=1)
        self.assertEqual(len(day1), 3)
        self.assertLessEqual(sum(1 for x in day1 if _is_police_item(x)), 1)

        with tempfile.TemporaryDirectory() as td:
            hp = Path(td) / "posted_history.json"
            record_posted_items("hessen_aktuell", day1, day_iso="2026-12-01", path=hp)
            seen = load_seen_keys("hessen_aktuell", path=hp)
            self.assertTrue(bool(item_dedup_keys(day1[0]) & seen))
            day2 = _select_diverse_news(sample, count=3, exclude_keys=seen, max_police=1)
            self.assertLessEqual(sum(1 for x in day2 if _is_police_item(x)), 1)
            new_ids = {x["item_id"] for x in day2} - {x["item_id"] for x in day1}
            self.assertEqual(len(new_ids), 3)

    def test_video_project_roundtrip(self) -> None:
        proj = VideoProject.from_dict({"preset": "hessen_aktuell", "scenes": [{"title": "Hallo", "voiceover": "Test"}]})
        raw = json.dumps(proj.to_dict(), ensure_ascii=False)
        self.assertIn("HESSEN AKTUELL", raw)


if __name__ == "__main__":
    unittest.main()
