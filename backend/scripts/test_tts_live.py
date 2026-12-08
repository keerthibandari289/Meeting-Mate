from pathlib import Path
import shutil
import subprocess
import tempfile

from fastapi.testclient import TestClient

from app import api as api_module
from app.calendar_repository import create_calendar_event, delete_calendar_event
from app.database import get_connection
from app.init_db import create_tables
from app.meeting_repository import (
    create_meeting,
    delete_meeting,
    get_meeting_details,
    save_complete_meeting,
)
from app.multilingual_service import get_or_create_meeting_translation
from app.reminder_repository import (
    list_notifications,
    sync_meeting_reminders,
)
from app.reminder_scheduler import process_due_reminders
from app.tts_service import (
    delete_tts_audio,
    generate_meeting_tts,
    synthesize_text_to_file,
)
from app.user_repository import create_user, delete_user, get_user_preferred_language


def _verify_playable_audio(audio_bytes, ext):
    """Decode generated audio via FFmpeg to PCM and confirm non-empty playable duration."""
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    with tempfile.TemporaryDirectory() as td:
        in_file = Path(td) / f"check.{ext}"
        out_wav = Path(td) / "decoded.wav"
        in_file.write_bytes(audio_bytes)

        probe_proc = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(in_file),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert probe_proc.returncode == 0, f"ffprobe failed: {probe_proc.stderr}"
        duration = float(probe_proc.stdout.strip())
        assert duration > 0.2, f"Audio duration too short: {duration}"

        dec_proc = subprocess.run(
            [ffmpeg, "-y", "-v", "error", "-i", str(in_file), str(out_wav)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert dec_proc.returncode == 0, f"ffmpeg decode failed: {dec_proc.stderr}"
        assert out_wav.stat().st_size > 1000
        return duration


def run_live_tts_and_batch2_e2e():
    create_tables()
    temp_user_ids = []
    temp_meeting_ids = []
    temp_event_ids = []
    temp_audio_ids = []

    try:
        # Part A: Live TTS provider verification across English, Indian, and International languages
        live_samples = [
            ("en", "Meeting Mate summary is ready for playback.", "mp3"),
            ("te", "మీటింగ్ మేట్ సారాంశం ప్లేబ్యాక్ కోసం సిద్ధంగా ఉంది.", "mp3"),
            ("hi", "मीटिंग मेट सारांश सुनने के लिए तैयार है।", "mp3"),
            ("ta", "மீட்டிங் மேட் சுருக்கம் கேட்க தயாராக உள்ளது.", "mp3"),
            ("es", "El resumen de Meeting Mate está listo para reproducirse.", "mp3"),
            ("fr", "Le résumé de Meeting Mate est prêt à être écouté.", "wav"),
        ]

        with tempfile.TemporaryDirectory() as tmp_dir:
            print("Verifying live edge-tts audio synthesis & FFmpeg playback compatibility...")
            for lang, text, fmt in live_samples:
                out_file = Path(tmp_dir) / f"live_{lang}.{fmt}"
                info = synthesize_text_to_file(
                    text=text,
                    language_code=lang,
                    output_path=out_file,
                    audio_format=fmt,
                )
                duration = _verify_playable_audio(out_file.read_bytes(), fmt)
                print(
                    f"  [{lang}] voice={info['voice_name']} format={fmt} "
                    f"size={info['size_bytes']}B duration={duration:.2f}s"
                )

        # Part B: Full 11-step Batch 2 End-to-End Integration Workflow
        # 1. Create user & retrieve preferred language
        user = create_user(
            name="Batch 2 E2E User",
            email="batch2.e2e@example.com",
            preferred_language="hi",
            timezone="Asia/Kolkata",
        )
        temp_user_ids.append(user["id"])
        pref_lang = get_user_preferred_language(user["id"])
        assert pref_lang == "hi"

        # 2 & 3. Create processed meeting & retrieve original transcript/insights
        meeting = create_meeting(
            title="Batch 2 End-to-End Review",
            user_id=user["id"],
            status="completed",
        )
        temp_meeting_ids.append(meeting["id"])

        summary_text = (
            "1. MEETING SUMMARY\n"
            "The team reviewed Batch 2 multilingual, calendar, and speech features.\n\n"
            "2. KEY DISCUSSION POINTS\n"
            "- Multilingual translation caches results in SQLite.\n"
            "- Speech playback supports streaming MP3 and WAV.\n\n"
            "3. DECISIONS MADE\n"
            "- Complete Batch 2 backend testing today.\n"
        )
        save_complete_meeting(
            meeting["id"],
            {
                "original_transcript": "Keerthi: Complete Batch 2 backend testing today and review tomorrow.",
                "translated_transcript": "Keerthi: Complete Batch 2 backend testing today and review tomorrow.",
                "original_summary": summary_text,
                "translated_summary": summary_text,
                "original_actions": {
                    "action_items": [
                        {
                            "task": "Complete Batch 2 backend testing",
                            "assigned_to": "Keerthi",
                            "deadline": "2024-02-10",
                            "status": "pending",
                        }
                    ],
                    "decisions": [{"decision": "Complete Batch 2 backend testing today"}],
                    "follow_up_items": [
                        {
                            "description": "Prepare Batch 3 frontend integration",
                            "follow_up_date": "2030-01-15",
                        }
                    ],
                },
            },
            "en",
        )

        # 4 & 5. Generate and retrieve translated meeting content in user's preferred language ('hi')
        translated = get_or_create_meeting_translation(meeting["id"], user_id=user["id"])
        assert translated["language_code"] == "hi"
        assert len(translated["translated"]["key_points"]) == 2

        # 6. Create calendar event
        event = create_calendar_event(
            title="Batch 2 Sign-off",
            event_date="2030-01-15",
            start_time="10:00",
            end_time="11:00",
            user_id=user["id"],
            meeting_id=meeting["id"],
        )
        temp_event_ids.append(event["id"])

        # 7 & 8. Create reminders & generate localized notifications
        synced = sync_meeting_reminders(meeting["id"], user_id=user["id"])
        assert len(synced["created"]) == 3
        process_due_reminders(translate_notifications=True)
        notifs = list_notifications(user_id=user["id"])
        assert len(notifs) >= 1
        assert notifs[0]["language_code"] == "hi"

        # 9 & 10. Generate speech from meeting summary in user's preferred language & stream via FastAPI
        tts_record = generate_meeting_tts(
            meeting_id=meeting["id"],
            content_type="summary",
            user_id=user["id"],
        )
        temp_audio_ids.append(tts_record["id"])
        assert tts_record["status"] == "completed"
        assert tts_record["language_code"] == "hi"

        from app.auth import create_access_token

        token, _ = create_access_token(user["id"], user["email"])
        client = TestClient(api_module.create_app(enable_scheduler=False))
        stream_res = client.get(
            f"/tts/audio/{tts_record['id']}/file",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert stream_res.status_code == 200
        assert stream_res.headers["content-type"] == "audio/mpeg"
        streamed_duration = _verify_playable_audio(stream_res.content, "mp3")
        print(
            f"Streamed Hindi meeting summary audio verified playable: "
            f"{len(stream_res.content)} bytes, {streamed_duration:.2f}s"
        )

        # Cache hit verification
        cached_tts = generate_meeting_tts(
            meeting_id=meeting["id"],
            content_type="summary",
            user_id=user["id"],
        )
        assert cached_tts["cached"] is True

        # 11. Verify original meeting data remains completely unchanged
        orig = get_meeting_details(meeting["id"])
        assert orig["transcript"]["original_transcript"] == (
            "Keerthi: Complete Batch 2 backend testing today and review tomorrow."
        )
        assert orig["action_items"][0]["task"] == "Complete Batch 2 backend testing"

        print("SUCCESS: Live Phase 10 TTS + Full Batch 2 End-to-End Integration passed!")

    finally:
        for aid in temp_audio_ids:
            try:
                delete_tts_audio(aid)
            except Exception:
                pass
        for eid in temp_event_ids:
            try:
                delete_calendar_event(eid)
            except Exception:
                pass
        for mid in temp_meeting_ids:
            try:
                delete_meeting(mid)
            except Exception:
                pass
        for uid in temp_user_ids:
            try:
                delete_user(uid)
            except Exception:
                pass
        conn = get_connection()
        try:
            conn.execute("DELETE FROM translation_cache")
            conn.commit()
        finally:
            conn.close()
        print("Temporary Phase 10 live test records cleaned up.")


if __name__ == "__main__":
    run_live_tts_and_batch2_e2e()
