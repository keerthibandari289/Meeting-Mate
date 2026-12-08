from pathlib import Path
import shutil
import subprocess
import tempfile

from app.database import DuplicateRecordError
from app.init_db import create_tables
from app.meeting_processor import run_meeting_pipeline
from app.meeting_repository import delete_meeting, get_processing_status

BASE_DIR = Path(__file__).resolve().parents[1]
SAMPLE_WAV = BASE_DIR / "sample_meeting.wav"


def _encode_m4a(src_wav, dest_m4a):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found on PATH.")
    proc = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-i",
            str(src_wav),
            "-c:a",
            "aac",
            "-b:a",
            "64k",
            str(dest_m4a),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg M4A encode failed: {proc.stderr}")
    return dest_m4a


def run_live_test():
    create_tables()
    created_meeting_ids = []

    with tempfile.TemporaryDirectory() as tmp_dir:
        m4a_file = _encode_m4a(SAMPLE_WAV, Path(tmp_dir) / "live_sample.m4a")

        try:
            print("Running live Phase 7 pipeline on M4A audio with Groq Whisper + LLM + SQLite...")
            details = run_meeting_pipeline(
                audio_file_path=m4a_file,
                title="Live Phase 7 M4A Integration Test",
                target_language="te",
            )
            meeting_id = details["meeting"]["id"]
            created_meeting_ids.append(meeting_id)

            assert details["meeting"]["status"] == "completed"
            assert details["processing_details"]["model"] == "whisper-large-v3-turbo"
            assert details["transcript"]["original_transcript"]
            assert details["transcript"]["translated_transcript"]
            assert details["summary"]["original_summary"]
            assert details["summary"]["translated_summary"]

            job_status = get_processing_status(meeting_id)
            assert job_status["status"] == "completed"
            assert job_status["progress_percentage"] == 100.0
            assert job_status["audio_format"] == "M4A"

            # Verify duplicate processing prevention
            try:
                run_meeting_pipeline(
                    audio_file_path=m4a_file,
                    title="Duplicate Live M4A Attempt",
                    target_language="te",
                )
                raise AssertionError("Expected DuplicateRecordError on duplicate M4A file.")
            except DuplicateRecordError:
                pass

            print("Meeting ID:", meeting_id)
            print("Model:", details["processing_details"]["model"])
            print("Format:", job_status["audio_format"])
            print("Chunks:", job_status["completed_chunks"], "/", job_status["total_chunks"])
            print("Original Transcript:", details["transcript"]["original_transcript"])
            print("Translated Transcript (te):", details["transcript"]["translated_transcript"][:120], "...")
            print("Action items extracted:", len(details["action_items"]))
            print("SUCCESS: Live Phase 7 M4A pipeline test passed!")

        finally:
            for mid in created_meeting_ids:
                delete_meeting(mid)
            from app.database import get_connection
            conn = get_connection()
            try:
                rows = conn.execute(
                    "SELECT id FROM meetings WHERE title = ?",
                    ("Live Phase 7 M4A Integration Test",),
                ).fetchall()
            finally:
                conn.close()
            for row in rows:
                delete_meeting(row["id"])
            print("Temporary live test meeting cleaned up.")


if __name__ == "__main__":
    run_live_test()
