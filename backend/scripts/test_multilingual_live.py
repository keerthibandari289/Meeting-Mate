from app.database import ValidationError, get_connection
from app.init_db import create_tables
from app.meeting_repository import (
    create_meeting,
    delete_meeting,
    get_meeting_details,
    save_complete_meeting,
)
from app.multilingual_service import get_or_create_meeting_translation
from app.translation import translate_text
from app.user_repository import create_user, delete_user, update_user_preferred_language


def run_live_multilingual_test():
    create_tables()
    temp_meeting_ids = []
    temp_user_ids = []

    try:
        # 1. Test short, technical, and date/name-preserving translations across Indian & international languages.
        sample_technical = (
            "Rahul and Bhumika will deploy FastAPI 0.165 and SQLite3 by 2026-12-18 "
            "after running 48 automated tests."
        )
        languages_to_test = ["te", "hi", "ta", "es", "fr", "ja"]

        print("Testing live translation across Indian and international languages...")
        for lang in languages_to_test:
            res = translate_text(sample_technical, lang, use_cache=False)
            text_out = res["translated_text"]
            assert text_out.strip(), f"Empty translation for {lang}"
            assert "2026-12-18" in text_out, f"Date lost in {lang}: {text_out}"
            assert "48" in text_out, f"Number lost in {lang}: {text_out}"
            print(f"[{lang} - {res['target_language']}]: {text_out}")

        # 2. Test long multi-paragraph transcript chunked translation (> 3500 chars)
        long_transcript = "\n\n".join(
            [
                f"Paragraph {i}: Keerthi reviewed the Groq Whisper Large V3 pipeline "
                f"and confirmed chunk {i} completed on schedule by 2026-12-20."
                for i in range(1, 35)
            ]
        )
        assert len(long_transcript) > 3600
        long_res = translate_text(long_transcript, "hi", use_cache=False)
        assert len(long_res["translated_text"]) > 1000
        print(f"Long transcript ({len(long_transcript)} chars) -> Hindi ({len(long_res['translated_text'])} chars)")

        # 3. Test invalid language rejection
        try:
            translate_text("Test", "zz")
            raise AssertionError("Expected ValidationError for unsupported language.")
        except ValidationError:
            pass

        # 4. End-to-end meeting translation with user preference & preservation of original data
        user = create_user("Live Multilingual User", "live.multi@example.com", "te")
        temp_user_ids.append(user["id"])
        update_user_preferred_language(user["id"], "hi")

        meeting = create_meeting(
            title="Live Multilingual Architecture Review",
            user_id=user["id"],
            status="completed",
        )
        temp_meeting_ids.append(meeting["id"])

        summary_text = (
            "1. MEETING SUMMARY\n"
            "The backend team finalized FastAPI and FFmpeg integration.\n\n"
            "2. KEY DISCUSSION POINTS\n"
            "- FastAPI endpoints passed all 48 tests.\n"
            "- FFmpeg normalization supports 9 audio formats.\n\n"
            "3. DECISIONS MADE\n"
            "- Proceed with Phase 8 multilingual integration.\n"
        )
        save_complete_meeting(
            meeting["id"],
            {
                "original_transcript": "Keerthi: All 48 Batch 1 tests passed. Let us launch Phase 8 on 2026-12-12.",
                "translated_transcript": "Keerthi: All 48 Batch 1 tests passed. Let us launch Phase 8 on 2026-12-12.",
                "original_summary": summary_text,
                "translated_summary": summary_text,
                "original_actions": {
                    "action_items": [
                        {
                            "task": "Verify Hindi meeting translation",
                            "assigned_to": "Keerthi",
                            "deadline": "2026-12-12",
                            "status": "pending",
                        }
                    ],
                    "decisions": [{"decision": "Proceed with Phase 8 multilingual integration"}],
                    "follow_up_items": [
                        {
                            "description": "Review translation cache hit rate",
                            "follow_up_date": "2026-12-14",
                        }
                    ],
                },
            },
            "en",
        )

        # First call translates into user's preferred language ('hi')
        first = get_or_create_meeting_translation(meeting["id"], user_id=user["id"])
        assert first["language_code"] == "hi"
        assert not first["cached"]
        assert len(first["translated"]["key_points"]) == 2
        assert first["translated"]["action_items"][0]["assigned_to"] == "Keerthi"
        assert first["translated"]["action_items"][0]["deadline"] == "2026-12-12"

        # Second call reuses stored translation without calling Groq
        second = get_or_create_meeting_translation(meeting["id"], user_id=user["id"])
        assert second["cached"] is True

        # Original DB data remains untouched
        orig = get_meeting_details(meeting["id"])
        assert orig["action_items"][0]["task"] == "Verify Hindi meeting translation"

        print("SUCCESS: Live Phase 8 multilingual integration test passed!")

    finally:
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
        # Clean temporary translation_cache entries created during this live test if any
        conn = get_connection()
        try:
            conn.execute("DELETE FROM translation_cache")
            conn.commit()
        finally:
            conn.close()
        print("Temporary multilingual live test records cleaned up.")


if __name__ == "__main__":
    run_live_multilingual_test()
