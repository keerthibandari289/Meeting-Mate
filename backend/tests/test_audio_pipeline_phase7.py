from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app import api as api_module
from app import auth, database, init_db, meeting_processor, meeting_repository, uploads, user_repository
from app.action_extractor import ACTION_EXTRACTION_MODEL
from app.audio_formats import UnsupportedAudioFormat
from app.audio_preprocessing import (
    AudioProcessingError,
    decode_and_normalize_audio,
    probe_audio,
)
from app.audio_segmentation import DEFAULT_MAX_CHUNK_BYTES
from app.database import DuplicateRecordError
from app.meeting_summary import SUMMARY_MODEL
from app.transcription import (
    GROQ_TRANSCRIPTION_MODEL,
    MAX_TRANSCRIPTION_BYTES,
    TranscriptionError,
    transcribe_audio_file,
)
from app.transcript_merger import merge_chunk_segments, merge_chunk_transcripts
from app.translation import TRANSLATION_MODEL
from app.tts_service import TTS_PROVIDER
from app.uploads import MAX_UPLOAD_BYTES

SAMPLE_SPEECH_WAV = Path(__file__).resolve().parents[1] / "sample_meeting.wav"
SAMPLE_90S_WAV = Path(__file__).resolve().parents[1] / "samples" / "meeting-90s.wav"


def _encode_sample(src_wav, dest_path, extra_args=()):
    ffmpeg = shutil.which("ffmpeg")
    cmd = [ffmpeg, "-y", "-v", "error", "-i", str(src_wav), *extra_args, str(dest_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg encode failed for {dest_path.name}: {proc.stderr}")
    return dest_path


class AudioPipelinePhase7Tests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)
        self.db_path = self.temp_path / "test_phase7.db"
        self.upload_dir = self.temp_path / "uploads"

        self.db_patch = patch.object(database, "DATABASE_PATH", self.db_path)
        self.upload_dir_patch = patch.object(uploads, "UPLOAD_DIR", self.upload_dir)

        self.db_patch.start()
        self.upload_dir_patch.start()

        init_db.create_tables()
        self.client = TestClient(
            api_module.create_app(enable_scheduler=False),
            raise_server_exceptions=False,
        )

    def tearDown(self):
        self.upload_dir_patch.stop()
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def _auth_headers(self, email="phase7@example.com"):
        user = user_repository.create_user(
            name="Phase7 User",
            email=email,
            preferred_language="en",
            password_hash=auth.hash_password("StrongPassword123!"),
            email_verified=1,
        )
        token, _ = auth.create_access_token(user["id"], user["email"])
        return {"Authorization": f"Bearer {token}"}

    def test_real_ffmpeg_format_decoding_and_normalization(self):
        format_cases = [
            ("sample.wav", []),
            ("sample.mp3", ["-c:a", "libmp3lame", "-b:a", "64k"]),
            ("sample.m4a", ["-c:a", "aac", "-b:a", "64k"]),
            ("sample.mp4", ["-c:a", "aac", "-b:a", "64k"]),
            ("sample.flac", ["-c:a", "flac"]),
            ("sample.ogg", ["-c:a", "libvorbis", "-q:a", "2"]),
            ("sample.webm", ["-c:a", "libopus", "-b:a", "32k"]),
            ("sample.mpeg", ["-f", "mp2", "-c:a", "mp2"]),
            ("sample.mpga", ["-f", "mp3", "-c:a", "libmp3lame", "-b:a", "64k"]),
        ]

        for idx, (filename, encode_args) in enumerate(format_cases):
            with self.subTest(filename=filename):
                encoded = _encode_sample(
                    SAMPLE_SPEECH_WAV,
                    self.temp_path / filename,
                    encode_args,
                )
                normalized_out = self.temp_path / f"norm_{idx}.wav"
                result = decode_and_normalize_audio(encoded, normalized_out)

                self.assertTrue(normalized_out.is_file())
                self.assertEqual(result["sample_rate"], 16000)
                self.assertEqual(result["channels"], 1)
                self.assertGreater(result["duration_seconds"], 4.5)

    def test_corrupt_and_empty_audio_rejected(self):
        corrupt = self.temp_path / "corrupt.mp3"
        corrupt.write_bytes(b"ID3" + b"\x00" * 50)
        with self.assertRaises((AudioProcessingError, UnsupportedAudioFormat)):
            probe_audio(corrupt)

        empty = self.temp_path / "empty.wav"
        empty.write_bytes(b"")
        with self.assertRaises(ValueError):
            probe_audio(empty)

    def test_transcript_and_segment_merging_deduplicates_overlaps(self):
        merged = merge_chunk_transcripts([
            "Welcome everyone to today's sprint planning meeting on backend APIs.",
            "planning meeting on backend APIs. Let's review the database schema first.",
            "database schema first. Keerthi will finish testing by Friday.",
        ])
        self.assertEqual(
            merged,
            "Welcome everyone to today's sprint planning meeting on backend APIs. "
            "Let's review the database schema first. Keerthi will finish testing by Friday.",
        )

        segments = merge_chunk_segments([
            {
                "start_seconds": 0.0,
                "segments": [
                    {"start": 0.0, "end": 4.0, "text": "Hello team."},
                    {"start": 4.0, "end": 8.0, "text": "Reviewing API routes."},
                ],
            },
            {
                "start_seconds": 5.0,
                "segments": [
                    {"start": 0.0, "end": 2.5, "text": "Reviewing API routes."},
                    {"start": 3.0, "end": 6.0, "text": "All endpoints are ready."},
                ],
            },
        ])
        self.assertEqual(len(segments), 3)
        self.assertEqual(segments[2]["start"], 8.0)
        self.assertEqual(segments[2]["end"], 11.0)

    def test_multi_chunk_processing_with_retries_and_ordering(self):
        attempts_by_chunk = {}

        def flaky_transcriber(chunk_path):
            name = Path(chunk_path).name
            attempts_by_chunk[name] = attempts_by_chunk.get(name, 0) + 1
            if name == "chunk_0002.wav" and attempts_by_chunk[name] == 1:
                raise TranscriptionError("Simulated temporary Groq timeout")
            return {
                "text": f"Segment from {name} completed cleanly.",
                "language": "english",
                "duration_seconds": 30.0,
                "segments": [{"start": 0.0, "end": 2.0, "text": f"Line {name}"}],
            }

        progress_events = []

        def record_progress(stage, status, **kwargs):
            progress_events.append((stage, status, kwargs.get("completed_chunks")))

        with (
            patch(
                "app.meeting_processor.generate_meeting_summary",
                return_value={"model": "test", "summary": "Summary of all chunks."},
            ),
            patch(
                "app.meeting_processor.extract_meeting_actions",
                return_value={
                    "action_items": [
                        {
                            "task": "Verify chunk merge",
                            "assigned_to": "Keerthi",
                            "deadline": "Friday",
                            "status": "pending",
                        }
                    ],
                    "decisions": [{"decision": "Use FFmpeg normalization"}],
                    "follow_up_items": [],
                    "next_meeting": {"suggested": False, "date": None, "reason": None},
                },
            ),
        ):
            # 90s @ 16kHz 16-bit mono = ~2.88 MB -> max_chunk_bytes=1_000_000 splits into >= 3 chunks
            result = meeting_processor.process_meeting(
                SAMPLE_90S_WAV,
                target_language="en",
                max_chunk_bytes=1_000_000,
                overlap_seconds=1,
                max_attempts=3,
                retry_delay_seconds=0.0,
                progress_callback=record_progress,
                transcriber=flaky_transcriber,
            )

        chunks_info = result["transcription_details"]["chunks"]
        self.assertGreaterEqual(len(chunks_info), 3)
        self.assertEqual(chunks_info[0]["attempts"], 1)  # completed chunk not retranscribed
        self.assertEqual(chunks_info[1]["attempts"], 2)  # chunk 2 succeeded on retry
        self.assertEqual(chunks_info[2]["attempts"], 1)  # completed chunk not retranscribed
        self.assertIn("Segment from chunk_0001.wav", result["original_transcript"])
        self.assertIn("Segment from chunk_0002.wav", result["original_transcript"])
        self.assertIn("Segment from chunk_0003.wav", result["original_transcript"])
        self.assertTrue(any(stage == "transcribing" for stage, _, _ in progress_events))

    def test_chunk_exhausted_retries_marks_job_failed(self):
        mp3_path = _encode_sample(
            SAMPLE_SPEECH_WAV,
            self.temp_path / "fail_case.mp3",
            ["-c:a", "libmp3lame", "-b:a", "64k"],
        )

        def always_fail(_chunk_path):
            raise TranscriptionError("Persistent Groq outage")

        with self.assertRaises(TranscriptionError):
            meeting_processor.run_meeting_pipeline(
                mp3_path,
                title="Failure Retry Exhaustion",
                target_language="en",
                max_attempts=2,
                retry_delay_seconds=0.0,
                transcriber=always_fail,
            )

        failed_meetings = meeting_repository.filter_meetings_by_status("failed")
        self.assertEqual(len(failed_meetings), 1)
        status_info = meeting_repository.get_processing_status(failed_meetings[0]["id"])
        self.assertEqual(status_info["status"], "failed")
        self.assertIn("failed after 2 attempts", status_info["error_message"])

    def test_api_mp3_upload_async_processing_status_and_duplicate_block(self):
        headers = self._auth_headers()
        mp3_path = _encode_sample(
            SAMPLE_SPEECH_WAV,
            self.temp_path / "meeting.mp3",
            ["-c:a", "libmp3lame", "-b:a", "64k"],
        )

        upload_res = self.client.post(
            "/audio/upload",
            files={"file": ("meeting.mp3", mp3_path.read_bytes(), "audio/mpeg")},
            headers=headers,
        )
        self.assertEqual(upload_res.status_code, 201)
        upload_data = upload_res.json()
        self.assertEqual(upload_data["format"], "MP3")
        self.assertGreater(upload_data["duration_minutes"], 0.05)

        with (
            patch(
                "app.meeting_processor.transcribe_audio_file",
                return_value={
                    "text": "Alice will finalize Phase 7 documentation by Friday.",
                    "language": "english",
                    "duration_seconds": 5.1,
                    "segments": [
                        {
                            "start": 0.0,
                            "end": 5.0,
                            "text": "Alice will finalize Phase 7 documentation by Friday.",
                        }
                    ],
                },
            ),
            patch(
                "app.meeting_processor.generate_meeting_summary",
                return_value={"model": "test", "summary": "Phase 7 summary."},
            ),
            patch(
                "app.meeting_processor.extract_meeting_actions",
                return_value={
                    "action_items": [
                        {
                            "task": "Finalize Phase 7 documentation",
                            "assigned_to": "Alice",
                            "deadline": "Friday",
                            "status": "pending",
                        }
                    ],
                    "decisions": [{"decision": "Approve Phase 7 pipeline"}],
                    "follow_up_items": [],
                    "next_meeting": {"suggested": False, "date": None, "reason": None},
                },
            ),
        ):
            async_res = self.client.post(
                "/meetings/process-async",
                json={
                    "upload_id": upload_data["upload_id"],
                    "title": "Async MP3 Meeting",
                    "target_language": "en",
                },
                headers=headers,
            )
            self.assertEqual(async_res.status_code, 202)
            meeting_id = async_res.json()["meeting_id"]

            status_res = self.client.get(
                f"/meetings/{meeting_id}/status",
                headers=headers,
            )
            self.assertEqual(status_res.status_code, 200)
            status_body = status_res.json()
            self.assertEqual(status_body["status"], "completed")
            self.assertEqual(status_body["progress_percentage"], 100.0)
            self.assertEqual(status_body["audio_format"], "MP3")

            details_res = self.client.get(
                f"/meetings/{meeting_id}",
                headers=headers,
            )
            self.assertEqual(details_res.status_code, 200)
            self.assertEqual(len(details_res.json()["action_items"]), 1)

            dup_res = self.client.post(
                "/meetings/process",
                json={
                    "upload_id": upload_data["upload_id"],
                    "title": "Duplicate MP3 Meeting",
                    "target_language": "en",
                },
                headers=headers,
            )
            self.assertEqual(dup_res.status_code, 409)

    def test_whisper_turbo_model_configuration_and_pipeline_preservation(self):
        self.assertEqual(GROQ_TRANSCRIPTION_MODEL, "whisper-large-v3-turbo")
        self.assertEqual(DEFAULT_MAX_CHUNK_BYTES, 18_000_000)
        self.assertEqual(MAX_TRANSCRIPTION_BYTES, 20_000_000)
        self.assertLess(DEFAULT_MAX_CHUNK_BYTES, MAX_TRANSCRIPTION_BYTES)
        self.assertEqual(MAX_UPLOAD_BYTES, 1_000_000_000)

        # Confirm other models/services remain unchanged
        self.assertEqual(SUMMARY_MODEL, "openai/gpt-oss-120b")
        self.assertEqual(ACTION_EXTRACTION_MODEL, "openai/gpt-oss-120b")
        self.assertEqual(TRANSLATION_MODEL, "openai/gpt-oss-120b")
        self.assertEqual(TTS_PROVIDER, "edge-tts")

        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.language = "english"
        mock_response.duration = 5.1
        mock_response.text = "Hello team from turbo."
        mock_response.segments = [
            {"start": 0.0, "end": 2.5, "text": "Hello team from turbo."}
        ]
        mock_client.audio.transcriptions.create.return_value = mock_response

        with (
            patch("app.transcription.get_groq_client", return_value=mock_client),
            patch(
                "app.meeting_processor.generate_meeting_summary",
                return_value={"model": SUMMARY_MODEL, "summary": "Short summary."},
            ),
            patch(
                "app.meeting_processor.extract_meeting_actions",
                return_value={
                    "action_items": [],
                    "decisions": [],
                    "follow_up_items": [],
                    "next_meeting": {"suggested": False, "date": None, "reason": None},
                },
            ),
        ):
            direct = transcribe_audio_file(SAMPLE_SPEECH_WAV)
            self.assertEqual(direct["model"], "whisper-large-v3-turbo")
            self.assertEqual(
                mock_client.audio.transcriptions.create.call_args.kwargs["model"],
                "whisper-large-v3-turbo",
            )

            pipeline_res = meeting_processor.process_meeting(
                SAMPLE_SPEECH_WAV,
                target_language="en",
            )
            self.assertEqual(
                pipeline_res["transcription_details"]["model"],
                "whisper-large-v3-turbo",
            )


if __name__ == "__main__":
    unittest.main()
