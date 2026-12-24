from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

STUDIO_ROOT = Path(__file__).resolve().parent.parent
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

from adapters.hessen_aktuell import (  # noqa: E402
    _clean_job_title_for_speech,
    _is_generic_stub,
    _is_police_item,
    _select_diverse_jobs,
    _select_diverse_news,
    _truncate_sentences,
)
from engine.audio_bed import DEFAULT_MUSIC_VOLUME, resolve_music_track  # noqa: E402
from engine.history import item_dedup_keys, load_seen_keys, record_posted_items  # noqa: E402
from engine.image_gen import DEFAULT_MODEL_ID  # noqa: E402
from engine.remotion_pipeline import _build_word_karaoke_chunks, _is_promo_pr  # noqa: E402
from engine.schema import VideoProject, list_presets, load_preset  # noqa: E402
from engine.scriptwriter import (  # noqa: E402
    _find_ungrounded_numbers,
    _looks_german_prompt,
    _strip_bureau_prefixes,
    detect_language_from_items,
)
from publisher.youtube_uploader import (  # noqa: E402
    CHANNEL_PROFILES,
    load_upload_history,
    parse_caption_file,
    save_upload_record,
)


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
        de_items = [
            {
                "title": "Stadt Kassel fördert Balkonkraftwerke",
                "summary": "Noch in diesem Jahr gibt es 150 Euro Zuschuss.",
            }
        ]
        en_items = [
            {
                "title": "Ripple 1 Billion XRP Unlock",
                "summary": "Four escrow contracts mature on December 1 impacting the market.",
            }
        ]
        self.assertEqual(detect_language_from_items(de_items), "de")
        self.assertEqual(detect_language_from_items(en_items), "en")

    def test_bureau_prefix_strip_and_sentence_truncation(self) -> None:
        self.assertEqual(
            _strip_bureau_prefixes("POL-F: Unfall im Ostend"), "Unfall im Ostend"
        )
        self.assertEqual(_strip_bureau_prefixes("POL-WI: Warnung"), "Warnung")
        s = "Ab Sonntag, 13. Dezember fahren alle Busse wieder regulär. Weitere Infos folgen."
        out = _truncate_sentences(s, max_chars=70)
        self.assertNotIn("13.", out[-4:])
        long_de = "Der gesamte Denkmalbestand der Stadt Kassel mit allen Stadtteilen ist ab sofort in der digitalen Denkmaldatenbank DenkXweb des Landesamtes für Denkmalpflege Hessen abrufbar."
        out2 = _truncate_sentences(long_de, max_chars=145)
        self.assertTrue(out2.endswith("…"))
        self.assertFalse(out2.endswith("für…"))

    def test_karaoke_does_not_split_german_ordinal_date(self) -> None:
        chunks = _build_word_karaoke_chunks(
            "Willkommen bei Hessen Aktuell am 1. Dezember.", duration_sec=4.0
        )
        joined_chunks = [" ".join(w["word"] for w in c["words"]) for c in chunks]
        self.assertFalse(
            any(line.strip() == "1." for line in joined_chunks),
            f"Ordinal date split alone: {joined_chunks}",
        )
        en_chunks = _build_word_karaoke_chunks(
            "SmartSignalHub for December 9 — three stories today.", duration_sec=3.5
        )
        all_words = [w["word"] for c in en_chunks for w in c["words"]]
        self.assertNotIn("—", all_words)

    def test_promo_and_stub_filters(self) -> None:
        self.assertTrue(
            _is_promo_pr(
                {
                    "title": "Exchange Celebrates 7th Anniversary Lucky Draw",
                    "summary": "Prize pool",
                }
            )
        )
        self.assertFalse(
            _is_promo_pr(
                {
                    "title": "KuCoin delists Monero",
                    "summary": "Spot trading ends Nov. 30",
                }
            )
        )
        self.assertTrue(
            _is_generic_stub(
                {
                    "title": "Polizei Presse",
                    "summary": "Details stehen auf der Originalseite.",
                }
            )
        )

    def test_police_cap_and_history_dedup(self) -> None:
        sample = [
            {
                "item_id": "p1",
                "city": "Frankfurt",
                "topic": "Police",
                "source_name": "Polizei Frankfurt",
                "title": "POL-F: Fall 1",
                "summary": "A" * 90,
                "published_date": "2026-12-01",
            },
            {
                "item_id": "p2",
                "city": "Darmstadt",
                "topic": "Police",
                "source_name": "Polizei Darmstadt",
                "title": "POL-DA: Fall 2",
                "summary": "B" * 90,
                "published_date": "2026-12-01",
            },
            {
                "item_id": "c1",
                "city": "Kassel",
                "topic": "Events",
                "source_name": "Stadt Kassel",
                "title": "Kultur in Kassel",
                "summary": "C" * 90,
                "published_date": "2026-12-01",
            },
            {
                "item_id": "c2",
                "city": "Wiesbaden",
                "topic": "Transport",
                "source_name": "Stadt Wiesbaden",
                "title": "Buslinie neu",
                "summary": "D" * 90,
                "published_date": "2026-12-01",
            },
            {
                "item_id": "c3",
                "city": "Marburg",
                "topic": "Politics",
                "source_name": "Stadt Marburg",
                "title": "Energie Projekt",
                "summary": "E" * 90,
                "published_date": "2026-12-01",
            },
            {
                "item_id": "c4",
                "city": "Fulda",
                "topic": "Economy",
                "source_name": "Stadt Fulda",
                "title": "Ausbildung in Fulda",
                "summary": "F" * 90,
                "published_date": "2026-12-01",
            },
            {
                "item_id": "c5",
                "city": "Gießen",
                "topic": "Education",
                "source_name": "Stadt Gießen",
                "title": "Campus Ausbau",
                "summary": "G" * 90,
                "published_date": "2026-12-01",
            },
        ]
        day1 = _select_diverse_news(sample, count=3, max_police=1)
        self.assertEqual(len(day1), 3)
        self.assertLessEqual(sum(1 for x in day1 if _is_police_item(x)), 1)

        with tempfile.TemporaryDirectory() as td:
            hp = Path(td) / "posted_history.json"
            record_posted_items("hessen_aktuell", day1, day_iso="2026-12-01", path=hp)
            seen = load_seen_keys("hessen_aktuell", path=hp)
            self.assertTrue(bool(item_dedup_keys(day1[0]) & seen))
            day2 = _select_diverse_news(
                sample, count=3, exclude_keys=seen, max_police=1
            )
            self.assertLessEqual(sum(1 for x in day2 if _is_police_item(x)), 1)
            new_ids = {x["item_id"] for x in day2} - {x["item_id"] for x in day1}
            self.assertEqual(len(new_ids), 3)

    def test_video_project_roundtrip(self) -> None:
        proj = VideoProject.from_dict(
            {
                "preset": "hessen_aktuell",
                "scenes": [{"title": "Hallo", "voiceover": "Test"}],
            }
        )
        raw = json.dumps(proj.to_dict(), ensure_ascii=False)
        self.assertIn("HESSEN AKTUELL", raw)

    def test_german_image_prompt_detector(self) -> None:
        self.assertTrue(
            _looks_german_prompt("Grüne Parkanlage in Kelsterbach, keine Texte")
        )
        self.assertTrue(
            _looks_german_prompt("Glasfaserkabel in einem Stadtteil von Wiesbaden")
        )
        self.assertFalse(
            _looks_german_prompt(
                "Construction crew laying orange fiber optic cables along a quiet residential street in Wiesbaden, daylight"
            )
        )
        self.assertFalse(
            _looks_german_prompt(
                "The extension to the Bertha-von-Suttner-School in Wiesbaden, Hesse, Germany, modern brick facade"
            )
        )
        ssh_preset = load_preset("smartsignalhub")
        self.assertTrue(bool(ssh_preset.get("logo_path")))
        if Path("/mnt/s/Video_Studio").is_dir():
            self.assertTrue(Path(ssh_preset["logo_path"]).is_file())

    def test_ungrounded_number_fact_guard(self) -> None:
        src = {
            "title": "OCC cuts bank fees 25% for 2027",
            "summary": "35% discount on stablecoin reserve assets.",
        }
        good = {
            "headline": "OCC cuts fees 25%",
            "card_summary": "35% discount starts in 2027.",
            "voiceover": "The OCC cut 2027 fees by 25 percent.",
        }
        bad = {
            "headline": "OCC cuts fees 50%",
            "card_summary": "Starts in 2029.",
            "voiceover": "Bitcoin jumped 99 percent.",
        }
        self.assertEqual(_find_ungrounded_numbers(src, good), set())
        self.assertIn("50", _find_ungrounded_numbers(src, bad))
        self.assertIn("2029", _find_ungrounded_numbers(src, bad))

    def test_job_speech_cleanup_and_diverse_selection(self) -> None:
        self.assertEqual(
            _clean_job_title_for_speech("Sachbearbeiter:in Vergabe (w/m/d)"),
            "Sachbearbeiterin Vergabe",
        )
        self.assertEqual(
            _clean_job_title_for_speech("Dipl.-Ingenieur*in / Bachelor (m/w/d)"),
            "Diplom-Ingenieurin oder Bachelor",
        )
        today = datetime(2026, 12, 2)
        jobs = [
            {
                "item_id": "j_exp",
                "location": "Darmstadt",
                "title": "Expired Today",
                "employer": "Stadt Darmstadt",
                "deadline": "02.12.2026",
            },
            {
                "item_id": "j1",
                "location": "Frankfurt",
                "title": "IT Admin (w/m/d)",
                "employer": "Stadt Frankfurt",
                "department": "IT",
                "deadline": "20.12.2026",
            },
            {
                "item_id": "j2",
                "location": "Frankfurt",
                "title": "Bauingenieur (w/m/d)",
                "employer": "Stadt Frankfurt",
                "department": "Bauamt",
                "deadline": "22.12.2026",
            },
            {
                "item_id": "j3",
                "location": "Kassel",
                "title": "Kulturreferent (w/m/d)",
                "employer": "Stadt Kassel",
                "department": "Kulturamt",
                "deadline": "18.12.2026",
            },
            {
                "item_id": "j4",
                "location": "Wiesbaden",
                "title": "Verwaltung (w/m/d)",
                "employer": "Stadt Wiesbaden",
                "department": "Hauptamt",
                "deadline": "15.12.2026",
            },
        ]
        picked = _select_diverse_jobs(jobs, count=3, today_dt=today, min_days_left=3)
        self.assertEqual(len(picked), 3)
        self.assertNotIn("j_exp", {x["item_id"] for x in picked})
        self.assertEqual(len({x["location"] for x in picked}), 3)
        seen = item_dedup_keys(picked[0])
        picked2 = _select_diverse_jobs(
            jobs, count=3, exclude_keys=seen, today_dt=today, min_days_left=3
        )
        self.assertNotIn(picked[0]["item_id"], {x["item_id"] for x in picked2})

    def test_music_bed_resolution_and_illustrator_default(self) -> None:
        self.assertEqual(DEFAULT_MODEL_ID, "SG161222/Realistic_Vision_V5.1_noVAE")
        self.assertLessEqual(DEFAULT_MUSIC_VOLUME, 0.08)
        with tempfile.TemporaryDirectory() as td:
            mdir = Path(td)
            only_track = mdir / "hessen_01_from_here_on_in.mp3"
            only_track.write_bytes(b"0" * 8192)
            dt = datetime(2026, 12, 4)
            # Even smartsignalhub falls back cleanly when only one favorite track remains
            self.assertEqual(
                resolve_music_track({}, "smartsignalhub", "auto", dt, music_dir=mdir),
                only_track,
            )
            self.assertIsNone(
                resolve_music_track({}, "hessen_aktuell", "none", dt, music_dir=mdir)
            )

    def test_youtube_caption_parser_and_upload_history(self) -> None:
        self.assertEqual(
            CHANNEL_PROFILES["hessen"]["expected_channel_id"],
            "UCcJoANobqS4iNJYIMPjkudQ",
        )
        self.assertEqual(
            CHANNEL_PROFILES["smartsignalhub"]["expected_channel_id"],
            "UCJwaOJjOB8deVttOv1zsgIw",
        )
        with tempfile.TemporaryDirectory() as td:
            cap = Path(td) / "sample_caption.txt"
            cap.write_text(
                "TITEL:\nPalais Bellevue Kultur | Hessen Aktuell (05.12.2026)\n\n"
                "BESCHREIBUNG:\nDie wichtigsten Meldungen.\n"
                "Alle Details & Originalquellen: https://sandro-abashishvili.de/hessen-aktuell\n\n"
                "#HessenAktuell #Kassel #Shorts\n",
                encoding="utf-8",
            )
            meta = parse_caption_file(cap)
            self.assertLessEqual(len(meta["title"]), 100)
            self.assertIn("#Shorts", meta["title"])
            self.assertIn("HessenAktuell", meta["tags"])
            self.assertNotIn("https://", meta["description"])
            self.assertIn("Link im Kanalprofil", meta["description"])

            hist_path = Path(td) / "yt_history.json"
            fake_vid = Path(td) / "demo.mp4"
            fake_vid.write_bytes(b"mp4")
            save_upload_record(
                fake_vid, "hessen", "abc123XYZ", "private", path=hist_path
            )
            loaded = load_upload_history(hist_path)
            self.assertEqual(loaded[str(fake_vid.resolve())]["video_id"], "abc123XYZ")

    def test_fuzzy_duplicate_story_and_people_prompt_guard(self) -> None:
        from engine.history import is_item_seen
        from engine.scriptwriter import (
            DEFAULT_OLLAMA_MODEL,
            _has_people_or_text_wall,
            _transliterate_umlauts,
            pick_best_model,
            resolve_ollama_binary,
        )

        yesterday = {
            "item_id": "old-1",
            "title": "Bitcoin Developers Push Post-Quantum Security",
        }
        seen = item_dedup_keys(yesterday)
        reworded_today = {
            "item_id": "new-99",
            "title": "Bitcoin developers commit to post-quantum security",
        }
        unrelated = {
            "item_id": "new-100",
            "title": "European Central Bank holds rates steady",
        }

        self.assertTrue(is_item_seen(reworded_today, seen))
        self.assertFalse(is_item_seen(unrelated, seen))
        self.assertTrue(
            _has_people_or_text_wall("Office employees reviewing charts at desks")
        )
        self.assertTrue(
            _has_people_or_text_wall("Close-up portrait of a mayor smiling at camera")
        )
        self.assertTrue(
            _has_people_or_text_wall(
                "Pedestrians walking across a festive German square at dusk"
            )
        )
        self.assertFalse(
            _has_people_or_text_wall(
                "Empty festive German square at dusk with warm lights"
            )
        )
        self.assertFalse(
            _has_people_or_text_wall(
                "Glass facade of a modern courthouse in California at dusk"
            )
        )
        self.assertEqual(DEFAULT_OLLAMA_MODEL, "gemma3:12b")
        self.assertEqual(pick_best_model(["qwen2.5:7b", "gemma3:12b"]), "gemma3:12b")
        self.assertTrue(bool(resolve_ollama_binary()))
        self.assertEqual(
            _transliterate_umlauts("Wilhelmshöher Allee, Gießen"),
            "Wilhelmshoeher Allee, Giessen",
        )

    def test_generic_news_never_repeats_seen_and_dynamic_story_count(self) -> None:
        from engine.remotion_pipeline import _select_generic_news
        from engine.scriptwriter import _story_count_phrase

        old_items = [
            {
                "link": "https://cryptonews.com/news/a/",
                "title": "CFTC finalizes sports contracts rule",
                "summary": "S" * 80,
            },
            {
                "link": "https://cryptonews.com/news/b/",
                "title": "Bitcoin devs pledge post-quantum security",
                "summary": "S" * 80,
            },
        ]
        seen = item_dedup_keys(old_items[0]) | item_dedup_keys(old_items[1])
        self.assertEqual(
            _select_generic_news(old_items, count=3, exclude_keys=seen), []
        )
        fresh = {
            "link": "https://www.newsbtc.com/crypto-news/c/",
            "title": "USDC backs ICE crypto futures",
            "summary": "S" * 80,
        }
        picked = _select_generic_news([*old_items, fresh], count=3, exclude_keys=seen)
        self.assertEqual([x["link"] for x in picked], [fresh["link"]])
        self.assertEqual(_story_count_phrase(2, "en"), "two stories")
        self.assertEqual(_story_count_phrase(3, "de"), "drei Meldungen")

    def test_tts_normalization_de_and_en_and_crypto_title(self) -> None:
        from engine.captions import _write_upload_caption
        from engine.tts_local import (
            _normalize_english_for_kokoro,
            _normalize_german_for_kokoro,
            _strip_espeak_lang_tags,
        )

        self.assertEqual(
            _strip_espeak_lang_tags("bɪs tsʊm nˈɛçstən (en)ˈʌpdeɪt(de)!"),
            "bɪs tsʊm nˈɛçstən ˈʌpdeɪt!",
        )
        de_norm = _normalize_german_for_kokoro(
            "Neue T-Wagen von Alstom ab September 2025. TVöD 11 für Amtfluencer. Bis zum nächsten Update!"
        )
        self.assertIn("zweitausendfünfundzwanzig", de_norm)
        self.assertNotIn("zweitausendfünfundzwanzigster", de_norm)
        self.assertIn("Tee-Wagen", de_norm)
        self.assertIn("Alstomm", de_norm)
        self.assertIn("TV-ÖD", de_norm)
        self.assertIn("Amt-Fluenser", de_norm)
        self.assertIn("Apdejt", de_norm)

        en_norm = _normalize_english_for_kokoro(
            "Resistance at $52,000, cap past $1T, raised $1.5M, up 87%."
        )
        self.assertIn("52,000 dollars", en_norm)
        self.assertIn("1 trillion dollars", en_norm)
        self.assertIn("1.5 million dollars", en_norm)
        self.assertIn("87 percent", en_norm)

        with tempfile.TemporaryDirectory() as td:
            cap = Path(td) / "crypto_caption.txt"
            _write_upload_caption(
                cap,
                brand_name="SmartSignalHub",
                date_badge="DEC 09, 2026",
                website="sandro-abashishvili.de/Bitcoin-Live-Signals",
                lang="en",
                domain_style="crypto",
                remotion_scenes=[
                    {
                        "kind": "card",
                        "title": "Bitcoin Regains $1 Trillion",
                        "source": "Source: NewsBTC",
                    }
                ],
            )
            txt = cap.read_text(encoding="utf-8")
            self.assertIn(
                "Bitcoin Regains $1 Trillion — What Traders Are Watching", txt
            )

            cap_jobs = Path(td) / "jobs_caption.txt"
            _write_upload_caption(
                cap_jobs,
                brand_name="Hessen Aktuell · Jobs",
                date_badge="10.12.2026",
                website="sandro-abashishvili.de/hessen-aktuell/jobs",
                lang="de",
                domain_style="hessen_jobs",
                remotion_scenes=[
                    {
                        "kind": "card",
                        "badge": "OFFENBACH · STELLENANGEBOT",
                        "title": "Forstwirt*in Stadtwald (m/w/d)",
                        "source": "Quelle: Stadt Offenbach",
                    },
                    {
                        "kind": "card",
                        "badge": "FRANKFURT · STELLENANGEBOT",
                        "title": "Buchhaltung",
                        "source": "Quelle: Stadt Frankfurt",
                    },
                    {
                        "kind": "card",
                        "badge": "GIESSEN · STELLENANGEBOT",
                        "title": "Leitung",
                        "source": "Quelle: Stadt Gießen",
                    },
                ],
            )
            self.assertIn(
                "Forstwirt*in Stadtwald (Offenbach) + 2 Jobs in Hessen",
                cap_jobs.read_text(encoding="utf-8"),
            )

            cap_news = Path(td) / "news_caption.txt"
            _write_upload_caption(
                cap_news,
                brand_name="Hessen Aktuell",
                date_badge="10.12.2026",
                website="sandro-abashishvili.de/hessen-aktuell",
                lang="de",
                domain_style="hessen",
                remotion_scenes=[
                    {
                        "kind": "card",
                        "badge": "KASSEL · KULTUR",
                        "title": "Kassel vergibt Tanzfördermittel",
                        "source": "Quelle: Stadt Kassel",
                    }
                ],
            )
            self.assertIn(
                "Kassel vergibt Tanzfördermittel — Hessen Aktuell",
                cap_news.read_text(encoding="utf-8"),
            )

    def test_site_illustrator_key_and_cache_reuse(self) -> None:
        from engine.site_illustrator import (
            illustrate_items,
            item_illustration_filename,
            item_illustration_key,
        )

        item_a = {
            "link": "https://example.org/story-a",
            "title": "Bitcoin hits milestone",
        }
        item_b = {
            "source_url": "https://kassel.de/news/1",
            "title": "Neuer Park in Kassel",
        }
        self.assertEqual(len(item_illustration_key(item_a)), 12)
        self.assertTrue(item_illustration_filename(item_a).startswith("ai_"))
        self.assertTrue(item_illustration_filename(item_a).endswith(".webp"))
        self.assertNotEqual(
            item_illustration_key(item_a), item_illustration_key(item_b)
        )

        with tempfile.TemporaryDirectory() as td:
            cache_dir = Path(td) / "prev_day"
            out_dir = Path(td) / "today"
            cache_dir.mkdir()
            out_dir.mkdir()
            # Pre-populate cache_dir for item_a and out_dir for item_b
            (cache_dir / item_illustration_filename(item_a)).write_bytes(
                b"RIFF" + b"0" * 3000
            )
            (out_dir / item_illustration_filename(item_b)).write_bytes(
                b"RIFF" + b"0" * 3000
            )
            stats = illustrate_items(
                [item_a, item_b],
                output_dir=out_dir,
                site_type="crypto",
                cache_dirs=[cache_dir],
                max_items=5,
            )
            self.assertEqual(stats["existing"], 1)
            self.assertEqual(stats["cached"], 1)
            self.assertEqual(stats["generated"], 0)
            self.assertTrue((out_dir / item_illustration_filename(item_a)).is_file())

    def test_daily_visual_recipe_rotates_and_separates_jobs_from_news(self) -> None:
        from engine.visual_style import VALID_LAYOUTS, resolve_daily_visual_recipe

        base = load_preset("hessen_aktuell")["theme"]
        d1 = datetime(2026, 12, 13)
        d2 = datetime(2026, 12, 14)
        news_d1 = resolve_daily_visual_recipe("hessen", d1, base)
        news_d2 = resolve_daily_visual_recipe("hessen", d2, base)
        jobs_d1 = resolve_daily_visual_recipe("hessen_jobs", d1, base)
        crypto_d1 = resolve_daily_visual_recipe(
            "crypto", d1, load_preset("smartsignalhub")["theme"]
        )

        self.assertIn(news_d1["layoutVariant"], VALID_LAYOUTS)
        self.assertNotEqual(news_d1["layoutVariant"], news_d2["layoutVariant"])
        self.assertNotEqual(news_d1["layoutVariant"], jobs_d1["layoutVariant"])
        self.assertNotEqual(news_d1["theme"]["accent"], jobs_d1["theme"]["accent"])
        self.assertEqual(jobs_d1["storyCounterPrefix"], "JOB")
        self.assertEqual(crypto_d1["storyCounterPrefix"], "SIGNAL")

    def test_youtube_caption_preserves_cc_license_url(self) -> None:
        from publisher.youtube_uploader import parse_caption_file

        with tempfile.TemporaryDirectory() as td:
            cap = Path(td) / "crypto_caption.txt"
            cap.write_text(
                "TITLE:\nBTC Update\n\nDESCRIPTION:\n"
                "Full details: https://sandro-abashishvili.de/Bitcoin-Live-Signals\n\n"
                'Music: "Avant Jazz" by Kevin MacLeod (incompetech.com) — '
                "Licensed under Creative Commons: By Attribution 4.0 "
                "(http://creativecommons.org/licenses/by/4.0/)\n\n#Bitcoin #Shorts\n",
                encoding="utf-8",
            )
            parsed = parse_caption_file(cap)
            self.assertIn("Link in channel profile", parsed["description"])
            self.assertNotIn("sandro-abashishvili.de", parsed["description"])
            self.assertIn(
                "(http://creativecommons.org/licenses/by/4.0/)", parsed["description"]
            )

    def test_youtube_title_aligns_with_midpoint_card_and_fixes_gender_spacing(
        self,
    ) -> None:
        from engine.captions import _short_job_hook
        from publisher.youtube_uploader import parse_caption_file

        self.assertEqual(
            _short_job_hook("Teamleiter :innen Schulhausverwaltung (w/m/d)"),
            "Teamleiter:innen Schulhausverwaltung",
        )
        self.assertEqual(
            _short_job_hook("Gartenarbeiter :in (m/w/d)"), "Gartenarbeiter:in"
        )

        with tempfile.TemporaryDirectory() as td:
            cap = Path(td) / "smartsignalhub_2026-12-14_en_9x16_caption.txt"
            props = Path(td) / "smartsignalhub_2026-12-14_en_9x16_props.json"
            cap.write_text(
                "TITLE:\nStory One — What Traders Are Watching\n\nDESCRIPTION:\nKey stories\n#Bitcoin #Shorts\n",
                encoding="utf-8",
            )
            props.write_text(
                json.dumps(
                    {
                        "scenes": [
                            {"kind": "intro", "title": "Intro"},
                            {"kind": "card", "title": "Story One"},
                            {"kind": "card", "title": "XRP Faces $32 Million Sell-Off"},
                            {"kind": "card", "title": "Story Three"},
                            {"kind": "outro", "title": "Outro"},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            parsed = parse_caption_file(cap)
            self.assertEqual(
                parsed["title"],
                "XRP Faces $32 Million Sell-Off — What Traders Are Watching #Shorts",
            )

    def test_topic_labels_and_crypto_badge_whitelist_block_hallucinations(self) -> None:
        from adapters.hessen_aktuell import TOPIC_LABEL_DE
        from engine.captions import _short_job_hook
        from engine.image_gen import _build_styled_prompt
        from engine.remotion_pipeline import (
            _crypto_fallback_prompt,
            _normalize_crypto_badge,
        )

        self.assertEqual(TOPIC_LABEL_DE["environment"], "UMWELT")
        self.assertEqual(TOPIC_LABEL_DE["health"], "GESUNDHEIT")

        # Hallucinated crypto badge -> clean regulation badge
        self.assertEqual(
            _normalize_crypto_badge(
                "CRYPTONIUS",
                "Senators Question OCC Over Bank Charter",
                "Lawmakers press OCC",
            ),
            "CRYPTO · REGULATION",
        )
        # Ethereum story mislabeled as BITCOIN · LAYER2 -> ETHEREUM · RESEARCH
        self.assertEqual(
            _normalize_crypto_badge(
                "BITCOIN · LAYER2",
                "Ethereum Tops S&P Risk Assessment",
                "S&P Global assessed four blockchains",
            ),
            "ETHEREUM · RESEARCH",
        )
        # Valid badge preserved cleanly
        self.assertEqual(
            _normalize_crypto_badge(
                "BITCOIN · FLOWS", "Bitcoin Outflows Hit Yearly High", ""
            ),
            "BITCOIN · FLOWS",
        )
        # Colon-space after colon in German job titles
        self.assertEqual(
            _short_job_hook("Personalentwickler: in (w/m/d)"), "Personalentwickler:in"
        )
        self.assertEqual(
            _short_job_hook("Landschaftsarchitekt: in Planung (w/m/d)"),
            "Landschaftsarchitekt:in Planung",
        )

        # Empty-scene anchor injected when missing, not duplicated when present
        self.assertIn(
            "empty unoccupied scene",
            _build_styled_prompt("Modern Frankfurt office with whiteboard"),
        )
        self.assertNotIn(
            "empty unoccupied scene",
            _build_styled_prompt("Empty sunlit German city square"),
        )

        # Diverse crypto fallback prompts
        hack_p = _crypto_fallback_prompt(
            {"title": "North Korea Crypto Heist Reaches $7.4B", "summary": "hackers"}
        )
        reg_p = _crypto_fallback_prompt(
            {"title": "Senators Question OCC Over Bank Charter", "summary": ""}
        )
        ex_p = _crypto_fallback_prompt(
            {"title": "Coinbase Expands Futures Offerings", "summary": ""}
        )
        self.assertIn("server", hack_p.lower())
        self.assertIn("neoclassical", reg_p.lower())
        self.assertIn("financial district", ex_p.lower())

    def test_sd15_visual_prompt_cleaner_strips_abstract_and_blocks_security(self) -> None:
        from engine.scriptwriter import (
            _clean_visual_prompt_for_sd15,
            _has_people_or_text_wall,
        )

        raw = (
            "Heavy, open steel vault door with intricate locking mechanisms, dimly lit interior, "
            "emphasizing security and reserves, 35mm lens, macro close-up, editorial photography, "
            "dark tones, conveying the movement of XRP reserves"
        )
        cleaned = _clean_visual_prompt_for_sd15(raw)
        self.assertIn("steel vault door", cleaned.lower())
        self.assertNotIn("security", cleaned.lower())
        self.assertNotIn("emphasizing", cleaned.lower())
        self.assertNotIn("conveying", cleaned.lower())
        self.assertNotIn("35mm lens", cleaned.lower())
        self.assertFalse(_has_people_or_text_wall(cleaned))
        self.assertTrue(_has_people_or_text_wall("vault door with security lock"))
        self.assertTrue(_has_people_or_text_wall("courtyard with white dress silhouette"))

    def test_hessen_jobs_natural_german_voiceover_and_colon_cleanup(self) -> None:
        from adapters.hessen_aktuell import _clean_job_title_for_speech
        from engine.jobs_pipeline import _format_job_voiceover

        self.assertEqual(
            _clean_job_title_for_speech("Sozialpädagog*innen:Sozialpädagogen (m/w/d)"),
            "Sozialpädagoginnen oder Sozialpädagogen",
        )
        vo_dup = _format_job_voiceover(
            location="Kassel",
            employer="Stadt Kassel",
            spoken_title="Leitung Kindertagesbetreuung",
            dept="Jugendamt",
            deadline_spoken="31. Dezember",
            pay="",
        )
        self.assertTrue(vo_dup.startswith("Die Stadt Kassel sucht aktuell:"))
        self.assertNotIn("In Kassel sucht Stadt Kassel", vo_dup)
        self.assertIn("Im Bereich Jugendamt.", vo_dup)

        vo_other = _format_job_voiceover(
            location="Marburg",
            employer="Land Hessen",
            spoken_title="Sachbearbeitung",
            dept="Finanzen",
            deadline_spoken="",
            pay="TV-H E 10",
        )
        self.assertTrue(vo_other.startswith("In Marburg sucht das Land Hessen aktuell:"))
        self.assertIn("Die Vergütung erfolgt nach TV-H E 10.", vo_other)

    def test_schedule_guard_skips_weekends_and_hesse_holidays(self) -> None:
        from datetime import date
        from engine.schedule_guard import skip_reason_for_date

        # 2026 Hesse holidays & Christmas/New Year
        self.assertIn("Heiligabend", skip_reason_for_date(date(2026, 12, 24)) or "")
        self.assertIn("1. Weihnachtstag", skip_reason_for_date(date(2026, 12, 25)) or "")
        self.assertIn("2. Weihnachtstag", skip_reason_for_date(date(2026, 12, 26)) or "")
        self.assertIn("Silvester", skip_reason_for_date(date(2026, 12, 31)) or "")
        self.assertIn("Neujahr", skip_reason_for_date(date(2027, 1, 1)) or "")
        # Easter 2026 is April 5 -> Karfreitag Apr 3, Ostermontag Apr 6, Fronleichnam Jun 4
        self.assertIn("Karfreitag", skip_reason_for_date(date(2026, 4, 3)) or "")
        self.assertIn("Ostermontag", skip_reason_for_date(date(2026, 4, 6)) or "")
        self.assertIn("Fronleichnam", skip_reason_for_date(date(2026, 6, 4)) or "")
        # Weekend (Sunday Dec 27, 2026)
        self.assertIn("Sunday", skip_reason_for_date(date(2026, 12, 27)) or "")
        # Regular workday (Monday Dec 28, 2026)
        self.assertIsNone(skip_reason_for_date(date(2026, 12, 28)))


if __name__ == "__main__":
    unittest.main()
