
from app.action_extractor import extract_meeting_actions


SAMPLE_TRANSCRIPT = """
Manager: Good morning, everyone. Today we need to discuss the progress
of our Meeting Mate project.

Manager: First, we need to complete the frontend dashboard.
Bhumika: I will complete the dashboard design and React components by Wednesday.

Manager: Rahul, please work on the Python backend APIs.
Rahul: I will complete the upload API and transcription API by Thursday.

Manager: Keerthi, please integrate the Groq API and implement meeting summaries.
Keerthi: I will finish the AI integration by Friday.

Manager: We have decided to use React for the frontend,
Python for the backend, and SQLite for the database.

Manager: Bhumika, please prepare the project documentation by Saturday.
Bhumika: Sure, I will complete it.

Manager: We should review everyone's progress next Monday.
Rahul: Yes, let's schedule our next meeting for Monday.

Manager: Thank you, everyone. That concludes today's meeting.
"""
def main():

    print("Starting action extraction test...")

    try:

        result = extract_meeting_actions(SAMPLE_TRANSCRIPT)

        print("\nACTION EXTRACTION SUCCESSFUL")

        print("\nACTION ITEMS:\n")

        for item in result["action_items"]:
            print("Task:", item["task"])
            print("Assigned to:", item["assigned_to"])
            print("Deadline:", item["deadline"])
            print("Status:", item["status"])
            print("-" * 40)

        print("\nDECISIONS:\n")

        for decision in result["decisions"]:
            print("-", decision["decision"])

        print("\nFOLLOW-UP ITEMS:\n")

        for item in result["follow_up_items"]:
            print("Description:", item["description"])
            print("Follow-up date:", item["follow_up_date"])

        print("\nNEXT MEETING:\n")
        print(result["next_meeting"])

    except Exception as error:

        print("\nACTION EXTRACTION FAILED")
        print(type(error).__name__, error)


if __name__ == "__main__":
    main()
