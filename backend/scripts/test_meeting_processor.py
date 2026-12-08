
from app.meeting_processor import process_meeting

AUDIO_FILE = "sample_meeting.wav"
TARGET_LANGUAGE = "te"

print("Starting Meeting Mate integration test...")

try:
    result = process_meeting(
        AUDIO_FILE,
        TARGET_LANGUAGE
    )

    print("\nMEETING PROCESSING SUCCESSFUL")

    print("\nORIGINAL TRANSCRIPT:")
    print(result["original_transcript"])

    print("\nTRANSLATED TRANSCRIPT:")
    print(result["translated_transcript"])

    print("\nORIGINAL SUMMARY:")
    print(result["original_summary"])

    print("\nTRANSLATED SUMMARY:")
    print(result["translated_summary"])

    print("\nORIGINAL ACTIONS:")
    print(result["original_actions"])

    print("\nTRANSLATED ACTIONS:")
    print(result["translated_actions"])

except Exception as error:
    print("\nMEETING PROCESSING FAILED")
    print(type(error).__name__, error)
