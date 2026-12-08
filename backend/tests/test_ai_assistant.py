import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import groq
import httpx

from app import api as api_module
from app import assistant_service, auth, database, init_db, meeting_repository, user_repository
from app.groq_client import get_tpm_pacer


class AiAssistantTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_assistant.db"
        self.db_patch = patch.object(database, "DATABASE_PATH", self.db_path)
        self.env_patch = patch.dict(
            os.environ,
            {
                "JWT_SECRET_KEY": "assistant-test-secret-key-at-least-32-bytes",
                "GROQ_API_KEY": "gsk_super_secret_assistant_key_12345",
            },
            clear=False,
        )
        self.db_patch.start()
        self.env_patch.start()
        get_tpm_pacer().reset()

        init_db.create_tables()
        self.client = TestClient(
            api_module.create_app(enable_scheduler=False, rate_limit_enabled=False),
            raise_server_exceptions=False,
        )

        # User A
        self.user_a = user_repository.create_user(
            name="Keerthi Sharma",
            email="keerthi@example.com",
            preferred_language="en",
            password_hash=auth.hash_password("StrongPass123!"),
        )
        self.token_a, _ = auth.create_access_token(self.user_a["id"], self.user_a["email"])
        self.headers_a = {"Authorization": f"Bearer {self.token_a}"}

        # User B
        self.user_b = user_repository.create_user(
            name="Arjun Verma",
            email="arjun@example.com",
            preferred_language="en",
            password_hash=auth.hash_password("ArjunPass123!"),
        )
        self.token_b, _ = auth.create_access_token(self.user_b["id"], self.user_b["email"])
        self.headers_b = {"Authorization": f"Bearer {self.token_b}"}

        # Seed User A Meeting 1 (January meeting with budget & decisions)
        m1 = meeting_repository.create_meeting(
            "January Q1 Planning & Budget Review",
            user_id=self.user_a["id"],
            meeting_date="2026-01-15 10:00:00",
            status="completed",
        )
        self.meeting_a1_id = m1["id"]
        meeting_repository.save_complete_meeting(
            self.meeting_a1_id,
            {
                "original_transcript": (
                    "We reviewed the Q1 infrastructure budget and agreed to cap cloud spend at $12,000 per month. "
                    "Keerthi Sharma will prepare the vendor cost comparison by 2026-01-25."
                ),
                "translated_transcript": "cloud cap",
                "original_summary": "Reviewed Q1 budget and capped cloud spend at $12,000 monthly.",
                "translated_summary": "budget summary",
                "original_actions": {
                    "action_items": [
                        {
                            "task": "Prepare vendor cost comparison",
                            "assigned_to": "Keerthi Sharma",
                            "deadline": "2026-01-25",
                            "status": "pending",
                        }
                    ],
                    "decisions": [{"decision": "Cap Q1 cloud spend at $12,000 per month"}],
                    "follow_up_items": [
                        {
                            "description": "Schedule finance sign-off session",
                            "follow_up_date": "2026-01-28",
                        }
                    ],
                },
                "translated_actions": {},
            },
            "en",
        )

        # Seed User A Meeting 2 (Long transcript + dashboard deadline + AI suggestion + Telugu translation)
        m2 = meeting_repository.create_meeting(
            "Project Planning Meeting",
            user_id=self.user_a["id"],
            meeting_date="2026-02-10 14:30:00",
            status="completed",
        )
        self.meeting_a2_id = m2["id"]
        long_filler = "General architecture discussion on microservices latency and caching strategies. " * 900
        long_transcript = (
            f"{long_filler} "
            "Critical agreement: complete the analytics dashboard before 2026-02-20 ahead of the client review. "
            f"{long_filler}"
        )
        meeting_repository.save_complete_meeting(
            self.meeting_a2_id,
            {
                "original_transcript": long_transcript,
                "translated_transcript": "",
                "original_summary": "Aligned on analytics dashboard deadline (2026-02-20) and QA sign-off.",
                "translated_summary": "",
                "original_actions": {
                    "action_items": [
                        {
                            "task": "Complete analytics dashboard frontend",
                            "assigned_to": "Priya Nair",
                            "deadline": "2026-02-20",
                            "status": "in progress",
                        }
                    ],
                    "decisions": [{"decision": "Freeze dashboard scope until 2026-02-20 review"}],
                    "follow_up_items": [
                        {
                            "description": "Run pre-release load test",
                            "follow_up_date": "2026-02-18",
                        }
                    ],
                },
                "translated_actions": {},
            },
            "en",
        )
        conn = database.get_connection()
        try:
            conn.execute(
                """
                INSERT INTO meeting_suggestions (
                    meeting_id, user_id, title, suggested_date, suggested_time,
                    reason, is_confirmed_in_transcript, approval_status
                )
                VALUES (?, ?, ?, ?, ?, ?, 0, 'pending')
                """,
                (
                    self.meeting_a2_id,
                    self.user_a["id"],
                    "Optional QA Retrospective",
                    "2026-02-24",
                    "11:00",
                    "AI-suggested post-release retro",
                ),
            )
            conn.execute(
                """
                INSERT INTO meeting_translations (
                    meeting_id, language_code, translated_transcript, translated_summary,
                    translated_key_points_json, translated_action_items_json,
                    translated_decisions_json, translated_follow_ups_json, source_hash
                )
                VALUES (?, 'te', ?, ?, '[]', '[]', '[]', '[]', 'hash123')
                """,
                (
                    self.meeting_a2_id,
                    "విశ్లేషణ డాష్‌బోర్డ్ గడువు 2026-02-20.",
                    "విశ్లేషణ డాష్‌బోర్డ్ గడువు ఫిబ్రవరి 20.",
                ),
            )
            conn.commit()
        finally:
            conn.close()

        # Seed User B confidential meeting (must NEVER leak to User A)
        mb = meeting_repository.create_meeting(
            "Confidential Project Orion Acquisition",
            user_id=self.user_b["id"],
            meeting_date="2026-02-12 09:00:00",
            status="completed",
        )
        self.meeting_b_id = mb["id"]
        meeting_repository.save_complete_meeting(
            self.meeting_b_id,
            {
                "original_transcript": "Project Orion secret merger valuation is $99M approved by Arjun.",
                "translated_transcript": "",
                "original_summary": "Confidential Project Orion valuation briefing.",
                "translated_summary": "",
                "original_actions": {
                    "action_items": [
                        {
                            "task": "Sign Project Orion NDA",
                            "assigned_to": "Arjun Verma",
                            "deadline": "2026-02-15",
                            "status": "pending",
                        }
                    ],
                    "decisions": [{"decision": "Proceed with Project Orion acquisition"}],
                    "follow_up_items": [],
                },
                "translated_actions": {},
            },
            "en",
        )

    def tearDown(self):
        assistant_service.clear_conversation_history(self.user_a["id"])
        assistant_service.clear_conversation_history(self.user_b["id"])
        get_tpm_pacer().reset()
        self.env_patch.stop()
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def _mock_groq_client(self, reply_text="Grounded answer from meetings.", captured_messages=None):
        mock_client = MagicMock()

        def _create(**kwargs):
            if captured_messages is not None:
                captured_messages.append(kwargs)
            resp = MagicMock()
            msg = MagicMock()
            msg.content = reply_text
            choice = MagicMock()
            choice.message = msg
            resp.choices = [choice]
            usage = MagicMock()
            usage.total_tokens = 420
            resp.usage = usage
            return resp

        mock_client.chat.completions.create.side_effect = _create
        return mock_client

    def test_authentication_and_input_validation(self):
        self.assertEqual(
            self.client.post("/assistant/chat", json={"message": "Summarize my meetings"}).status_code,
            401,
        )
        self.assertEqual(
            self.client.delete("/assistant/conversations/conv-1").status_code,
            401,
        )

        # Whitespace-only or empty question rejected cleanly
        self.assertEqual(
            self.client.post("/assistant/chat", json={"message": ""}, headers=self.headers_a).status_code,
            422,
        )
        self.assertEqual(
            self.client.post("/assistant/chat", json={"message": "   "}, headers=self.headers_a).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/assistant/chat",
                json={"message": "x" * 2001},
                headers=self.headers_a,
            ).status_code,
            422,
        )

    def test_user_isolation_prevents_accessing_other_users_meetings(self):
        captured = []
        mock_client = self._mock_groq_client("Should not even reach Groq for missing topic", captured)

        with patch("app.assistant_service.get_groq_client", return_value=mock_client):
            res = self.client.post(
                "/assistant/chat",
                json={"message": "What was decided about Project Orion merger valuation?"},
                headers=self.headers_a,
            )

        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertIn("couldn't find this information in your stored meetings", body["answer"].lower())
        self.assertEqual(body["sources"], [])
        self.assertEqual(len(captured), 0)

        # Now User B asks the exact same question and receives their own confidential data
        captured_b = []
        mock_b = self._mock_groq_client(
            "Arjun Verma must sign the Project Orion NDA by 2026-02-15.",
            captured_b,
        )
        with patch("app.assistant_service.get_groq_client", return_value=mock_b):
            res_b = self.client.post(
                "/assistant/chat",
                json={"message": "What was decided about Project Orion?"},
                headers=self.headers_b,
            )
        self.assertEqual(res_b.status_code, 200)
        self.assertEqual(len(captured_b), 1)
        source_ids = {s["meeting_id"] for s in res_b.json()["sources"]}
        self.assertEqual(source_ids, {self.meeting_b_id})

    def test_summary_decision_month_action_and_long_transcript_rag(self):
        # 1. Month + decision retrieval (January meeting)
        captured_jan = []
        mock_jan = self._mock_groq_client(
            "Confirmed decision: Cap Q1 cloud spend at $12,000 per month.",
            captured_jan,
        )
        with patch("app.assistant_service.get_groq_client", return_value=mock_jan):
            res_jan = self.client.post(
                "/assistant/chat",
                json={"message": "What decisions were made in my January meeting?"},
                headers=self.headers_a,
            )
        self.assertEqual(res_jan.status_code, 200, res_jan.text)
        jan_body = res_jan.json()
        self.assertEqual(jan_body["model"], "openai/gpt-oss-120b")
        self.assertTrue(jan_body["conversation_id"])
        self.assertTrue(any(s["meeting_id"] == self.meeting_a1_id for s in jan_body["sources"]))
        jan_prompt = captured_jan[0]["messages"][-1]["content"]
        self.assertIn("Cap Q1 cloud spend at $12,000 per month", jan_prompt)
        self.assertNotIn("Project Orion", jan_prompt)

        # 2. Long transcript + deadline + AI suggestion vs confirmed decision distinction
        captured_dash = []
        mock_dash = self._mock_groq_client(
            "The team agreed to complete the analytics dashboard before 2026-02-20.",
            captured_dash,
        )
        with patch("app.assistant_service.get_groq_client", return_value=mock_dash):
            res_dash = self.client.post(
                "/assistant/chat",
                json={
                    "message": "Which meeting discussed the analytics dashboard deadline?",
                    "conversation_id": jan_body["conversation_id"],
                },
                headers=self.headers_a,
            )
        self.assertEqual(res_dash.status_code, 200)
        dash_body = res_dash.json()
        self.assertEqual(dash_body["conversation_id"], jan_body["conversation_id"])
        dash_prompt = captured_dash[0]["messages"][-1]["content"]
        # Ensures massive >70KB transcript was condensed safely within token budget
        self.assertLessEqual(len(dash_prompt), assistant_service.MAX_CONTEXT_CHARS + 500)
        self.assertIn("2026-02-20", dash_prompt)
        self.assertIn("[AI-Generated Suggestions (NOT confirmed decisions unless approved)]", dash_prompt)
        source_ids = {s["meeting_id"] for s in dash_body["sources"]}
        self.assertIn(self.meeting_a2_id, source_ids)

        # 3. Action items assigned to signed-in user ("me")
        captured_mine = []
        mock_mine = self._mock_groq_client(
            "Assigned to Keerthi Sharma: Prepare vendor cost comparison (Deadline: 2026-01-25, status: pending).",
            captured_mine,
        )
        with patch("app.assistant_service.get_groq_client", return_value=mock_mine):
            res_mine = self.client.post(
                "/assistant/chat",
                json={"message": "What tasks were assigned to me?"},
                headers=self.headers_a,
            )
        self.assertEqual(res_mine.status_code, 200)
        self.assertIn("Prepare vendor cost comparison", captured_mine[0]["messages"][-1]["content"])

    def test_comparison_multilingual_and_clear_conversation(self):
        captured_cmp = []
        mock_cmp = self._mock_groq_client(
            "January focused on Q1 budget caps ($12,000/mo), whereas Project Planning froze dashboard scope until 2026-02-20.",
            captured_cmp,
        )
        with patch("app.assistant_service.get_groq_client", return_value=mock_cmp):
            res_cmp = self.client.post(
                "/assistant/chat",
                json={"message": "Compare my two previous meetings.", "language": "te"},
                headers=self.headers_a,
            )
        self.assertEqual(res_cmp.status_code, 200)
        body = res_cmp.json()
        self.assertEqual(body["language"], "te")
        ctx = captured_cmp[0]["messages"][-1]["content"]
        self.assertIn(f"Meeting #{self.meeting_a1_id}", ctx)
        self.assertIn(f"Meeting #{self.meeting_a2_id}", ctx)
        self.assertIn("Telugu (te)", captured_cmp[0]["messages"][0]["content"])
        self.assertEqual(
            {s["meeting_id"] for s in body["sources"]},
            {self.meeting_a1_id, self.meeting_a2_id},
        )

        # Clear conversation endpoint
        cleared = self.client.delete(
            f"/assistant/conversations/{body['conversation_id']}",
            headers=self.headers_a,
        )
        self.assertEqual(cleared.status_code, 200)

    def test_groq_timeout_429_and_endpoint_rate_limiting(self):
        req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
        resp_429 = httpx.Response(429, request=req, headers={"retry-after": "12"})
        rate_err = groq.RateLimitError(
            message="Rate limit exceeded with key gsk_super_secret_assistant_key_12345",
            response=resp_429,
            body=None,
        )

        failing_client = MagicMock()
        failing_client.chat.completions.create.side_effect = rate_err

        with (
            patch("app.assistant_service.get_groq_client", return_value=failing_client),
            patch("app.assistant_service.call_groq_with_retry", side_effect=rate_err),
        ):
            res_429 = self.client.post(
                "/assistant/chat",
                json={"message": "Summarize my previous meetings."},
                headers=self.headers_a,
            )
        self.assertEqual(res_429.status_code, 429)
        self.assertNotIn("gsk_super_secret_assistant_key_12345", res_429.text)
        self.assertIn("[REDACTED]", res_429.text)

        timeout_err = groq.APITimeoutError(request=req)
        timeout_client = MagicMock()
        with (
            patch("app.assistant_service.get_groq_client", return_value=timeout_client),
            patch("app.assistant_service.call_groq_with_retry", side_effect=timeout_err),
        ):
            res_timeout = self.client.post(
                "/assistant/chat",
                json={"message": "Show all pending action items."},
                headers=self.headers_a,
            )
        self.assertEqual(res_timeout.status_code, 502)

        # Middleware rate limit on /assistant/chat
        with patch.dict(
            os.environ,
            {"ASSISTANT_RATE_LIMIT_REQUESTS": "2", "ASSISTANT_RATE_LIMIT_WINDOW_SECONDS": "60"},
        ):
            rl_app = api_module.create_app(enable_scheduler=False, rate_limit_enabled=True)
            rl_client = TestClient(rl_app, raise_server_exceptions=False)
            ok_mock = self._mock_groq_client("Summary OK")
            with patch("app.assistant_service.get_groq_client", return_value=ok_mock):
                self.assertEqual(
                    rl_client.post(
                        "/assistant/chat",
                        json={"message": "Summarize my previous meetings."},
                        headers=self.headers_a,
                    ).status_code,
                    200,
                )
                self.assertEqual(
                    rl_client.post(
                        "/assistant/chat",
                        json={"message": "What follow-up activities are pending?"},
                        headers=self.headers_a,
                    ).status_code,
                    200,
                )
                blocked = rl_client.post(
                    "/assistant/chat",
                    json={"message": "Show all pending action items."},
                    headers=self.headers_a,
                )
            self.assertEqual(blocked.status_code, 429)
            self.assertIn("retry-after", {k.lower() for k in blocked.headers.keys()})


if __name__ == "__main__":
    unittest.main()
