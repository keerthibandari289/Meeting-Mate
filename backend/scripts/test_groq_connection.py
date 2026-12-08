
from app.groq_client import get_groq_client


def test_connection():

    try:
        client = get_groq_client()

        print("Connecting to Groq Cloud...")

        models = client.models.list()

        print("\nGroq connection successful!")
        print("\nAvailable Whisper models:")

        whisper_models = [
            "whisper-large-v3",
            "whisper-large-v3-turbo"
        ]

        available_ids = {
            model.id for model in models.data
        }

        for model_id in whisper_models:

            if model_id in available_ids:
                print(f"Available: {model_id}")
            else:
                print(f"Not listed: {model_id}")

    except Exception as error:

        print("\nGroq connection failed.")
        print("Error:", type(error).__name__)
        print("Details:", str(error))


if __name__ == "__main__":
    test_connection()
