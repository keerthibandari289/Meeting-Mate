from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import api as api_module
from app import auth, database, init_db, meeting_repository, tts_service, uploads, user_repository
from app.database import ValidationError

SAMPLE_WAV = Path(__file__).resolve().parents[1] / "sample_meeting.wav"


def _make_valid_mp3_bytes():
    ffmpeg = shutil.which("ffmpeg")
    with tempfile.TemporaryDirectory() as td:
        out_mp3 = Path(td) / "sample.mp3"
        proc = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-v",
                "error",
                "-i",
                str(SAMPLE_WAV),
                "-t",
                "1.5",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "64k",
                str(out_mp3),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr)
        return out_mp3.read_bytes()


class TtsPhase10Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sample_mp3_bytes = _make_valid_mp3_bytes()

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)
        self.db_path = self.temp_path / "test_phase10.db"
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
            api_module.create_app(enable_scheduler=False),
            raise_server_exceptions=False,
        )

        self.user = user_repository.create_user(
            name="Keerthi",
            email="tts@example.com",
            preferred_language="en",
            password_hash=auth.hash_password("StrongPassword123!"),
            email_verified=1,
        )
        token, _ = auth.create_access_token(self.user["id"], self.user["email"])
        self.headers = {"Authorization": f"Bearer {token}"}
        self.meeting = meeting_repository.create_meeting(
            "TTS Sprint Sync",
            user_id=self.user["id"],
            status="completed",
        )
        summary_text = (
            "1. MEETING SUMMARY\n"
            "The team verified TTS integration and playback.\n\n"
            "2. KEY DISCUSSION POINTS\n"
            "- Multilingual speech synthesis uses neural voices.\n"
            "- Audio caching avoids duplicate synthesis calls.\n\n"
            "3. DECISIONS MADE\n"
            "- Ship Batch 2 TTS APIs.\n"
        )
        meeting_repository.save_complete_meeting(
            self.meeting["id"],
            {
                "original_transcript": "Keerthi: Let us enable audio playback for all summaries.",
                "translated_transcript": "Keerthi: Let us enable audio playback for all summaries.",
                "original_summary": summary_text,
                "translated_summary": summary_text,
                "original_actions": {
                    "action_items": [
                        {
                            "task": "Verify audio streaming",
                            "assigned_to": "Keerthi",
                            "deadline": "2026-12-20",
                            "status": "pending",
                        }
                    ],
                    "decisions": [{"decision": "Ship Batch 2 TTS APIs"}],
                    "follow_up_items": [
                        {
                            "description": "Review playback quality",
                            "follow_up_date": "2026-12-22",
                        }
                    ],
                },
            },
            "en",
        )

    def tearDown(self):
        self.tts_dir_patch.stop()
        self.api_upload_dir_patch.stop()
        self.upload_dir_patch.stop()
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def _fake_synth_coro(self, calls_log):
        async def _fake(text, voice_name, rate, pitch, output_path):
            calls_log.append((text, voice_name, rate, pitch))
            Path(output_path).write_bytes(self.sample_mp3_bytes)

        return _fake

    def test_tts_languages_endpoint_returns_only_32_supported_languages(self):
        res = self.client.get("/tts/languages")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["supported_count"], 32)
        self.assertEqual(len(body["supported"]), 32)
        self.assertNotIn("unsupported", body)
        self.assertNotIn("unsupported_count", body)

        tts_codes = {item["code"] for item in body["supported"]}
        self.assertTrue({"pa", "or", "as"}.isdisjoint(tts_codes))
        self.assertNotIn("Punjabi", res.text)
        self.assertNotIn("Odia", res.text)
        self.assertNotIn("Assamese", res.text)

        # Translation languages remain unaffected (35 languages still include pa, or, as)
        lang_res = self.client.get("/languages")
        self.assertEqual(lang_res.status_code, 200)
        self.assertEqual(lang_res.json()["count"], 35)
        trans_codes = {item["code"] for item in lang_res.json()["languages"]}
        self.assertTrue({"pa", "or", "as"}.issubset(trans_codes))

    def test_generate_all_content_types_caching_streaming_and_deletion(self):
        calls = []
        with patch(
            "app.tts_service._synthesize_edge_tts_mp3",
            side_effect=self._fake_synth_coro(calls),
        ):
            for c_type in (
                "transcript",
                "summary",
                "key_points",
                "decisions",
                "action_items",
                "follow_ups",
            ):
                res = self.client.post(
                    f"/meetings/{self.meeting['id']}/tts",
                    json={"content_type": c_type, "audio_format": "mp3"},
                    headers=self.headers,
                )
                self.assertEqual(res.status_code, 200, res.text)
                data = res.json()
                self.assertEqual(data["status"], "completed")
                self.assertFalse(data["cached"])
                self.assertGreater(data["size_bytes"], 0)
                self.assertGreater(data["duration_seconds"], 1.0)
                # Must not leak filesystem path
                self.assertNotIn(str(self.temp_path), res.text)

            calls_after_gen = len(calls)
            self.assertEqual(calls_after_gen, 6)

            # Repeat summary request -> cache hit (no extra synthesis)
            cached_res = self.client.post(
                f"/meetings/{self.meeting['id']}/tts",
                json={"content_type": "summary", "audio_format": "mp3"},
                headers=self.headers,
            )
            self.assertEqual(cached_res.status_code, 200)
            self.assertTrue(cached_res.json()["cached"])
            self.assertEqual(len(calls), calls_after_gen)

            audio_id = cached_res.json()["id"]

            # WAV conversion format test
            wav_res = self.client.post(
                f"/meetings/{self.meeting['id']}/tts",
                json={"content_type": "decisions", "audio_format": "wav"},
                headers=self.headers,
            )
            self.assertEqual(wav_res.status_code, 200)
            wav_id = wav_res.json()["id"]

        # Retrieve metadata, list, and stream MP3 + WAV audio
        meta = self.client.get(f"/tts/audio/{audio_id}", headers=self.headers)
        self.assertEqual(meta.status_code, 200)

        listed = self.client.get(f"/meetings/{self.meeting['id']}/tts", headers=self.headers)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json()["count"], 7)

        mp3_stream = self.client.get(f"/tts/audio/{audio_id}/file", headers=self.headers)
        self.assertEqual(mp3_stream.status_code, 200)
        self.assertEqual(mp3_stream.headers["content-type"], "audio/mpeg")
        self.assertGreater(len(mp3_stream.content), 500)

        wav_stream = self.client.get(f"/tts/audio/{wav_id}/file", headers=self.headers)
        self.assertEqual(wav_stream.status_code, 200)
        self.assertEqual(wav_stream.headers["content-type"], "audio/wav")
        self.assertTrue(wav_stream.content.startswith(b"RIFF"))

        # Delete audio safely removes DB row and disk file
        deleted = self.client.delete(f"/tts/audio/{audio_id}", headers=self.headers)
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self.client.get(f"/tts/audio/{audio_id}", headers=self.headers).status_code, 404)
        self.assertEqual(self.client.get(f"/tts/audio/{audio_id}/file", headers=self.headers).status_code, 404)

    def test_multilingual_tts_and_async_generation(self):
        calls = []
        with (
            patch(
                "app.multilingual_service.translate_text",
                side_effect=lambda txt, lang, use_cache=True: {
                    "language_code": lang,
                    "target_language": lang,
                    "translated_text": f"[{lang}] {txt}",
                    "cached": False,
                },
            ),
            patch(
                "app.tts_service._synthesize_edge_tts_mp3",
                side_effect=self._fake_synth_coro(calls),
            ),
        ):
            async_res = self.client.post(
                f"/meetings/{self.meeting['id']}/tts/async",
                json={
                    "content_type": "summary",
                    "target_language": "hi",
                },
                headers=self.headers,
            )
            self.assertEqual(async_res.status_code, 202, async_res.text)
            audio_id = async_res.json()["id"]

            meta = self.client.get(f"/tts/audio/{audio_id}", headers=self.headers)
            self.assertEqual(meta.status_code, 200)
            self.assertEqual(meta.json()["status"], "completed")
            self.assertEqual(meta.json()["language_code"], "hi")
            self.assertEqual(meta.json()["voice_name"], "hi-IN-SwaraNeural")

    def test_long_text_chunking_concatenation_and_error_handling(self):
        calls = []
        long_text = ". ".join(
            [f"Sentence {i} discusses Meeting Mate architecture and testing" for i in range(90)]
        )
        out_mp3 = self.temp_path / "long_merged.mp3"
        with patch(
            "app.tts_service._synthesize_edge_tts_mp3",
            side_effect=self._fake_synth_coro(calls),
        ):
            info = tts_service.synthesize_text_to_file(
                text=long_text,
                language_code="en",
                output_path=out_mp3,
            )
        self.assertGreater(len(calls), 1)
        self.assertTrue(out_mp3.is_file())
        self.assertGreater(info["duration_seconds"], 2.0)

        # Validation errors: empty text, unsupported language, invalid voice/rate/pitch
        with self.assertRaises(ValidationError):
            tts_service.synthesize_text_to_file("   ", "en", self.temp_path / "e.mp3")

        for removed_lang in ("pa", "or", "as"):
            bad_lang = self.client.post(
                f"/meetings/{self.meeting['id']}/tts",
                json={"content_type": "summary", "target_language": removed_lang},
                headers=self.headers,
            )
            self.assertEqual(bad_lang.status_code, 400)

        bad_voice = self.client.post(
            f"/meetings/{self.meeting['id']}/tts",
            json={
                "content_type": "summary",
                "target_language": "en",
                "voice_name": "nonexistent-Voice",
            },
            headers=self.headers,
        )
        self.assertEqual(bad_voice.status_code, 400)

        bad_rate = self.client.post(
            f"/meetings/{self.meeting['id']}/tts",
            json={"content_type": "summary", "rate": "fast"},
            headers=self.headers,
        )
        self.assertEqual(bad_rate.status_code, 400)

        # Provider failure marks row failed and returns 502
        with patch(
            "app.tts_service._synthesize_edge_tts_mp3",
            side_effect=RuntimeError("Edge TTS service unreachable"),
        ):
            fail_res = self.client.post(
                f"/meetings/{self.meeting['id']}/tts",
                json={"content_type": "summary", "force_refresh": True},
                headers=self.headers,
            )
            self.assertEqual(fail_res.status_code, 502)

        failed_rows = [
            r
            for r in tts_service.list_meeting_tts_audio(self.meeting["id"])
            if r["status"] == "failed"
        ]
        self.assertEqual(len(failed_rows), 1)


if __name__ == "__main__":
    unittest.main()
