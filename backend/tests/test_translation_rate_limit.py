from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import groq
import httpx

from app import api as api_module
from app import (
    database,
    groq_client,
    init_db,
    meeting_repository,
    multilingual_service,
    translation,
    uploads,
    user_repository,
)
from app.auth import create_access_token
from app.translation import TranslationError


def _make_groq_rate_limit_error(message="Rate limit reached", headers=None):
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    response = httpx.Response(
        status_code=429,
        request=request,
        headers=headers or {},
    )
    return groq.RateLimitError(
        message=message,
        response=response,
        body={"error": {"message": message, "type": "tokens"}},
    )


def _make_groq_status_error(exc_cls, status_code, message):
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    response = httpx.Response(status_code=status_code, request=request)
    return exc_cls(
        message=message,
        response=response,
        body={"error": {"message": message}},
    )


def _mock_completion(text):
    choice = MagicMock()
    choice.message.content = text
    usage = MagicMock()
    usage.total_tokens = max(1, len(text) // 3)
    return MagicMock(choices=[choice], usage=usage)


class TranslationRateLimitTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)
        self.db_path = self.temp_path / "test_translation_rate_limit.db"
        self.upload_dir = self.temp_path / "uploads"

        self.db_patch = patch.object(database, "DATABASE_PATH", self.db_path)
        self.upload_dir_patch = patch.object(uploads, "UPLOAD_DIR", self.upload_dir)
        self.api_upload_dir_patch = patch.object(api_module, "UPLOAD_DIR", self.upload_dir)

        self.db_patch.start()
        self.upload_dir_patch.start()
        self.api_upload_dir_patch.start()

        init_db.create_tables()
        groq_client.get_tpm_pacer().reset()
        with multilingual_service._PROGRESS_LOCK:
            multilingual_service._TRANSLATION_PROGRESS.clear()

        self.client = TestClient(
            api_module.create_app(enable_scheduler=False),
            raise_server_exceptions=False,
        )

    def tearDown(self):
        groq_client.get_tpm_pacer().reset()
        with multilingual_service._PROGRESS_LOCK:
            multilingual_service._TRANSLATION_PROGRESS.clear()
        self.api_upload_dir_patch.stop()
        self.upload_dir_patch.stop()
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def _auth_headers(self, user):
        token, _ = create_access_token(user["id"], user["email"])
        return {"Authorization": f"Bearer {token}"}

    def _create_sample_meeting(self, user_id, transcript_text=None):
        meeting = meeting_repository.create_meeting(
            "Architecture Sync",
            user_id=user_id,
            status="completed",
        )
        transcript = transcript_text or (
            "Keerthi: Finalize the FastAPI deployment by 2026-12-20.\n\n"
            "Arjun: Ensure SQLite backups run daily at 09:00 UTC.\n\n"
            "Keerthi: Review the Groq translation metrics with the platform team."
        )
        summary = (
            "1. MEETING SUMMARY\n"
            "Keerthi and Arjun aligned on the FastAPI deployment and SQLite backup schedule.\n\n"
            "2. KEY DISCUSSION POINTS\n"
            "- FastAPI rollout target is 2026-12-20.\n\n"
            "3. DECISIONS MADE\n"
            "- Keep openai/gpt-oss-120b for translation.\n"
        )
        meeting_repository.save_complete_meeting(
            meeting["id"],
            {
                "original_transcript": transcript,
                "translated_transcript": transcript,
                "original_summary": summary,
                "translated_summary": summary,
                "original_actions": {
                    "action_items": [
                        {
                            "task": "Deploy FastAPI service",
                            "assigned_to": "Keerthi",
                            "deadline": "2026-12-20",
                            "status": "pending",
                        }
                    ],
                    "decisions": [{"decision": "Keep openai/gpt-oss-120b for translation"}],
                    "follow_up_items": [
                        {
                            "description": "Verify backup alerts",
                            "follow_up_date": "2026-12-22",
                        }
                    ],
                },
            },
            "en",
        )
        return meeting, transcript, summary

    def test_short_transcript_single_request_and_languages(self):
        mock_client = MagicMock()

        def fake_create(**kwargs):
            self.assertEqual(kwargs["model"], "openai/gpt-oss-120b")
            user_content = kwargs["messages"][1]["content"]
            if "Hindi" in user_content:
                return _mock_completion("कीर्ति: 2026-12-20 तक परिनियोजन पूरा करें।")
            if "Telugu" in user_content:
                return _mock_completion("కీర్తి: 2026-12-20 నాటికి డిప్లాయ్ చేయండి.")
            if "Tamil" in user_content:
                return _mock_completion("கீர்த்தி: 2026-12-20க்குள் முடிக்கவும்.")
            return _mock_completion("Keerthi: Complete deployment by 2026-12-20.")

        mock_client.chat.completions.create.side_effect = fake_create

        with patch("app.translation.get_groq_client", return_value=mock_client):
            for code in ("hi", "te", "ta", "en"):
                res = translation.translate_text(
                    "Keerthi: Complete deployment by 2026-12-20.",
                    code,
                )
                self.assertFalse(res["cached"])
                self.assertEqual(res["language_code"], code)
                self.assertIn("2026-12-20", res["translated_text"])

        self.assertEqual(mock_client.chat.completions.create.call_count, 4)
        self.assertGreater(
            translation.estimate_tokens("कीर्ति: यह एक लंबा हिंदी पाठ है।"),
            translation.estimate_tokens("Keerthi: short English text."),
        )

    def test_long_transcript_chunking_preserves_order_and_boundaries(self):
        paragraphs = [
            f"Paragraph {idx}: Priya must deliver FastAPI compliance report {idx} with stakeholders by 2026-12-{(idx % 20) + 1:02d}."
            for idx in range(1, 95)
        ]
        long_text = "\n\n".join(paragraphs)

        chunks_hi = translation._split_text_for_translation(long_text, target_language="hi")
        chunks_es = translation._split_text_for_translation(long_text, target_language="es")
        self.assertGreater(len(chunks_hi), 2)
        self.assertLessEqual(len(chunks_es), len(chunks_hi))
        for chunk in chunks_hi:
            self.assertLessEqual(len(chunk), translation.DEFAULT_MAX_CHUNK_CHARS)
            self.assertLessEqual(
                translation.estimate_tokens(chunk),
                translation.DEFAULT_MAX_CHUNK_TOKENS,
            )
            self.assertEqual(chunk, chunk.strip())

        mock_client = MagicMock()
        received_prompts = []

        def fake_create(**kwargs):
            text_part = kwargs["messages"][1]["content"].split("CONTENT:\n", 1)[1]
            received_prompts.append(text_part)
            return _mock_completion(f"[HI] {text_part}")

        mock_client.chat.completions.create.side_effect = fake_create

        with (
            patch("app.translation.get_groq_client", return_value=mock_client),
            patch("app.groq_client.time.sleep", return_value=None),
        ):
            result = translation.translate_text(long_text, "hi")

        self.assertEqual(len(received_prompts), len(chunks_hi))
        reconstructed = result["translated_text"]
        positions = [reconstructed.index(f"Paragraph {idx}:") for idx in range(1, 95)]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("Priya", reconstructed)
        self.assertIn("2026-12-01", reconstructed)

    def test_rate_limit_retry_after_and_no_retry_on_client_errors(self):
        err_with_header = _make_groq_rate_limit_error(
            "Rate limit reached",
            headers={"Retry-After": "12.5"},
        )
        self.assertEqual(groq_client.extract_retry_after_seconds(err_with_header), 12.5)

        err_with_reset_header = _make_groq_rate_limit_error(
            "TPM limit exceeded",
            headers={"x-ratelimit-reset-tokens": "1m5s"},
        )
        self.assertEqual(groq_client.extract_retry_after_seconds(err_with_reset_header), 65.0)

        err_with_body_hint = _make_groq_rate_limit_error(
            "Rate limit reached for model `openai/gpt-oss-120b` on tokens per minute (TPM): "
            "Limit 8000, Used 4717, Requested 3349. Please try again in 24.5s."
        )
        self.assertEqual(groq_client.extract_retry_after_seconds(err_with_body_hint), 24.5)

        # Retry succeeds after two 429s and honors bounded wait + jitter
        sleeps = []
        attempts = {"count": 0}

        def flaky_op():
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise err_with_header
            if attempts["count"] == 2:
                raise err_with_body_hint
            return "recovered"

        result = groq_client.call_groq_with_retry(
            flaky_op,
            max_retries=4,
            jitter_fn=lambda: 0.25,
            sleep_fn=sleeps.append,
        )
        self.assertEqual(result, "recovered")
        self.assertEqual(attempts["count"], 3)
        self.assertEqual(len(sleeps), 2)
        self.assertAlmostEqual(sleeps[0], 12.75)
        self.assertAlmostEqual(sleeps[1], 24.75)

        # Non-transient 401 and 400 errors must NOT be retried
        for exc_cls, code in (
            (groq.AuthenticationError, 401),
            (groq.BadRequestError, 400),
        ):
            bad_attempts = {"count": 0}
            bad_sleeps = []

            def fail_immediately():
                bad_attempts["count"] += 1
                raise _make_groq_status_error(exc_cls, code, "Client error")

            with self.assertRaises(exc_cls):
                groq_client.call_groq_with_retry(
                    fail_immediately,
                    max_retries=4,
                    sleep_fn=bad_sleeps.append,
                )
            self.assertEqual(bad_attempts["count"], 1)
            self.assertEqual(bad_sleeps, [])

    def test_sliding_tpm_pacer_waits_when_budget_exceeded(self):
        pacer = groq_client.SlidingTpmPacer(window_seconds=60.0)
        now = {"t": 100.0}
        waits = []

        def fake_clock():
            return now["t"]

        def fake_sleep(seconds):
            waits.append(seconds)
            now["t"] += seconds

        with (
            patch.object(groq_client, "get_groq_tpm_limit", return_value=1000),
            patch.object(groq_client.time, "monotonic", side_effect=fake_clock),
        ):
            pacer.wait_if_needed("openai/gpt-oss-120b", 600, sleep_fn=fake_sleep)
            pacer.record_usage("openai/gpt-oss-120b", 600)
            # Second 600-token request overflows 1000 TPM and should wait until the first expires
            pacer.wait_if_needed("openai/gpt-oss-120b", 600, sleep_fn=fake_sleep)

        self.assertGreaterEqual(len(waits), 1)
        self.assertAlmostEqual(waits[0], 60.05, places=2)

    def test_partial_failure_caches_completed_chunks_and_resumes(self):
        long_paragraphs = [
            f"Section {idx}: Team reviewed annual infrastructure budget {idx}00 and milestone deadline 2026-12-{(idx % 20) + 1:02d}."
            for idx in range(1, 95)
        ]
        long_text = "\n\n".join(long_paragraphs)
        chunks = translation._split_text_for_translation(long_text, target_language="te")
        self.assertGreaterEqual(len(chunks), 3)

        # Fail on chunk 2 during first run, succeed on resume
        rate_err = _make_groq_rate_limit_error(
            "Rate limit exceeded. Please try again in 0.1s."
        )
        requested_chunks_run1 = []

        def run1_create(**kwargs):
            text_part = kwargs["messages"][1]["content"].split("CONTENT:\n", 1)[1]
            requested_chunks_run1.append(text_part)
            if len(requested_chunks_run1) == 1:
                return _mock_completion(f"[TE] {text_part}")
            raise rate_err

        mock_client_1 = MagicMock()
        mock_client_1.chat.completions.create.side_effect = run1_create

        with (
            patch("app.translation.get_groq_client", return_value=mock_client_1),
            patch("app.translation.get_translation_max_concurrency", return_value=1),
            patch("app.groq_client.time.sleep", return_value=None),
            patch.object(groq_client, "get_groq_rate_limit_max_retries", return_value=0),
        ):
            with self.assertRaises(TranslationError) as ctx:
                translation.translate_text(long_text, "te", use_cache=True)

        self.assertTrue(ctx.exception.rate_limited)
        self.assertEqual(ctx.exception.completed_chunks, 1)
        self.assertEqual(ctx.exception.total_chunks, len(chunks))
        self.assertEqual(ctx.exception.failed_chunk, 2)

        # Second run should reuse cached chunk 1 and only call Groq for chunks 2..N
        requested_chunks_run2 = []

        def run2_create(**kwargs):
            text_part = kwargs["messages"][1]["content"].split("CONTENT:\n", 1)[1]
            requested_chunks_run2.append(text_part)
            return _mock_completion(f"[TE] {text_part}")

        mock_client_2 = MagicMock()
        mock_client_2.chat.completions.create.side_effect = run2_create

        with (
            patch("app.translation.get_groq_client", return_value=mock_client_2),
            patch("app.groq_client.time.sleep", return_value=None),
        ):
            resumed = translation.translate_text(long_text, "te", use_cache=True)

        self.assertEqual(len(requested_chunks_run2), len(chunks) - 1)
        self.assertNotIn(chunks[0], requested_chunks_run2)
        self.assertIn("[TE] Section 1:", resumed["translated_text"])

        # force_refresh=True bypasses all chunk caches
        requested_chunks_force = []

        def run3_create(**kwargs):
            text_part = kwargs["messages"][1]["content"].split("CONTENT:\n", 1)[1]
            requested_chunks_force.append(text_part)
            return _mock_completion(f"[TE-FRESH] {text_part}")

        mock_client_3 = MagicMock()
        mock_client_3.chat.completions.create.side_effect = run3_create

        with (
            patch("app.translation.get_groq_client", return_value=mock_client_3),
            patch("app.groq_client.time.sleep", return_value=None),
        ):
            forced = translation.translate_text(long_text, "te", use_cache=False)

        self.assertEqual(len(requested_chunks_force), len(chunks))
        self.assertFalse(forced["cached"])
        self.assertIn("[TE-FRESH]", forced["translated_text"])

    def test_meeting_progress_api_retry_and_ownership(self):
        import json as _json
        import time as _time

        owner = user_repository.create_user("Keerthi", "keerthi@example.com", "en")
        other = user_repository.create_user("Other", "other@example.com", "en")
        meeting, orig_transcript, orig_summary = self._create_sample_meeting(owner["id"])

        mock_client = MagicMock()

        def fake_progress_create(**kwargs):
            user_prompt = kwargs["messages"][1]["content"]
            if "ITEMS:\n" in user_prompt:
                arr = _json.loads(user_prompt.split("ITEMS:\n", 1)[1])
                return _mock_completion(
                    _json.dumps([{"i": item["i"], "t": f"[TR] {item['t']}"} for item in arr], ensure_ascii=False)
                )
            return _mock_completion(f"[TR] {user_prompt.split('CONTENT:\n', 1)[1]}")

        mock_client.chat.completions.create.side_effect = fake_progress_create

        # Idle status before any translation starts includes proper language_name
        idle_res = self.client.get(
            f"/meetings/{meeting['id']}/translate/progress",
            params={"language": "hi"},
            headers=self._auth_headers(owner),
        )
        self.assertEqual(idle_res.status_code, 200, idle_res.text)
        self.assertEqual(idle_res.json()["status"], "idle")
        self.assertEqual(idle_res.json()["language_name"], "Hindi")

        # Real /translate/start + /translate/progress lifecycle for Hindi, Telugu, and Tamil
        expected_languages = (
            ("hi", "Hindi"),
            ("te", "Telugu"),
            ("ta", "Tamil"),
        )
        with (
            patch("app.translation.get_groq_client", return_value=mock_client),
            patch("app.groq_client.time.sleep", return_value=None),
            patch.object(groq_client, "get_groq_tpm_limit", return_value=100000),
        ):
            for lang_code, lang_name in expected_languages:
                start_res = self.client.post(
                    f"/meetings/{meeting['id']}/translate/start",
                    json={"target_language": lang_code},
                    headers=self._auth_headers(owner),
                )
                self.assertEqual(start_res.status_code, 200, start_res.text)
                start_body = start_res.json()
                self.assertIn(start_body["status"], ("started", "in_progress", "completed"))
                self.assertEqual(start_body["language_code"], lang_code)
                self.assertEqual(start_body["language_name"], lang_name)

                final_body = None
                for _ in range(50):
                    prog_res = self.client.get(
                        f"/meetings/{meeting['id']}/translate/progress",
                        params={"language": lang_code},
                        headers=self._auth_headers(owner),
                    )
                    self.assertEqual(prog_res.status_code, 200, prog_res.text)
                    final_body = prog_res.json()
                    self.assertEqual(final_body["language_name"], lang_name)
                    if final_body["status"] == "completed":
                        break
                    _time.sleep(0.02)

                self.assertIsNotNone(final_body)
                self.assertEqual(final_body["status"], "completed")
                self.assertEqual(final_body["percent"], 100.0)
                self.assertEqual(final_body["completed_chunks"], final_body["total_chunks"])

            # Explicit synchronous /translate with retry_failed=True also works cleanly
            sync_res = self.client.post(
                f"/meetings/{meeting['id']}/translate",
                json={"target_language": "hi", "retry_failed": True},
                headers=self._auth_headers(owner),
            )
            self.assertEqual(sync_res.status_code, 200, sync_res.text)
            self.assertEqual(sync_res.json()["language_name"], "Hindi")

        # Original meeting transcript and summary remain intact
        stored = meeting_repository.get_meeting_details(meeting["id"])
        self.assertEqual(stored["transcript"]["original_transcript"], orig_transcript)
        self.assertEqual(stored["summary"]["original_summary"], orig_summary)

        # Cross-user access denied
        forbidden_start = self.client.post(
            f"/meetings/{meeting['id']}/translate/start",
            json={"target_language": "hi"},
            headers=self._auth_headers(other),
        )
        self.assertEqual(forbidden_start.status_code, 403)

        forbidden_progress = self.client.get(
            f"/meetings/{meeting['id']}/translate/progress",
            params={"language": "hi"},
            headers=self._auth_headers(other),
        )
        self.assertEqual(forbidden_progress.status_code, 403)

    def test_malayalam_short_medium_long_and_batched_meeting_speedup(self):
        import json as _json
        import time as _time

        user = user_repository.create_user("Meera", "meera@example.com", "ml")
        meeting = meeting_repository.create_meeting(
            "Quarterly Roadmap Sync",
            user_id=user["id"],
            status="completed",
        )
        # Simulate realistic normal meeting: ~2,400 char transcript + ~3,000 char summary
        # + 9 key points + 10 action items + 4 decisions + 3 follow-ups (= 33 old requests)
        transcript_paras = [
            f"Speaker {i}: Meera and Arjun reviewed Q{(i % 4) + 1} milestone targets, vendor SLA commits, and release dates ending 2026-12-{(i % 20) + 1:02d}."
            for i in range(1, 17)
        ]
        orig_transcript = "\n\n".join(transcript_paras)
        kp_lines = "\n".join(
            f"- Key point {i}: FastAPI latency reduced by {i * 5}% with Meera leading."
            for i in range(1, 10)
        )
        orig_summary = (
            "1. MEETING SUMMARY\n"
            + ("Meera and Arjun finalized the architecture, SLA metrics, and customer rollout plan across Q4 targets. " * 20)
            + "\n\n2. KEY DISCUSSION POINTS\n"
            + kp_lines
            + "\n\n3. DECISIONS MADE\n"
            "- Retain openai/gpt-oss-120b for translation.\n"
        )
        action_items = [
            {
                "task": f"Deliver compliance artifact {i} with Meera",
                "assigned_to": "Meera" if i % 2 else "Arjun",
                "deadline": f"2026-12-{10 + i:02d}",
                "status": "pending",
            }
            for i in range(1, 11)
        ]
        decisions = [
            {"decision": f"Approve rollout phase {i} with SLA signoff"}
            for i in range(1, 5)
        ]
        follow_ups = [
            {
                "description": f"Follow up on customer onboarding batch {i}",
                "follow_up_date": f"2026-12-{20 + i:02d}",
            }
            for i in range(1, 4)
        ]
        meeting_repository.save_complete_meeting(
            meeting["id"],
            {
                "original_transcript": orig_transcript,
                "translated_transcript": orig_transcript,
                "original_summary": orig_summary,
                "translated_summary": orig_summary,
                "original_actions": {
                    "action_items": action_items,
                    "decisions": decisions,
                    "follow_up_items": follow_ups,
                },
            },
            "en",
        )

        # Verify old chunk count (~30+) vs optimized batched chunk count (~3-4)
        details = meeting_repository.get_meeting_details(meeting["id"])
        payload = multilingual_service._build_original_payload(details)
        est_optimized_chunks = multilingual_service._estimate_meeting_translation_chunks(
            details, "ml", payload, True
        )
        self.assertLessEqual(est_optimized_chunks, 6)

        mock_client = MagicMock()
        api_calls = {"count": 0}

        def fake_create(**kwargs):
            api_calls["count"] += 1
            _time.sleep(0.015)
            user_prompt = kwargs["messages"][1]["content"]
            if "ITEMS:\n" in user_prompt:
                raw_json = user_prompt.split("ITEMS:\n", 1)[1]
                arr = _json.loads(raw_json)
                resp = [{"i": item["i"], "t": f"[ML] {item['t']}"} for item in arr]
                return _mock_completion(_json.dumps(resp, ensure_ascii=False))
            text_part = user_prompt.split("CONTENT:\n", 1)[1]
            return _mock_completion(f"[ML] {text_part}")

        mock_client.chat.completions.create.side_effect = fake_create

        with (
            patch("app.translation.get_groq_client", return_value=mock_client),
            patch("app.groq_client.time.sleep", return_value=None),
            patch.object(groq_client, "get_groq_tpm_limit", return_value=100000),
        ):
            # Test short, medium, and long Malayalam transcripts preserve content and order
            for label, sample in (
                ("short", "Meera: Ship release by 2026-12-20."),
                ("medium", "\n\n".join(transcript_paras[:8])),
                ("long", "\n\n".join(transcript_paras * 4)),
            ):
                tr = translation.translate_text(sample, "ml")
                self.assertIn("[ML]", tr["translated_text"], label)
                self.assertIn("2026-12-20" if label == "short" else "Meera", tr["translated_text"])

            api_calls["count"] = 0
            res = self.client.post(
                f"/meetings/{meeting['id']}/translate",
                json={"target_language": "ml"},
                headers=self._auth_headers(user),
            )
            self.assertEqual(res.status_code, 200, res.text)
            calls_after_translate = api_calls["count"]
            # Reduced from ~30+ sequential calls down to <= 6 calls!
            self.assertLessEqual(calls_after_translate, 6)

            body = res.json()
            self.assertEqual(body["language_code"], "ml")
            self.assertEqual(body["language_name"], "Malayalam")
            self.assertEqual(len(body["translated"]["key_points"]), 9)
            self.assertEqual(len(body["translated"]["action_items"]), 10)
            self.assertEqual(len(body["translated"]["decisions"]), 4)
            self.assertEqual(len(body["translated"]["follow_ups"]), 3)
            self.assertEqual(body["translated"]["action_items"][0]["assigned_to"], "Meera")
            self.assertEqual(body["translated"]["action_items"][0]["deadline"], "2026-12-11")
            self.assertTrue(body["translated"]["action_items"][0]["task"].startswith("[ML] "))

            prog = self.client.get(
                f"/meetings/{meeting['id']}/translate/progress",
                params={"language": "ml"},
                headers=self._auth_headers(user),
            )
            self.assertEqual(prog.status_code, 200)
            self.assertEqual(prog.json()["status"], "completed")
            self.assertEqual(prog.json()["estimated_remaining_seconds"], 0.0)

            # Cached second request triggers 0 new Groq API calls
            cached_res = self.client.get(
                f"/meetings/{meeting['id']}/translation",
                params={"language": "ml"},
                headers=self._auth_headers(user),
            )
            self.assertEqual(cached_res.status_code, 200)
            self.assertTrue(cached_res.json()["cached"])
            self.assertEqual(api_calls["count"], calls_after_translate)

    def test_tpm_reservation_refund_and_cooldown_sharing(self):
        pacer = groq_client.SlidingTpmPacer(window_seconds=60.0)
        now = {"t": 200.0}
        waits = []

        def fake_clock():
            return now["t"]

        def fake_sleep(seconds):
            waits.append(seconds)
            now["t"] += seconds

        with (
            patch.object(groq_client, "get_groq_tpm_limit", return_value=1000),
            patch.object(groq_client.time, "monotonic", side_effect=fake_clock),
        ):
            r1 = pacer.wait_and_reserve("openai/gpt-oss-120b", 800, sleep_fn=fake_sleep)
            self.assertIsNotNone(r1)
            # Refund actual usage (300 instead of 800), leaving 700 tokens free immediately!
            pacer.commit_reservation(r1, "openai/gpt-oss-120b", actual_tokens=300)
            r2 = pacer.wait_and_reserve("openai/gpt-oss-120b", 600, sleep_fn=fake_sleep)
            self.assertIsNotNone(r2)
            self.assertEqual(waits, [])

            # Shared cooldown pauses next worker until cooldown elapses
            pacer.note_rate_limit("openai/gpt-oss-120b", 5.0)
            pacer.release_reservation(r2, "openai/gpt-oss-120b")
            r3 = pacer.wait_and_reserve("openai/gpt-oss-120b", 200, sleep_fn=fake_sleep)
            self.assertIsNotNone(r3)
            self.assertTrue(any(w >= 4.9 for w in waits))

    def test_batch_translation_fallback_on_partial_json(self):
        import json as _json

        mock_client = MagicMock()
        responses = [
            # Intentionally omit index 1 to trigger single-item fallback recovery
            _mock_completion(_json.dumps([{"i": 0, "t": "[ML] First task"}])),
            _mock_completion("[ML] Second task"),
        ]
        mock_client.chat.completions.create.side_effect = responses

        with (
            patch("app.translation.get_groq_client", return_value=mock_client),
            patch("app.groq_client.time.sleep", return_value=None),
        ):
            translated = translation.translate_text_batch(
                ["First task", "Second task", ""],
                "ml",
            )

        self.assertEqual(translated, ["[ML] First task", "[ML] Second task", ""])
        self.assertEqual(mock_client.chat.completions.create.call_count, 2)
