
from app.translation import translate_text

# Select one language for testing
TARGET_LANGUAGE = "ta"

SAMPLE_TEXT = """
The project team discussed the application development.
The frontend will be developed using React.
The backend will be developed using Python.
The team will review the progress next Monday.
"""

print("Starting translation test...")
print("Target language:", TARGET_LANGUAGE)

try:
    result = translate_text(SAMPLE_TEXT, TARGET_LANGUAGE)

    print("\nTRANSLATION SUCCESSFUL")
    print("Target language:", result["target_language"])
    print("\nTRANSLATED TEXT:")
    print(result["translated_text"])

except Exception as error:
    print("\nTRANSLATION FAILED")
    print(error)
