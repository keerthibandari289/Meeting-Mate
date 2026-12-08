import asyncio
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone as dt_timezone
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import groq
import httpx
import jwt

from app import api as api_module
from app import (
    action_extractor,
    auth,
    database,
    groq_client,
    init_db,
    meeting_processor,
    meeting_repository,
    meeting_summary,
    reminder_scheduler,
    tts_service,
    uploads,
    user_repository,
)
from app.database import DatabaseError
from app.rate_limiter import SlidingWindowRateLimiter

BACKEND_DIR = Path(__file__).resolve().parents[1]
SAMPLE_WAV = BACKEND_DIR / "samples" / "meeting-90s.wav"
SAMPLE_SPEECH_WAV = BACKEND_DIR / "sample_meeting.wav"


def _make_httpx_response(status_code: int) -> httpx.Response:
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/test")
    return httpx.Response(status_code=status_code, request=req)


class SecurityReliabilityPreBatch3Tests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)
        self.db_path = self.temp_path / "test_prebatch3.db"
        self.upload_dir = self.temp_path / "uploads"
        self.tts_dir = self.temp_path / "tts_audio"

        self.db_patch = patch.object(database, "DATABASE_PATH", self.db_path)
        self.upload_dir_patch = patch.object(uploads, "UPLOAD_DIR", self.upload_dir)
        self.api_upload_dir_patch = patch.object(api_module, "UPLOAD_DIR", self.upload_dir)
        self.tts_dir_patch = patch.object(tts_service, "TTS_AUDIO_DIR", self.tts_dir)

        self.db_patch.start()
        self.upload_dir_patch.start()
        self.api_upload_dir_patch.start()
        self.tts_dir_patch.start()

        init_db.create_tables()
        self.client = TestClient(
            api_module.create_app(enable_scheduler=False, rate_limit_enabled=False),
            raise_server_exceptions=False,
        )

    def tearDown(self):
        self.tts_dir_patch.stop()
        self.api_upload_dir_patch.stop()
        self.upload_dir_patch.stop()
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def _register(
        self,
        name,
        email,
        password="StrongPassword123!",
        preferred_language="en",
    ):
        res = self.client.post(
            "/auth/register",
            json={
                "name": name,
                "email": email,
                "password": password,
                "confirm_password": password,
                "preferred_language": preferred_language,
            },
        )
        return res

    def _create_verified_user(self, name, email, password="StrongPassword123!", preferred_language="en"):
        user = user_repository.create_user(
            name=name,
            email=email,
            preferred_language=preferred_language,
            password_hash=auth.hash_password(password),
            email_verified=1,
        )
        token, _ = auth.create_access_token(user["id"], user["email"])
        return {"user": user, "access_token": token}

    def _auth_headers(self, token):
        return {"Authorization": f"Bearer {token}"}

    # ------------------------------------------------------------------
    # Module 1: Authentication, Password Hashing, JWT Validation
    # ------------------------------------------------------------------

    def test_registration_login_password_hashing_and_jwt_validation(self):
        with patch.dict(os.environ, {"JWT_SECRET_KEY": "unit-test-jwt-secret"}):
            # Weak password rejected
            weak = self._register("Weak", "weak@example.com", password="short")
            self.assertEqual(weak.status_code, 422)
            with self.assertRaises(database.ValidationError):
                auth.validate_password_strength("short")

            # Direct email/password registration creates user immediately without phone number
            reg = self._register("Alice", "Alice@Example.com", preferred_language="hi")
            self.assertEqual(reg.status_code, 201, reg.text)
            user = reg.json()["user"]
            self.assertEqual(user["email"], "alice@example.com")
            self.assertNotIn("mobile_number", user)
            self.assertNotIn("password_hash", reg.text)

            # Verify bcrypt hash persisted in SQLite
            conn = database.get_connection()
            try:
                stored_hash = conn.execute(
                    "SELECT password_hash FROM users WHERE id = ?",
                    (user["id"],),
                ).fetchone()["password_hash"]
            finally:
                conn.close()
            self.assertTrue(stored_hash.startswith("$2"))
            self.assertTrue(auth.verify_password("StrongPassword123!", stored_hash))
            self.assertFalse(auth.verify_password("WrongPassword!", stored_hash))

            # Duplicate email rejected (409)
            dup = self._register("Alice Two", "alice@example.com")
            self.assertEqual(dup.status_code, 409)

            # Invalid login cases -> 401
            bad_pw = self.client.post(
                "/auth/login",
                json={"email": "alice@example.com", "password": "WrongPassword123!"},
            )
            self.assertEqual(bad_pw.status_code, 401)

            missing_email = self.client.post(
                "/auth/login",
                json={"email": "nobody@example.com", "password": "StrongPassword123!"},
            )
            self.assertEqual(missing_email.status_code, 401)

            # Valid login -> 200
            good_login = self.client.post(
                "/auth/login",
                json={"email": "ALICE@example.com", "password": "StrongPassword123!"},
            )
            self.assertEqual(good_login.status_code, 200)
            login_token = good_login.json()["access_token"]

            # /auth/me with valid token -> 200
            me = self.client.get("/auth/me", headers=self._auth_headers(login_token))
            self.assertEqual(me.status_code, 200)
            self.assertEqual(me.json()["id"], user["id"])

            # Protected routes reject missing, malformed, wrong-secret, and expired tokens
            self.assertEqual(self.client.get("/auth/me").status_code, 401)
            self.assertEqual(self.client.get("/meetings").status_code, 401)
            self.assertEqual(
                self.client.get("/auth/me", headers={"Authorization": "Bearer not-a-jwt"}).status_code,
                401,
            )

            wrong_sig = jwt.encode(
                {
                    "sub": str(user["id"]),
                    "type": "access",
                    "exp": int((datetime.now(dt_timezone.utc) + timedelta(minutes=5)).timestamp()),
                },
                "different-secret",
                algorithm="HS256",
            )
            self.assertEqual(
                self.client.get("/auth/me", headers=self._auth_headers(wrong_sig)).status_code,
                401,
            )

            expired_tok = jwt.encode(
                {
                    "sub": str(user["id"]),
                    "type": "access",
                    "exp": int((datetime.now(dt_timezone.utc) - timedelta(minutes=5)).timestamp()),
                },
                "unit-test-jwt-secret",
                algorithm="HS256",
            )
            self.assertEqual(
                self.client.get("/auth/me", headers=self._auth_headers(expired_tok)).status_code,
                401,
            )
            _ = login_token

    # ------------------------------------------------------------------
    # Module 1: Strict Cross-User & Ownerless Resource Isolation
    # ------------------------------------------------------------------

    def test_cross_user_isolation_and_orphan_record_protection(self):
        reg_a = self._create_verified_user("User A", "a@example.com")
        reg_b = self._create_verified_user("User B", "b@example.com")
        user_a, hdr_a = reg_a["user"], self._auth_headers(reg_a["access_token"])
        user_b, hdr_b = reg_b["user"], self._auth_headers(reg_b["access_token"])

        wav_bytes = SAMPLE_WAV.read_bytes()

        # User A uploads audio & processes meeting
        up_a = self.client.post(
            "/audio/upload",
            files={"file": ("meeting.wav", wav_bytes, "audio/wav")},
            headers=hdr_a,
        )
        self.assertEqual(up_a.status_code, 201)
        upload_id_a = up_a.json()["upload_id"]

        # User B cannot process User A's upload_id (403)
        stolen_upload = self.client.post(
            "/meetings/process",
            json={"upload_id": upload_id_a, "title": "Stolen Upload", "target_language": "en"},
            headers=hdr_b,
        )
        self.assertEqual(stolen_upload.status_code, 403)

        mocked_ai = {
            "original_transcript": "Alice: Finish report by 2030-05-01.",
            "translated_transcript": "Alice: Finish report by 2030-05-01.",
            "original_summary": "Summary for User A.",
            "translated_summary": "Summary for User A.",
            "original_actions": {
                "action_items": [
                    {
                        "task": "Finish report",
                        "assigned_to": "Alice",
                        "deadline": "2030-05-01",
                        "status": "pending",
                    }
                ],
                "decisions": [{"decision": "Approve budget"}],
                "follow_up_items": [{"description": "Check metrics", "follow_up_date": "2030-05-03"}],
                "next_meeting": {
                    "suggested": True,
                    "is_confirmed": False,
                    "date": "2030-05-10",
                    "time": "10:00",
                    "reason": "Review progress",
                },
            },
            "translated_actions": {},
            "transcription_details": {"duration_seconds": 90.0, "language": "en"},
        }
        with patch("app.meeting_processor.process_meeting", return_value=mocked_ai):
            proc_a = self.client.post(
                "/meetings/process",
                json={"upload_id": upload_id_a, "title": "User A Meeting", "target_language": "en"},
                headers=hdr_a,
            )
            self.assertEqual(proc_a.status_code, 201)
            meeting_a_id = proc_a.json()["meeting"]["id"]
            item_a_id = proc_a.json()["action_items"][0]["id"]

            # Duplicate hash in User B's own workspace succeeds independently!
            up_b = self.client.post(
                "/audio/upload",
                files={"file": ("meeting.wav", wav_bytes, "audio/wav")},
                headers=hdr_b,
            ).json()
            proc_b = self.client.post(
                "/meetings/process",
                json={"upload_id": up_b["upload_id"], "title": "User B Meeting", "target_language": "en"},
                headers=hdr_b,
            )
            self.assertEqual(proc_b.status_code, 201)

        # User A creates calendar event, suggestion, reminder, notification, and TTS audio
        ev_a = self.client.post(
            "/calendar/events",
            json={
                "title": "A Event",
                "event_date": "2030-05-20",
                "start_time": "09:00",
                "end_time": "10:00",
                "meeting_id": meeting_a_id,
            },
            headers=hdr_a,
        ).json()
        with patch("app.api.extract_meeting_actions", return_value=mocked_ai["original_actions"]):
            sugg_a = self.client.post(
                f"/meetings/{meeting_a_id}/suggestions/extract",
                headers=hdr_a,
            ).json()["suggestions"][0]
        rem_a = self.client.post(
            "/reminders",
            json={
                "reminder_type": "custom",
                "title": "A Reminder",
                "message": "Secret A task",
                "remind_at": "2030-05-01 09:00:00",
                "meeting_id": meeting_a_id,
            },
            headers=hdr_a,
        ).json()
        notif_a = self.client.post(
            "/notifications",
            json={
                "notification_type": "meeting_update",
                "title": "A Notice",
                "message": "Private update",
            },
            headers=hdr_a,
        ).json()
        tts_prep = tts_service.prepare_meeting_tts_job(
            meeting_id=meeting_a_id,
            content_type="summary",
            user_id=user_a["id"],
            audio_dir=self.tts_dir,
        )
        tts_rec = tts_prep["record"]
        tts_prep["file_path"].write_bytes(b"FAKE_MP3")
        conn = database.get_connection()
        try:
            conn.execute(
                "UPDATE tts_audio_files SET status = 'completed', size_bytes = 8, duration_seconds = 1.0 WHERE id = ?",
                (tts_rec["id"],),
            )
            conn.commit()
        finally:
            conn.close()

        # Cross-user checks: User B gets 403 on every resource owned by User A
        forbidden_requests = [
            ("GET", f"/users/{user_a['id']}", None),
            ("PATCH", f"/users/{user_a['id']}", {"name": "Hacked"}),
            ("DELETE", f"/users/{user_a['id']}", None),
            ("GET", f"/meetings/{meeting_a_id}", None),
            ("GET", f"/meetings/{meeting_a_id}/status", None),
            ("PATCH", f"/meetings/{meeting_a_id}", {"title": "Hacked"}),
            ("DELETE", f"/meetings/{meeting_a_id}", None),
            ("PATCH", f"/action-items/{item_a_id}", {"status": "completed"}),
            ("POST", f"/meetings/{meeting_a_id}/translate", {"target_language": "hi"}),
            ("GET", f"/meetings/{meeting_a_id}/translation", None),
            ("GET", f"/calendar/events/{ev_a['id']}", None),
            ("PATCH", f"/calendar/events/{ev_a['id']}", {"title": "Hacked"}),
            ("DELETE", f"/calendar/events/{ev_a['id']}", None),
            ("GET", f"/meetings/{meeting_a_id}/suggestions", None),
            ("POST", f"/suggestions/{sugg_a['id']}/confirm", {"end_time": "11:00"}),
            ("POST", f"/suggestions/{sugg_a['id']}/reject", None),
            ("GET", f"/reminders/{rem_a['id']}", None),
            ("PATCH", f"/reminders/{rem_a['id']}", {"title": "Hacked"}),
            ("DELETE", f"/reminders/{rem_a['id']}", None),
            ("POST", f"/reminders/sync-meeting/{meeting_a_id}", None),
            ("PATCH", f"/notifications/{notif_a['id']}/read", None),
            ("GET", f"/tts/audio/{tts_rec['id']}", None),
            ("GET", f"/tts/audio/{tts_rec['id']}/file", None),
            ("DELETE", f"/tts/audio/{tts_rec['id']}", None),
            ("GET", f"/meetings/{meeting_a_id}/tts", None),
        ]
        for method, path, payload in forbidden_requests:
            with self.subTest(method=method, path=path):
                res = self.client.request(method, path, json=payload, headers=hdr_b)
                self.assertEqual(res.status_code, 403, f"Expected 403 for {method} {path}, got {res.status_code}: {res.text}")

        # User B cannot see User A's records in list/search endpoints
        b_meetings = self.client.get("/meetings", headers=hdr_b).json()["meetings"]
        self.assertEqual([m["title"] for m in b_meetings], ["User B Meeting"])
        b_users = self.client.get("/users", headers=hdr_b).json()["users"]
        self.assertEqual([u["id"] for u in b_users], [user_b["id"]])

        # Legacy/ownerless meeting (user_id IS NULL) is never exposed to arbitrary users
        orphan = meeting_repository.create_meeting("Legacy Ownerless", user_id=None, status="completed")
        self.assertEqual(
            self.client.get(f"/meetings/{orphan['id']}", headers=hdr_a).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(f"/meetings/{orphan['id']}", headers=hdr_b).status_code,
            403,
        )
        orphans = meeting_repository.list_orphan_meetings()
        self.assertEqual([o["id"] for o in orphans], [orphan["id"]])

        # Explicit admin assignment helper assigns owner safely
        assigned_count = meeting_repository.assign_orphan_meetings(user_a["id"])
        self.assertEqual(assigned_count, 1)
        self.assertEqual(
            self.client.get(f"/meetings/{orphan['id']}", headers=hdr_a).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(f"/meetings/{orphan['id']}", headers=hdr_b).status_code,
            403,
        )

    # ------------------------------------------------------------------
    # Module 2: Streaming /audio/duration & 1 GB Limit
    # ------------------------------------------------------------------

    def test_audio_duration_streams_without_buffering_and_enforces_1gb_limit(self):
        reg = self._create_verified_user("Stream", "stream@example.com")
        headers = self._auth_headers(reg["access_token"])

        # Content-Length exceeding 1 GB is rejected immediately with 413 without reading/allocating 1 GB
        oversized = self.client.post(
            "/audio/duration",
            content=b"RIFF",
            headers={
                **headers,
                "Content-Type": "audio/wav",
                "Content-Length": str(uploads.MAX_UPLOAD_BYTES + 1),
            },
        )
        self.assertEqual(oversized.status_code, 413)

        # Valid WAV uses receive_upload_async(request.stream(), expected_bytes) and cleans temp file
        observed_paths = []
        original_receive_async = uploads.receive_upload_async

        @contextmanager
        def _sync_stub():
            yield None

        async def _check_streaming_and_cleanup():
            async def _gen():
                yield b"RIFF" + b"\x00" * 10
                yield b"DATA" * 10

            captured = []
            async with original_receive_async(_gen(), 54) as tmp_path:
                captured.append(tmp_path)
                self.assertTrue(tmp_path.is_file())
                self.assertEqual(tmp_path.stat().st_size, 54)
            # Temp folder & file cleaned automatically on exit
            self.assertFalse(captured[0].exists())

            # Async stream also cleans up temp file when consumer fails
            captured_err = []
            with self.assertRaises(RuntimeError):
                async with original_receive_async(_gen(), 54) as tmp_path:
                    captured_err.append(tmp_path)
                    raise RuntimeError("Invalid WAV inside consumer")
            self.assertFalse(captured_err[0].exists())

        asyncio.run(_check_streaming_and_cleanup())

        # API route invokes request.stream() incrementally and returns 422 on invalid WAV
        bad_wav = self.client.post(
            "/audio/duration",
            content=b"NOT_A_WAV_PAYLOAD",
            headers={
                **headers,
                "Content-Type": "audio/wav",
                "Content-Length": "17",
            },
        )
        self.assertEqual(bad_wav.status_code, 422)
        _ = observed_paths

    # ------------------------------------------------------------------
    # Module 3: Long-Transcript Map-Reduce Summary & Action Extraction
    # ------------------------------------------------------------------

    def test_long_transcript_map_reduce_preserves_and_deduplicates_details(self):
        chunk_1 = "Alice (PM): Decision - ship v2 on 2026-12-20. Bob will prepare migration guide by 2026-12-15.\n"
        chunk_2 = "Carol (QA): Decision - run load tests. Alice will verify GDPR audit by 2026-12-18. Next meeting 2026-12-22 at 11:00 confirmed.\n"
        long_transcript = (chunk_1 * 220) + "\n\n" + (chunk_2 * 220)
        self.assertGreater(len(long_transcript), meeting_summary.MAX_SUMMARY_CHUNK_CHARS)

        # Summary map-reduce
        mock_summary_client = MagicMock()
        summary_responses = [
            MagicMock(choices=[MagicMock(message=MagicMock(content="Chunk 1: Ship v2 on 2026-12-20; Bob writes guide by 2026-12-15."))]),
            MagicMock(choices=[MagicMock(message=MagicMock(content="Chunk 2: Run load tests; Alice checks GDPR by 2026-12-18."))]),
            MagicMock(choices=[MagicMock(message=MagicMock(content="Chunk 3: Follow-up on 2026-12-22."))]),
            MagicMock(
                choices=[
                    MagicMock(
                        message=MagicMock(
                            content="FINAL SUMMARY:\n- Ship v2 on 2026-12-20\n- Bob writes guide by 2026-12-15\n- Alice checks GDPR by 2026-12-18"
                        )
                    )
                ]
            ),
        ]
        # Provide enough mock responses for N chunks + reduce step
        def _summary_side_effect(*_args, **_kwargs):
            if len(summary_responses) > 1:
                return summary_responses.pop(0)
            return summary_responses[0]

        mock_summary_client.chat.completions.create.side_effect = _summary_side_effect
        with patch("app.meeting_summary.get_groq_client", return_value=mock_summary_client):
            summary_res = meeting_summary.generate_meeting_summary(long_transcript)
        self.assertIn("2026-12-20", summary_res["summary"])
        self.assertGreaterEqual(mock_summary_client.chat.completions.create.call_count, 3)

        # Action extraction map-reduce merges and deduplicates across chunks
        mock_action_client = MagicMock()
        call_idx = {"n": 0}

        def _action_side_effect(*_args, **_kwargs):
            call_idx["n"] += 1
            if call_idx["n"] == 1:
                payload = (
                    '{"action_items":[{"task":"Prepare migration guide","assigned_to":"Bob","deadline":"2026-12-15","status":"pending"}],'
                    '"decisions":[{"decision":"Ship v2 on 2026-12-20"}],'
                    '"follow_up_items":[{"description":"Review metrics","follow_up_date":"2026-12-22"}],'
                    '"next_meeting":{"suggested":true,"is_confirmed":false,"date":"2026-12-22","time":null,"reason":"Tentative check"}}'
                )
            else:
                # Repeats Bob's task (duplicate) and adds Alice's task + confirmed meeting time
                payload = (
                    '{"action_items":['
                    '{"task":"Prepare migration guide","assigned_to":"Bob","deadline":"2026-12-15","status":"pending"},'
                    '{"task":"Verify GDPR audit","assigned_to":"Alice","deadline":"2026-12-18","status":"pending"}'
                    '],'
                    '"decisions":[{"decision":"Ship v2 on 2026-12-20"},{"decision":"Run load tests"}],'
                    '"follow_up_items":[{"description":"Review metrics","follow_up_date":"2026-12-22"}],'
                    '"next_meeting":{"suggested":true,"is_confirmed":true,"date":"2026-12-22","time":"11:00","reason":"Confirmed release check"}}'
                )
            return MagicMock(choices=[MagicMock(message=MagicMock(content=payload))])

        mock_action_client.chat.completions.create.side_effect = _action_side_effect
        with patch("app.action_extractor.get_groq_client", return_value=mock_action_client):
            extracted = action_extractor.extract_meeting_actions(long_transcript)

        self.assertEqual(len(extracted["action_items"]), 2)
        self.assertEqual({a["assigned_to"] for a in extracted["action_items"]}, {"Bob", "Alice"})
        self.assertEqual(len(extracted["decisions"]), 2)
        self.assertEqual(len(extracted["follow_up_items"]), 1)
        self.assertTrue(extracted["next_meeting"]["is_confirmed"])
        self.assertEqual(extracted["next_meeting"]["time"], "11:00")

    # ------------------------------------------------------------------
    # Module 4: File Cleanup on Delete & Stale Uploads
    # ------------------------------------------------------------------

    def test_meeting_delete_and_stale_upload_cleanup_preserve_other_files(self):
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.tts_dir.mkdir(parents=True, exist_ok=True)

        # Create Meeting 1 and Meeting 2 with separate upload + TTS files
        upload1 = self.upload_dir / "11111111111111111111111111111111.wav"
        upload2 = self.upload_dir / "22222222222222222222222222222222.wav"
        upload1.write_bytes(b"WAV1")
        upload2.write_bytes(b"WAV2")

        tts1 = self.tts_dir / "tts_1.mp3"
        tts2 = self.tts_dir / "tts_2.mp3"
        tts1.write_bytes(b"MP3_1")
        tts2.write_bytes(b"MP3_2")

        m1 = meeting_repository.create_meeting(
            "Meeting 1",
            status="completed",
            uploaded_file_name=upload1.name,
        )
        meeting_repository.save_summary(m1["id"], "Meeting 1 summary", "Meeting 1 summary", "en")
        meeting_repository.save_transcript(m1["id"], "Meeting 1 transcript", "Meeting 1 transcript", "en")

        m2 = meeting_repository.create_meeting(
            "Meeting 2",
            status="completed",
            uploaded_file_name=upload2.name,
        )
        meeting_repository.save_summary(m2["id"], "Meeting 2 summary", "Meeting 2 summary", "en")

        p1 = tts_service.prepare_meeting_tts_job(
            m1["id"], "summary", audio_dir=self.tts_dir
        )
        tts1 = p1["file_path"]
        tts1.write_bytes(b"MP3_1")
        t1 = p1["record"]
        p1_missing = tts_service.prepare_meeting_tts_job(
            m1["id"], "transcript", audio_dir=self.tts_dir
        )
        t1_missing = p1_missing["record"]

        p2 = tts_service.prepare_meeting_tts_job(
            m2["id"], "summary", audio_dir=self.tts_dir
        )
        tts2 = p2["file_path"]
        tts2.write_bytes(b"MP3_2")
        t2 = p2["record"]

        conn = database.get_connection()
        try:
            conn.execute(
                "UPDATE tts_audio_files SET status = 'completed', size_bytes = 5, duration_seconds = 1.0 WHERE id IN (?, ?, ?)",
                (t1["id"], t1_missing["id"], t2["id"]),
            )
            conn.commit()
        finally:
            conn.close()

        # Simulate DB error during delete -> files must NOT be removed before DB commit
        failing_conn = MagicMock()
        failing_conn.cursor.return_value.execute.side_effect = [
            MagicMock(),  # SELECT uploaded_file_name succeeds? Let's raise on DELETE
        ]
        # Clean test via sqlite connection raising on commit
        real_conn = database.get_connection()

        class _FailCommitConn:
            def __init__(self, inner):
                self._inner = inner

            def cursor(self):
                return self._inner.cursor()

            def commit(self):
                raise sqlite3.OperationalError("simulated disk lock")

            def rollback(self):
                self._inner.rollback()

            def close(self):
                self._inner.close()

        with patch("app.meeting_repository.get_connection", return_value=_FailCommitConn(real_conn)):
            with self.assertRaises(DatabaseError):
                meeting_repository.delete_meeting(m1["id"], upload_dir=self.upload_dir, tts_dir=self.tts_dir)
        self.assertTrue(upload1.is_file())
        self.assertTrue(tts1.is_file())

        # Successful delete removes m1's upload & TTS files (and tolerates missing file for 2nd record)
        meeting_repository.delete_meeting(
            m1["id"],
            upload_dir=self.upload_dir,
            tts_dir=self.tts_dir,
        )
        self.assertIsNone(meeting_repository.get_meeting_details(m1["id"]))
        self.assertFalse(upload1.exists())
        self.assertFalse(tts1.exists())
        # Meeting 2's files must be untouched
        self.assertTrue(upload2.is_file())
        self.assertTrue(tts2.is_file())

        # Stale upload cleanup removes old unlinked upload & old orphan file, preserves linked upload2 & fresh upload
        old_unlinked = self.upload_dir / "33333333333333333333333333333333.wav"
        fresh_unlinked = self.upload_dir / "44444444444444444444444444444444.wav"
        old_orphan = self.upload_dir / "orphan_old.wav"
        old_unlinked.write_bytes(b"OLD")
        fresh_unlinked.write_bytes(b"FRESH")
        old_orphan.write_bytes(b"ORPHAN")

        owner = self._create_verified_user("CleanupOwner", "cleanup@example.com")["user"]
        uploads.register_uploaded_file("22222222222222222222222222222222", owner["id"], upload2.name, "m2.wav", "h2")
        uploads.register_uploaded_file("33333333333333333333333333333333", owner["id"], old_unlinked.name, "old.wav", "h3")
        uploads.register_uploaded_file("44444444444444444444444444444444", owner["id"], fresh_unlinked.name, "fresh.wav", "h4")

        old_ts = (datetime.now(dt_timezone.utc) - timedelta(hours=48)).strftime("%Y-%m-%d %H:%M:%S")
        conn = database.get_connection()
        try:
            conn.execute(
                "UPDATE uploaded_files SET created_at = ? WHERE upload_id IN (?, ?)",
                (old_ts, "22222222222222222222222222222222", "33333333333333333333333333333333"),
            )
            conn.commit()
        finally:
            conn.close()
        old_epoch = (datetime.now(dt_timezone.utc) - timedelta(hours=48)).timestamp()
        os.utime(old_orphan, (old_epoch, old_epoch))

        stats = uploads.cleanup_stale_uploads(max_age_hours=24, upload_dir=self.upload_dir)
        self.assertGreaterEqual(stats["deleted_files"], 2)
        self.assertFalse(old_unlinked.exists())
        self.assertFalse(old_orphan.exists())
        self.assertTrue(upload2.is_file())
        self.assertTrue(fresh_unlinked.is_file())

    # ------------------------------------------------------------------
    # Module 5: Groq Client Timeout, Retries, Backoff & Redaction
    # ------------------------------------------------------------------

    def test_groq_timeout_backoff_no_retry_on_400_and_no_double_retry(self):
        with patch.dict(
            os.environ,
            {
                "GROQ_API_KEY": "gsk_fake_test_secret",
                "JWT_SECRET_KEY": "jwt-super-secret",
                "GROQ_TIMEOUT_SECONDS": "45",
                "GROQ_MAX_RETRIES": "3",
            },
        ):
            with patch("app.groq_client.Groq") as mock_groq_cls:
                groq_client.get_groq_client()
                mock_groq_cls.assert_called_once_with(
                    api_key="gsk_fake_test_secret",
                    timeout=45.0,
                    max_retries=0,
                )

            redacted = groq_client.redact_secrets(
                "Error with gsk_fake_test_secret and jwt-super-secret"
            )
            self.assertNotIn("gsk_fake_test_secret", redacted)
            self.assertNotIn("jwt-super-secret", redacted)

            # Transient 429 + 503 retry with exponential backoff, then succeed
            sleeps = []
            attempts = {"count": 0}

            def _flaky():
                attempts["count"] += 1
                if attempts["count"] == 1:
                    raise groq.RateLimitError("Rate limited", response=_make_httpx_response(429), body=None)
                if attempts["count"] == 2:
                    raise groq.InternalServerError("Server error", response=_make_httpx_response(503), body=None)
                return "recovered"

            result = groq_client.call_groq_with_retry(
                _flaky,
                max_retries=3,
                base_delay=0.25,
                sleep_fn=sleeps.append,
            )
            self.assertEqual(result, "recovered")
            self.assertEqual(attempts["count"], 3)
            self.assertEqual(sleeps, [0.25, 0.5])

            # Permanent 400 BadRequestError is NEVER retried
            perm_attempts = {"count": 0}

            def _bad_req():
                perm_attempts["count"] += 1
                raise groq.BadRequestError("Invalid parameter", response=_make_httpx_response(400), body=None)

            with self.assertRaises(groq.BadRequestError):
                groq_client.call_groq_with_retry(_bad_req, max_retries=3, sleep_fn=lambda _: None)
            self.assertEqual(perm_attempts["count"], 1)

        # Pipeline ChunkManager uses use_retry=False so chunk retries do not nest with Groq retries
        seen_use_retry = []

        def _fake_transcribe(audio_path, language=None, prompt=None, use_retry=True):
            seen_use_retry.append(use_retry)
            return {
                "text": "Hello",
                "language": "english",
                "duration_seconds": 2.0,
                "segments": [{"start": 0.0, "end": 2.0, "text": "Hello"}],
                "model": "whisper-large-v3-turbo",
            }

        with (
            patch("app.meeting_processor.transcribe_audio_file", side_effect=_fake_transcribe),
            patch(
                "app.meeting_processor.generate_meeting_summary",
                return_value={"model": "test", "summary": "Summary"},
            ),
            patch(
                "app.meeting_processor.extract_meeting_actions",
                return_value={"action_items": [], "decisions": [], "follow_up_items": [], "next_meeting": {}},
            ),
        ):
            meeting_processor.process_meeting(SAMPLE_SPEECH_WAV, target_language="en")
        self.assertTrue(len(seen_use_retry) >= 1)
        self.assertTrue(all(flag is False for flag in seen_use_retry))

    # ------------------------------------------------------------------
    # Module 6 & 7: Recovery, Singleton Scheduler, Rate Limiting & .env.example
    # ------------------------------------------------------------------

    def test_background_job_recovery_protects_active_jobs_and_singleton_scheduler(self):
        # Create 3 meetings/jobs: stale+inactive (should fail), stale+active (must stay processing), fresh+inactive (must stay processing)
        m_stale = meeting_repository.create_meeting("Stale Orphan", status="processing")
        m_active = meeting_repository.create_meeting("Active Long", status="processing")
        m_fresh = meeting_repository.create_meeting("Fresh Inflight", status="processing")
        meeting_repository.save_summary(m_stale["id"], "S1", "S1", "en")
        meeting_repository.save_summary(m_active["id"], "S2", "S2", "en")

        meeting_repository.upsert_processing_job(m_stale["id"], stage="transcribing", status="processing", total_chunks=2)
        meeting_repository.upsert_processing_job(m_active["id"], stage="transcribing", status="processing", total_chunks=2)
        meeting_repository.upsert_processing_job(m_fresh["id"], stage="transcribing", status="processing", total_chunks=2)

        old_ts = (datetime.now(dt_timezone.utc) - timedelta(seconds=900)).strftime("%Y-%m-%d %H:%M:%S")
        conn = database.get_connection()
        try:
            conn.execute(
                "UPDATE processing_jobs SET status = 'processing', updated_at = ? WHERE meeting_id IN (?, ?)",
                (old_ts, m_stale["id"], m_active["id"]),
            )
            conn.commit()
        finally:
            conn.close()

        # Also create stale vs active TTS records
        t_stale = tts_service.prepare_meeting_tts_job(
            m_stale["id"], "summary", audio_dir=self.tts_dir
        )["record"]
        t_active = tts_service.prepare_meeting_tts_job(
            m_active["id"], "summary", audio_dir=self.tts_dir
        )["record"]
        conn = database.get_connection()
        try:
            conn.execute(
                "UPDATE tts_audio_files SET updated_at = ? WHERE id IN (?, ?)",
                (old_ts, t_stale["id"], t_active["id"]),
            )
            conn.commit()
        finally:
            conn.close()

        meeting_processor._ACTIVE_MEETING_JOBS.add(m_active["id"])
        tts_service._ACTIVE_TTS_JOBS.add(t_active["id"])
        try:
            rec_jobs = meeting_processor.recover_stale_meeting_jobs(stale_after_seconds=300)
            rec_tts = tts_service.recover_stale_tts_jobs(stale_after_seconds=300)
        finally:
            meeting_processor._ACTIVE_MEETING_JOBS.discard(m_active["id"])
            tts_service._ACTIVE_TTS_JOBS.discard(t_active["id"])

        self.assertEqual(rec_jobs["count"], 1)
        self.assertEqual(rec_jobs["recovered_meeting_ids"], [m_stale["id"]])
        self.assertEqual(rec_tts["count"], 1)
        self.assertEqual(rec_tts["recovered_tts_ids"], [t_stale["id"]])
        self.assertEqual(meeting_repository.get_meeting_details(m_stale["id"])["meeting"]["status"], "failed")
        self.assertEqual(meeting_repository.get_meeting_details(m_active["id"])["meeting"]["status"], "processing")
        self.assertEqual(meeting_repository.get_meeting_details(m_fresh["id"])["meeting"]["status"], "processing")
        self.assertEqual(tts_service.get_tts_audio_metadata(t_stale["id"])["status"], "failed")
        self.assertEqual(tts_service.get_tts_audio_metadata(t_active["id"])["status"], "pending")

        # Singleton guard prevents duplicate ReminderScheduler instances
        s1 = reminder_scheduler.ReminderScheduler(poll_interval_seconds=60.0)
        s2 = reminder_scheduler.ReminderScheduler(poll_interval_seconds=60.0)
        with patch("app.reminder_scheduler.process_due_reminders", return_value={"processed": 0}):
            s1.start()
            try:
                with self.assertRaises(RuntimeError):
                    s2.start()
            finally:
                s1.stop()

    def test_rate_limiter_and_env_example(self):
        limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
        self.assertTrue(limiter.check("client-1")[0])
        self.assertTrue(limiter.check("client-1")[0])
        allowed, retry_after, remaining = limiter.check("client-1")
        self.assertFalse(allowed)
        self.assertGreaterEqual(retry_after, 1)
        self.assertEqual(remaining, 0)

        # Middleware returns 429 + Retry-After when limit exceeded
        with patch.dict(os.environ, {"RATE_LIMIT_REQUESTS": "2", "RATE_LIMIT_WINDOW_SECONDS": "60"}):
            rl_app = api_module.create_app(enable_scheduler=False, rate_limit_enabled=True)
            rl_client = TestClient(rl_app, raise_server_exceptions=False)
            self.assertEqual(rl_client.get("/languages").status_code, 200)
            self.assertEqual(rl_client.get("/languages").status_code, 200)
            blocked = rl_client.get("/languages")
            self.assertEqual(blocked.status_code, 429)
            self.assertIn("retry-after", {k.lower() for k in blocked.headers.keys()})

        # Verify backend/.env.example exists with placeholders and zero live secrets
        env_example = (BACKEND_DIR / ".env.example").read_text(encoding="utf-8")
        for key in ("GROQ_API_KEY", "JWT_SECRET_KEY", "CORS_ORIGINS", "RATE_LIMIT_REQUESTS"):
            self.assertIn(key, env_example)
        self.assertNotIn("gsk_", env_example)


if __name__ == "__main__":
    unittest.main()
