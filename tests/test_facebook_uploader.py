from __future__ import annotations

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

from publisher.facebook_uploader import (
    exchange_for_permanent_page_tokens,
    format_reel_caption,
    load_upload_history,
    save_upload_record,
    upload_reel_to_facebook,
)


def _mock_resp(payload: dict, ok: bool = True, status_code: int = 200) -> MagicMock:
    m = MagicMock()
    m.ok = ok
    m.status_code = status_code
    m.json.return_value = payload
    return m


class FacebookUploaderTests(unittest.TestCase):
    def test_format_reel_caption_strips_shorts_and_adds_reels(self) -> None:
        with TemporaryDirectory() as td:
            cap = Path(td) / "demo_caption.txt"
            cap.write_text(
                "TITEL:\nHessen Aktuell Update #Shorts\n\nBESCHREIBUNG:\nKurznachrichten aus Hessen #Hessen #Shorts\n",
                encoding="utf-8",
            )
            text = format_reel_caption(cap)
            self.assertIn("Hessen Aktuell Update", text)
            self.assertNotIn("#Shorts", text)
            self.assertIn("#Reels", text)

    def test_save_and_load_history_prevents_duplicates(self) -> None:
        with TemporaryDirectory() as td:
            p = Path(td)
            mp4 = p / "clip.mp4"
            mp4.write_bytes(b"fake-mp4")
            hist = p / "fb_history.json"
            save_upload_record(
                mp4,
                page_key="hessen",
                page_id="1411568702049237",
                video_id="999111",
                path=hist,
            )
            loaded = load_upload_history(hist)
            self.assertEqual(loaded[str(mp4.resolve())]["video_id"], "999111")
            # Duplicate call should skip without hitting network
            vid = upload_reel_to_facebook(mp4, page_key="hessen", history_path=hist)
            self.assertEqual(vid, "999111")

    @patch("publisher.facebook_uploader.requests.get")
    def test_exchange_for_permanent_page_tokens(self, mock_get: MagicMock) -> None:
        mock_get.side_effect = [
            _mock_resp({"access_token": "long_user_tok"}),
            _mock_resp(
                {
                    "data": [
                        {
                            "id": "1411568702049237",
                            "name": "Hessen Aktuell",
                            "access_token": "hessen_perm_tok",
                            "instagram_business_account": {
                                "id": "17841456974266360",
                                "username": "hessenaktuellde",
                            },
                        },
                        {
                            "id": "949608845119263",
                            "name": "Bitcoin Live Signals",
                            "access_token": "btc_perm_tok",
                        },
                    ]
                }
            ),
            _mock_resp(
                {
                    "data": {
                        "is_valid": True,
                        "expires_at": 1800000000,
                        "scopes": ["instagram_content_publish"],
                    }
                }
            ),
            _mock_resp(
                {
                    "data": {
                        "is_valid": True,
                        "expires_at": 0,
                        "scopes": ["pages_manage_posts"],
                    }
                }
            ),
            _mock_resp(
                {
                    "data": {
                        "is_valid": True,
                        "expires_at": 0,
                        "scopes": ["pages_manage_posts"],
                    }
                }
            ),
        ]
        res = exchange_for_permanent_page_tokens(
            "1622690782476451", "secret", "short_tok"
        )
        self.assertEqual(set(res.keys()), {"hessen", "smartsignalhub", "_meta_user"})
        self.assertEqual(res["hessen"]["expires_at"], 0)
        self.assertEqual(res["hessen"]["instagram_username"], "hessenaktuellde")
        self.assertEqual(res["smartsignalhub"]["access_token"], "btc_perm_tok")

    @patch("publisher.facebook_uploader.requests.post")
    def test_upload_reel_3_step_flow(self, mock_post: MagicMock) -> None:
        mock_post.side_effect = [
            _mock_resp(
                {
                    "video_id": "777888999",
                    "upload_url": "https://rupload.facebook.com/video-upload/v21.0/777888999",
                }
            ),
            _mock_resp({"success": True}),
            _mock_resp({"success": True}),
        ]
        with TemporaryDirectory() as td:
            p = Path(td)
            mp4 = p / "daily_reel.mp4"
            mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42")
            cap = p / "daily_reel_caption.txt"
            cap.write_text(
                "TITLE:\nBTC Daily Brief #Shorts\n\nDESCRIPTION:\nSmartSignalHub update #Bitcoin\n",
                encoding="utf-8",
            )
            toks = p / "fb_tokens.json"
            toks.write_text(
                json.dumps(
                    {
                        "pages": {
                            "smartsignalhub": {
                                "page_id": "949608845119263",
                                "name": "Bitcoin Live Signals",
                                "access_token": "perm_tok_btc",
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            hist = p / "fb_hist.json"
            vid = upload_reel_to_facebook(
                mp4, page_key="smartsignalhub", history_path=hist, tokens_path=toks
            )
            self.assertEqual(vid, "777888999")
            self.assertEqual(mock_post.call_count, 3)


if __name__ == "__main__":
    unittest.main()
