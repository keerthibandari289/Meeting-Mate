
from app.meeting_repository import get_meeting_details

MEETING_ID = 2


def test_meeting_retrieval():

    print("Starting meeting retrieval test...")

    result = get_meeting_details(MEETING_ID)

    if result is None:
        print("Meeting not found!")
        return

    print("\nMEETING DETAILS:")
    print(result["meeting"])

    print("\nORIGINAL TRANSCRIPT:")
    if result["transcript"]:
        print(result["transcript"]["original_transcript"])

    print("\nTRANSLATED TRANSCRIPT:")
    if result["transcript"]:
        print(result["transcript"]["translated_transcript"])

    print("\nORIGINAL SUMMARY:")
    if result["summary"]:
        print(result["summary"]["original_summary"])

    print("\nTRANSLATED SUMMARY:")
    if result["summary"]:
        print(result["summary"]["translated_summary"])

    print("\nACTION ITEMS:")
    for item in result["action_items"]:
        print(dict(item))

    print("\nDECISIONS:")
    for item in result["decisions"]:
        print(dict(item))

    print("\nFOLLOW-UP ITEMS:")
    for item in result["follow_ups"]:
        print(dict(item))

    print("\nMEETING RETRIEVAL SUCCESSFUL!")


if __name__ == "__main__":
    test_meeting_retrieval()
