import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import api as api_module
from app import auth, database, init_db, uploads, user_repository
from app.transcription import TranscriptionError

SAMPLE_WAV = Path(__file__).resolve().parents[1] / "samples" / "meeting-90s.wav"


class FastApiPhase6Tests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_api.db"
        self.upload_dir = Path(self.temp_dir.name) / "uploads"

        self.db_patch = patch.object(database, "DATABASE_PATH", self.db_path)
        self.upload_dir_patch = patch.object(uploads, "UPLOAD_DIR", self.upload_dir)

        self.db_patch.start()
        self.upload_dir_patch.start()

        init_db.create_tables()
        self.app = api_module.create_app(enable_scheduler=False)
        self.client = TestClient(self.app, raise_server_exceptions=False)

    def tearDown(self):
        self.upload_dir_patch.stop()
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def _register_and_auth(
        self,
        name="Test User",
        email="user@example.com",
        password="StrongPassword123!",
        preferred_language="en",
    ):
        user = user_repository.create_user(
            name=name,
            email=email,
            preferred_language=preferred_language,
            password_hash=auth.hash_password(password),
            email_verified=1,
        )
        token, _ = auth.create_access_token(user["id"], user["email"])
        return user, {"Authorization": f"Bearer {token}"}

    def test_health_languages_docs_and_cors(self):
        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        body = health.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["database"], "connected")
        self.assertIsInstance(body["groq_configured"], bool)

        langs = self.client.get("/languages")
        self.assertEqual(langs.status_code, 200)
        self.assertEqual(langs.json()["count"], 35)

        docs = self.client.get("/docs")
        self.assertEqual(docs.status_code, 200)
        schema = self.client.get("/openapi.json")
        self.assertEqual(schema.status_code, 200)

        preflight = self.client.options(
            "/meetings",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )
        self.assertEqual(preflight.status_code, 200)
        self.assertEqual(
            preflight.headers.get("access-control-allow-origin"),
            "http://localhost:5173",
        )

    def test_audio_upload_and_duration_endpoints(self):
        _, headers = self._register_and_auth(email="audio@example.com")
        wav_bytes = SAMPLE_WAV.read_bytes()

        res = self.client.post(
            "/audio/upload",
            files={"file": ("meeting-90s.wav", wav_bytes, "audio/wav")},
            headers=headers,
        )
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data["format"], "WAV")
        self.assertEqual(data["size_bytes"], len(wav_bytes))
        self.assertEqual(data["duration_minutes"], 1.5)
        self.assertEqual(len(data["file_hash"]), 64)

        dur = self.client.post(
            "/audio/duration",
            content=wav_bytes,
            headers={
                **headers,
                "Content-Type": "audio/wav",
                "Content-Length": str(len(wav_bytes)),
            },
        )
        self.assertEqual(dur.status_code, 200)
        self.assertEqual(dur.json()["duration_minutes"], 1.5)

        bad_sig = self.client.post(
            "/audio/upload",
            files={"file": ("fake.wav", b"NOT_A_WAV", "audio/wav")},
            headers=headers,
        )
        self.assertEqual(bad_sig.status_code, 415)

        bad_ext = self.client.post(
            "/audio/upload",
            files={"file": ("notes.txt", b"hello", "text/plain")},
            headers=headers,
        )
        self.assertEqual(bad_ext.status_code, 415)

    def test_user_crud_and_language_endpoints(self):
        created = self.client.post(
            "/auth/register",
            json={
                "name": "Keerthi",
                "email": "Keerthi@Example.com",
                "password": "StrongPassword123!",
                "confirm_password": "StrongPassword123!",
                "preferred_language": "te",
            },
        )
        self.assertEqual(created.status_code, 201, created.text)
        user = created.json()["user"]
        self.assertEqual(user["email"], "keerthi@example.com")
        self.assertNotIn("mobile_number", user)
        self.assertNotIn("password_hash", user)

        login = self.client.post(
            "/auth/login",
            json={"email": "keerthi@example.com", "password": "StrongPassword123!"},
        )
        self.assertEqual(login.status_code, 200, login.text)
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        dup = self.client.post(
            "/auth/register",
            json={
                "name": "Other",
                "email": "keerthi@example.com",
                "password": "StrongPassword123!",
                "confirm_password": "StrongPassword123!",
                "preferred_language": "en",
            },
        )
        self.assertEqual(dup.status_code, 409)

        fetched = self.client.get(f"/users/{user['id']}", headers=headers)
        self.assertEqual(fetched.status_code, 200)
        self.assertEqual(fetched.json()["name"], "Keerthi")

        patched = self.client.patch(
            f"/users/{user['id']}",
            json={"name": "Keerthi Updated"},
            headers=headers,
        )
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(patched.json()["name"], "Keerthi Updated")

        lang_patch = self.client.patch(
            f"/users/{user['id']}/language",
            json={"preferred_language": "ta"},
            headers=headers,
        )
        self.assertEqual(lang_patch.status_code, 200)
        self.assertEqual(lang_patch.json()["preferred_language"], "ta")

        bad_lang = self.client.patch(
            f"/users/{user['id']}/language",
            json={"preferred_language": "xx"},
            headers=headers,
        )
        self.assertEqual(bad_lang.status_code, 400)

        listed = self.client.get("/users", headers=headers)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json()["count"], 1)

        deleted = self.client.delete(f"/users/{user['id']}", headers=headers)
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self.client.get(f"/users/{user['id']}", headers=headers).status_code, 401)

    def test_meeting_processing_crud_search_filter_and_action_items(self):
        user, headers = self._register_and_auth(
            name="Owner",
            email="owner@example.com",
            preferred_language="te",
        )

        wav_bytes = SAMPLE_WAV.read_bytes()
        upload_res = self.client.post(
            "/audio/upload",
            files={"file": ("meeting-90s.wav", wav_bytes, "audio/wav")},
            headers=headers,
        ).json()

        mocked_ai_result = {
            "original_transcript": "Owner: Ship FastAPI by Friday.",
            "translated_transcript": "ఓనర్: శుక్రవారం నాటికి FastAPI పంపండి.",
            "original_summary": "Team agreed to ship FastAPI.",
            "translated_summary": "FastAPI పంపాలని బృందం అంగీకరించింది.",
            "original_actions": {
                "action_items": [
                    {
                        "task": "Ship FastAPI endpoints",
                        "assigned_to": "Owner",
                        "deadline": "Friday",
                        "status": "pending",
                    }
                ],
                "decisions": [{"decision": "Use FastAPI for backend"}],
                "follow_up_items": [
                    {"description": "Verify Swagger docs", "follow_up_date": "Monday"}
                ],
                "next_meeting": {"suggested": False, "date": None, "reason": None},
            },
            "translated_actions": {},
            "transcription_details": {"duration_seconds": 90.0, "language": "en"},
        }

        with patch("app.meeting_processor.process_meeting", return_value=mocked_ai_result):
            proc = self.client.post(
                "/meetings/process",
                json={
                    "upload_id": upload_res["upload_id"],
                    "title": "FastAPI Launch Sync",
                    "target_language": "te",
                    "user_id": user["id"],
                    "meeting_date": "2026-12-06 10:00:00",
                },
                headers=headers,
            )
            self.assertEqual(proc.status_code, 201)
            details = proc.json()
            meeting_id = details["meeting"]["id"]
            self.assertEqual(details["meeting"]["status"], "completed")
            self.assertEqual(len(details["action_items"]), 1)
            self.assertEqual(len(details["decisions"]), 1)
            self.assertEqual(len(details["follow_ups"]), 1)

            # Duplicate audio processing blocked with 409 Conflict
            dup_proc = self.client.post(
                "/meetings/process",
                json={
                    "upload_id": upload_res["upload_id"],
                    "title": "Duplicate Attempt",
                    "target_language": "te",
                },
                headers=headers,
            )
            self.assertEqual(dup_proc.status_code, 409)

        # Search and combined filter
        searched = self.client.get(
            "/meetings/search",
            params={"q": "Launch"},
            headers=headers,
        )
        self.assertEqual(searched.status_code, 200)
        self.assertEqual(searched.json()["count"], 1)

        filtered = self.client.get(
            "/meetings/filter",
            params={
                "title": "FastAPI",
                "start_date": "2026-12-01",
                "end_date": "2026-12-10",
                "status": "completed",
                "sort_by": "title_asc",
            },
            headers=headers,
        )
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(filtered.json()["count"], 1)

        # Update meeting
        updated = self.client.patch(
            f"/meetings/{meeting_id}",
            json={"title": "FastAPI Launch Final"},
            headers=headers,
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["title"], "FastAPI Launch Final")

        # Action item endpoints
        items = self.client.get(
            "/action-items",
            params={"assigned_to": "Owner"},
            headers=headers,
        )
        self.assertEqual(items.status_code, 200)
        self.assertEqual(items.json()["count"], 1)
        item_id = items.json()["action_items"][0]["id"]

        item_patch = self.client.patch(
            f"/action-items/{item_id}",
            json={"status": "completed", "deadline": "Thursday"},
            headers=headers,
        )
        self.assertEqual(item_patch.status_code, 200)
        self.assertEqual(item_patch.json()["status"], "completed")

        # Delete meeting
        deleted = self.client.delete(f"/meetings/{meeting_id}", headers=headers)
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self.client.get(f"/meetings/{meeting_id}", headers=headers).status_code, 404)

    def test_processing_failure_marks_meeting_failed_and_hides_secrets(self):
        _, headers = self._register_and_auth(email="failuser@example.com")
        wav_bytes = SAMPLE_WAV.read_bytes()
        with patch.dict(os.environ, {"GROQ_API_KEY": "super-secret-groq-key-123"}):
            with patch(
                "app.meeting_processor.process_meeting",
                side_effect=TranscriptionError("Upstream failed with key super-secret-groq-key-123"),
            ):
                res = self.client.post(
                    "/meetings/process-file",
                    files={"file": ("meeting-90s.wav", wav_bytes, "audio/wav")},
                    data={"title": "Failing Meeting", "target_language": "en"},
                    headers=headers,
                )
                self.assertEqual(res.status_code, 502)
                self.assertNotIn("super-secret-groq-key-123", res.text)
                self.assertIn("[REDACTED]", res.json()["detail"])

        meetings = self.client.get(
            "/meetings",
            params={"status": "failed"},
            headers=headers,
        ).json()
        self.assertEqual(meetings["count"], 1)
        self.assertIsNone(meetings["meetings"][0]["file_hash"])

    def test_jwt_authentication_protection(self):
        unauthorized = self.client.post(
            "/meetings",
            json={"title": "Protected Meeting"},
        )
        self.assertEqual(unauthorized.status_code, 401)

        _, headers = self._register_and_auth(email="jwt@example.com")
        authorized = self.client.post(
            "/meetings",
            json={"title": "Protected Meeting"},
            headers=headers,
        )
        self.assertEqual(authorized.status_code, 201)


if __name__ == "__main__":
    unittest.main()
