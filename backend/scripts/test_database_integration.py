from app.database import (
    DuplicateRecordError,
    NotFoundError,
    ValidationError,
    get_connection,
)
from app.init_db import create_tables
from app.meeting_repository import (
    create_meeting,
    delete_meeting,
    filter_meetings,
    filter_meetings_by_date,
    filter_meetings_by_status,
    get_action_item_by_id,
    get_meeting_by_file_hash,
    get_meeting_details,
    save_action_items,
    save_complete_meeting,
    save_decisions,
    save_follow_ups,
    save_summary,
    save_transcript,
    search_action_items,
    search_meetings,
    sort_meetings,
    update_action_item,
    update_meeting,
)
from app.user_repository import (
    create_user,
    delete_user,
    get_user_by_email,
    get_user_by_id,
    update_user_preferred_language,
    update_user_profile,
)


def run_integration_test():
    temp_meeting_ids = []
    temp_user_ids = []

    try:
        # Step 12: Ensure tables, migrations, and indexes exist without losing records.
        create_tables()

        # Step 11: User management
        user = create_user(
            name="Keerthi Test",
            email="Keerthi.Integration@Example.com",
            preferred_language="te",
        )
        temp_user_ids.append(user["id"])
        assert user["email"] == "keerthi.integration@example.com"
        assert user["preferred_language"] == "te"

        assert get_user_by_id(user["id"])["name"] == "Keerthi Test"
        assert get_user_by_email("KEERTHI.INTEGRATION@example.com")["id"] == user["id"]

        # Duplicate email prevention (case-insensitive)
        try:
            create_user("Duplicate User", "keerthi.integration@example.com", "en")
            raise AssertionError("Expected DuplicateRecordError for duplicate email.")
        except DuplicateRecordError:
            pass

        updated_user = update_user_profile(
            user["id"],
            name="Keerthi Updated",
            preferred_language="ta",
        )
        assert updated_user["name"] == "Keerthi Updated"
        assert updated_user["preferred_language"] == "ta"

        lang_user = update_user_preferred_language(user["id"], "hi")
        assert lang_user["preferred_language"] == "hi"

        # Step 12: Create meetings, foreign keys, and duplicate file-hash prevention
        m1 = create_meeting(
            title="Alpha Sprint Planning",
            user_id=user["id"],
            meeting_date="2026-12-02 10:00:00",
            status="completed",
            file_hash="abc123def456",
        )
        temp_meeting_ids.append(m1["id"])

        m2 = create_meeting(
            title="Beta Architecture Review",
            user_id=user["id"],
            meeting_date="2026-12-10 15:30:00",
            status="processing",
        )
        temp_meeting_ids.append(m2["id"])

        m3 = create_meeting(
            title="Gamma Sprint Retro",
            user_id=user["id"],
            meeting_date="2026-12-18 11:00:00",
            status="completed",
        )
        temp_meeting_ids.append(m3["id"])

        assert get_meeting_by_file_hash("ABC123DEF456")["id"] == m1["id"]

        try:
            create_meeting(title="Duplicate Audio", file_hash="abc123def456")
            raise AssertionError("Expected DuplicateRecordError for duplicate file_hash.")
        except DuplicateRecordError:
            pass

        try:
            create_meeting(title="Bad User FK", user_id=99999999)
            raise AssertionError("Expected NotFoundError for non-existent user_id.")
        except NotFoundError:
            pass

        # Atomic complete meeting save & duplicate prevention
        sample_result = {
            "original_transcript": "Alice: Finish API endpoints by Friday.",
            "translated_transcript": "అలిస్: శుక్రవారం నాటికి API ఎండ్‌పాయింట్‌లను పూర్తి చేయండి.",
            "original_summary": "Sprint planning summary.",
            "translated_summary": "స్ప్రింట్ ప్రణాళిక సారాంశం.",
            "original_actions": {
                "action_items": [
                    {
                        "task": "Finish API endpoints",
                        "assigned_to": "Alice",
                        "deadline": "Friday",
                        "status": "pending",
                    },
                    {
                        "task": "Write database integration tests",
                        "assigned_to": "Bob",
                        "deadline": "Thursday",
                        "status": "in progress",
                    },
                ],
                "decisions": [{"decision": "Adopt FastAPI for backend APIs"}],
                "follow_up_items": [
                    {
                        "description": "Review test coverage",
                        "follow_up_date": "Monday",
                    }
                ],
            },
        }
        save_complete_meeting(m1["id"], sample_result, "te")

        save_action_items(
            m3["id"],
            [
                {
                    "task": "Verify API documentation",
                    "assigned_to": "Alice",
                    "deadline": "Tuesday",
                    "status": "completed",
                }
            ],
        )

        # Duplicate transcript / action item / decision / follow-up prevention
        for dup_fn in (
            lambda: save_transcript(m1["id"], "dup", "dup", "te"),
            lambda: save_summary(m1["id"], "dup", "dup", "te"),
            lambda: save_action_items(
                m1["id"],
                [{"task": "finish api endpoints", "assigned_to": "alice"}],
            ),
            lambda: save_decisions(m1["id"], ["adopt fastapi for backend apis"]),
            lambda: save_follow_ups(m1["id"], [{"description": "review test coverage"}]),
        ):
            try:
                dup_fn()
                raise AssertionError("Expected DuplicateRecordError.")
            except DuplicateRecordError:
                pass

        # Retrieval & updates
        details = get_meeting_details(m1["id"])
        assert details["meeting"]["title"] == "Alpha Sprint Planning"
        assert len(details["action_items"]) == 2
        assert len(details["decisions"]) == 1
        assert len(details["follow_ups"]) == 1

        first_action_id = details["action_items"][0]["id"]
        update_action_item(first_action_id, status="completed", deadline="Saturday")
        updated_action = get_action_item_by_id(first_action_id)
        assert updated_action["status"] == "completed"
        assert updated_action["deadline"] == "Saturday"

        # Step 10.9: Search action items
        by_task = [
            item
            for item in search_action_items(task="integration tests")
            if item["meeting_id"] in temp_meeting_ids
        ]
        assert len(by_task) == 1 and by_task[0]["assigned_to"] == "Bob"

        by_assignee = [
            item
            for item in search_action_items(assigned_to="Alice")
            if item["meeting_id"] in temp_meeting_ids
        ]
        assert len(by_assignee) == 2

        by_status = [
            item
            for item in search_action_items(assigned_to="Alice", status="completed")
            if item["meeting_id"] in temp_meeting_ids
        ]
        assert len(by_status) == 2

        # Step 10.10: Combined meeting filters
        combined = filter_meetings(
            title="Sprint",
            start_date="2026-12-01",
            end_date="2026-12-20",
            status="completed",
            user_id=user["id"],
            sort_by="title_asc",
        )
        assert [m["id"] for m in combined] == [m1["id"], m3["id"]]

        # Existing single-purpose search/filter/sort compatibility
        assert any(m["id"] == m2["id"] for m in search_meetings("Architecture"))
        assert any(m["id"] == m2["id"] for m in filter_meetings_by_status("processing"))
        assert any(m["id"] == m2["id"] for m in filter_meetings_by_date("2026-12-09", "2026-12-11"))
        assert len(sort_meetings("meeting_date")) >= 3

        update_meeting(m2["id"], title="Beta Architecture Final", status="completed")
        assert get_meeting_details(m2["id"])["meeting"]["status"] == "completed"

        # Delete meeting cascades all related records
        delete_meeting(m1["id"])
        temp_meeting_ids.remove(m1["id"])
        assert get_meeting_details(m1["id"]) is None

        # Invalid inputs raise ValidationError
        for bad_call in (
            lambda: search_action_items(),
            lambda: search_action_items(status="invalid"),
            lambda: filter_meetings(title=""),
            lambda: filter_meetings(start_date="2026-12-20", end_date="2026-12-01"),
            lambda: create_user("", "a@b.com"),
            lambda: create_user("Name", "bad-email"),
            lambda: update_user_preferred_language(user["id"], "xx"),
        ):
            try:
                bad_call()
                raise AssertionError("Expected ValidationError.")
            except ValidationError:
                pass

        print("SUCCESS: Complete Phase 5 database integration test passed!")

    finally:
        # Clean up only temporary test records
        for meeting_id in list(temp_meeting_ids):
            try:
                delete_meeting(meeting_id)
            except Exception:
                conn = get_connection()
                conn.execute("DELETE FROM meetings WHERE id = ?", (meeting_id,))
                conn.commit()
                conn.close()

        for user_id in list(temp_user_ids):
            try:
                delete_user(user_id)
            except Exception:
                conn = get_connection()
                conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
                conn.commit()
                conn.close()

        print("Temporary integration test records cleaned up.")


if __name__ == "__main__":
    run_integration_test()
