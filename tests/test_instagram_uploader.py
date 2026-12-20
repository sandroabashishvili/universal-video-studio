from __future__ import annotations

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

from publisher.instagram_uploader import (
    format_instagram_caption,
    load_instagram_credentials,
    upload_reel_to_instagram,
)


def _mock_resp(payload: dict, ok: bool = True, status_code: int = 200) -> MagicMock:
    m = MagicMock()
    m.ok = ok
    m.status_code = status_code
    m.json.return_value = payload
    return m


class InstagramUploaderTests(unittest.TestCase):
    def test_format_instagram_caption_compact_no_dead_urls(self) -> None:
        with TemporaryDirectory() as td:
            cap = Path(td) / "hessen_caption.txt"
            cap.write_text(
                "TITEL:\n"
                "Radschnellverbindung freigegeben | Hessen Aktuell (06.12.2026)\n\n"
                "BESCHREIBUNG:\n"
                "Die wichtigsten Meldungen vom 06.12.2026:\n"
                "• Radschnellverbindung freigegeben (Quelle: Stadt Kassel)\n"
                "• Zweite Meldung (Quelle: Wiesbaden)\n\n"
                "Alle Details & Originalquellen: https://sandro-abashishvili.de/hessen-aktuell\n"
                "Hinweis: Symbolbilder (KI-generiert).\n\n"
                "#HessenAktuell #Hessen #Kassel #Shorts\n",
                encoding="utf-8",
            )
            out = format_instagram_caption(cap)
            self.assertIn("Hessen Aktuell · 06.12.2026", out)
            self.assertEqual(out.count("Radschnellverbindung freigegeben"), 1)
            self.assertNotIn("https://", out)
            self.assertNotIn("(Quelle:", out)
            self.assertNotIn("#Shorts", out)
            self.assertIn("Link in der Bio", out)
            self.assertIn("#Reels", out)

    def test_load_credentials_skips_unlinked_page(self) -> None:
        with TemporaryDirectory() as td:
            toks = Path(td) / "fb_tokens.json"
            toks.write_text(
                json.dumps(
                    {
                        "meta_user": {"access_token": "long_user_tok"},
                        "pages": {
                            "hessen": {
                                "page_id": "1411568702049237",
                                "access_token": "page_tok",
                                "instagram_user_id": "17841456974266360",
                                "instagram_username": "hessenaktuellde",
                            },
                            "smartsignalhub": {
                                "page_id": "949608845119263",
                                "access_token": "btc_tok",
                                "instagram_user_id": "",
                                "instagram_username": "",
                            },
                        },
                    }
                ),
                encoding="utf-8",
            )
            self.assertEqual(
                load_instagram_credentials("hessen", tokens_path=toks),
                ("17841456974266360", "hessenaktuellde", "page_tok"),
            )
            self.assertIsNone(
                load_instagram_credentials("smartsignalhub", tokens_path=toks)
            )

    @patch("publisher.instagram_uploader.cleanup_temp_remote")
    @patch(
        "publisher.instagram_uploader.stage_video_to_temp_url",
        return_value=(
            "gdrive:tmp/a.mp4",
            "https://drive.usercontent.google.com/download?id=abc",
        ),
    )
    @patch("publisher.instagram_uploader.requests.get")
    @patch("publisher.instagram_uploader.requests.post")
    def test_upload_reel_async_flow_and_cleanup(
        self,
        mock_post: MagicMock,
        mock_get: MagicMock,
        _mock_stage: MagicMock,
        mock_cleanup: MagicMock,
    ) -> None:
        mock_post.side_effect = [
            _mock_resp({"id": "180001"}),
            _mock_resp({"id": "190002"}),
        ]
        mock_get.side_effect = [
            _mock_resp({"status_code": "FINISHED"}),
            _mock_resp({"permalink": "https://www.instagram.com/reel/DEMO123/"}),
        ]
        with TemporaryDirectory() as td:
            p = Path(td)
            mp4 = p / "hessen_demo.mp4"
            mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42")
            cap = p / "hessen_demo_caption.txt"
            cap.write_text(
                "TITEL:\nHessen News #Shorts\n\nBESCHREIBUNG:\nKurznachrichten #Hessen\n",
                encoding="utf-8",
            )
            toks = p / "fb_tokens.json"
            toks.write_text(
                json.dumps(
                    {
                        "pages": {
                            "hessen": {
                                "page_id": "1411568702049237",
                                "access_token": "page_tok",
                                "instagram_user_id": "17841456974266360",
                                "instagram_username": "hessenaktuellde",
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            hist = p / "ig_hist.json"
            mid = upload_reel_to_instagram(
                mp4, page_key="hessen", history_path=hist, tokens_path=toks
            )
            self.assertEqual(mid, "190002")
            self.assertEqual(mock_post.call_count, 2)
            mock_cleanup.assert_called_once_with("gdrive:tmp/a.mp4")
            # Duplicate call skips cleanly without network or staging
            mid2 = upload_reel_to_instagram(
                mp4, page_key="hessen", history_path=hist, tokens_path=toks
            )
            self.assertEqual(mid2, "190002")
            self.assertEqual(mock_post.call_count, 2)


if __name__ == "__main__":
    unittest.main()
