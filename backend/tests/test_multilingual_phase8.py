from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app import api as api_module
from app import database, init_db, meeting_repository, multilingual_service, translation, uploads, user_repository
from app.auth import create_access_token
from app.database import ValidationError
from app.language_config import SUPPORTED_LANGUAGES
from app.translation import TranslationError

EXPECTED_35_LANGUAGES = {
    "English", "Telugu", "Hindi", "Tamil", "Kannada", "Malayalam", "Bengali",
    "Marathi", "Gujarati", "Punjabi", "Urdu", "Odia", "Assamese", "Spanish",
    "French", "German", "Portuguese", "Italian", "Russian", "Arabic", "Chinese",
    "Japanese", "Korean", "Indonesian", "Turkish", "Thai", "Vietnamese", "Dutch",
    "Polish", "Greek", "Hebrew", "Persian", "Swahili", "Ukrainian", "Romanian",
}


class MultilingualPhase8Tests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)
        self.db_path = self.temp_path / "test_phase8.db"
        self.upload_dir = self.temp_path / "uploads"

        self.db_patch = patch.object(database, "DATABASE_PATH", self.db_path)
        self.upload_dir_patch = patch.object(uploads, "UPLOAD_DIR", self.upload_dir)
        self.api_upload_dir_patch = patch.object(api_module, "UPLOAD_DIR", self.upload_dir)

        self.db_patch.start()
        self.upload_dir_patch.start()
        self.api_upload_dir_patch.start()

        init_db.create_tables()
        self.client = TestClient(
            api_module.create_app(enable_scheduler=False),
            raise_server_exceptions=False,
        )

    def tearDown(self):
        self.api_upload_dir_patch.stop()
        self.upload_dir_patch.stop()
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def _auth_headers(self, user):
        token, _ = create_access_token(user["id"], user["email"])
        return {"Authorization": f"Bearer {token}"}

    def test_all_35_languages_configured_and_exposed(self):
        self.assertEqual(len(SUPPORTED_LANGUAGES), 35)
        self.assertEqual(set(SUPPORTED_LANGUAGES.values()), EXPECTED_35_LANGUAGES)

        res = self.client.get("/languages")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["count"], 35)

    def test_user_language_preference_get_set_and_default(self):
        user = user_repository.create_user("Keerthi", "k@example.com", "en")
        token, _ = create_access_token(user["id"], user["email"])
        headers = {"Authorization": f"Bearer {token}"}
        user_id = user["id"]
        self.assertEqual(user["preferred_language"], "en")

        pref = self.client.get(f"/users/{user_id}/language", headers=headers)
        self.assertEqual(pref.status_code, 200)
        self.assertEqual(pref.json()["preferred_language"], "en")
        self.assertEqual(pref.json()["language_name"], "English")

        updated = self.client.patch(
            f"/users/{user_id}/language",
            json={"preferred_language": "hi"},
            headers=headers,
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["preferred_language"], "hi")

        pref_after = self.client.get(f"/users/{user_id}/language", headers=headers)
        self.assertEqual(pref_after.json()["preferred_language"], "hi")
        self.assertEqual(pref_after.json()["language_name"], "Hindi")

    def test_translation_caching_chunking_and_error_handling(self):
        with self.assertRaises(ValidationError):
            translation.translate_text("", "hi")
        with self.assertRaises(ValidationError):
            translation.translate_text("Hello", "xx")

        # Long text splits cleanly into multiple chunks
        long_text = "\n\n".join([f"Paragraph {i}: Discussion of FastAPI module." for i in range(120)])
        chunks = translation._split_text_for_translation(long_text, max_chars=800)
        self.assertGreater(len(chunks), 3)

        mock_client = MagicMock()
        mock_choice = MagicMock()
        mock_choice.message.content = "नमस्ते टीम"
        mock_client.chat.completions.create.return_value = MagicMock(choices=[mock_choice])

        with patch("app.translation.get_groq_client", return_value=mock_client):
            first = translation.translate_text("Hello team", "hi")
            self.assertFalse(first["cached"])
            self.assertEqual(first["translated_text"], "नमस्ते टीम")

            second = translation.translate_text("Hello team", "hi")
            self.assertTrue(second["cached"])
            self.assertEqual(second["translated_text"], "नमस्ते टीम")
            self.assertEqual(mock_client.chat.completions.create.call_count, 1)

        # Upstream error wraps cleanly into TranslationError
        failing_client = MagicMock()
        failing_client.chat.completions.create.side_effect = RuntimeError("Groq timeout")
        with patch("app.translation.get_groq_client", return_value=failing_client):
            with self.assertRaises(TranslationError):
                translation.translate_text("Uncached phrase", "ta")

    def test_complete_meeting_translation_preserves_originals_and_caches(self):
        user = user_repository.create_user("Bhumika", "b@example.com", "te")
        meeting = meeting_repository.create_meeting(
            "Sprint Review",
            user_id=user["id"],
            status="completed",
        )
        original_summary = (
            "1. MEETING SUMMARY\n"
            "The team reviewed FastAPI and SQLite milestones.\n\n"
            "2. KEY DISCUSSION POINTS\n"
            "- FastAPI migration is complete.\n"
            "- SQLite indexes improved query performance.\n\n"
            "3. DECISIONS MADE\n"
            "- Deploy Batch 1 by 2026-12-15.\n"
        )
        meeting_repository.save_complete_meeting(
            meeting["id"],
            {
                "original_transcript": "Bhumika: Deploy FastAPI by 2026-12-15.",
                "translated_transcript": "Bhumika: Deploy FastAPI by 2026-12-15.",
                "original_summary": original_summary,
                "translated_summary": original_summary,
                "original_actions": {
                    "action_items": [
                        {
                            "task": "Deploy FastAPI backend",
                            "assigned_to": "Bhumika",
                            "deadline": "2026-12-15",
                            "status": "pending",
                        }
                    ],
                    "decisions": [{"decision": "Deploy Batch 1 by 2026-12-15"}],
                    "follow_up_items": [
                        {
                            "description": "Review production logs",
                            "follow_up_date": "2026-12-18",
                        }
                    ],
                },
            },
            "en",
        )

        # Translate on demand into Spanish via API (single language only)
        call_count = 0

        def fake_translate(text, target_language, use_cache=True):
            nonlocal call_count
            call_count += 1
            return {
                "language_code": target_language,
                "target_language": SUPPORTED_LANGUAGES[target_language],
                "translated_text": f"[{target_language}] {text}",
                "cached": False,
            }

        headers = self._auth_headers(user)
        with patch("app.multilingual_service.translate_text", side_effect=fake_translate):
            res1 = self.client.post(
                f"/meetings/{meeting['id']}/translate",
                json={"target_language": "es"},
                headers=headers,
            )
            self.assertEqual(res1.status_code, 200, res1.text)
            body1 = res1.json()
            self.assertEqual(body1["language_code"], "es")
            self.assertFalse(body1["cached"])
            self.assertEqual(len(body1["translated"]["key_points"]), 2)
            self.assertTrue(body1["translated"]["transcript"].startswith("[es] "))
            self.assertEqual(body1["translated"]["action_items"][0]["assigned_to"], "Bhumika")
            self.assertEqual(body1["translated"]["action_items"][0]["deadline"], "2026-12-15")
            self.assertEqual(body1["translated"]["follow_ups"][0]["follow_up_date"], "2026-12-18")
            calls_after_first = call_count

            # Second request reuses stored meeting_translations snapshot (cached=True, 0 new calls)
            res2 = self.client.get(
                f"/meetings/{meeting['id']}/translation",
                params={"language": "es"},
                headers=headers,
            )
            self.assertEqual(res2.status_code, 200)
            self.assertTrue(res2.json()["cached"])
            self.assertEqual(call_count, calls_after_first)

        # Original meeting data remains completely untouched
        original_details = meeting_repository.get_meeting_details(meeting["id"])
        self.assertEqual(
            original_details["transcript"]["original_transcript"],
            "Bhumika: Deploy FastAPI by 2026-12-15.",
        )
        self.assertEqual(
            original_details["action_items"][0]["task"],
            "Deploy FastAPI backend",
        )

    def test_translate_api_failure_returns_502(self):
        user = user_repository.create_user("FailUser", "fail@example.com", "en")
        headers = self._auth_headers(user)
        meeting = meeting_repository.create_meeting(
            "Fail Translation",
            user_id=user["id"],
            status="completed",
        )
        meeting_repository.save_transcript(meeting["id"], "Hello world", "Hello world", "en")
        meeting_repository.save_summary(meeting["id"], "Short summary", "Short summary", "en")

        with patch(
            "app.multilingual_service.translate_text",
            side_effect=TranslationError("Upstream translation error"),
        ):
            res = self.client.post(
                f"/meetings/{meeting['id']}/translate",
                json={"target_language": "fr"},
                headers=headers,
            )
            self.assertEqual(res.status_code, 502)


if __name__ == "__main__":
    unittest.main()
