import wave


def wav_duration_minutes(file_path):
    with wave.open(str(file_path), "rb") as audio:
        frames = audio.getnframes()
        frames_per_second = audio.getframerate()

    if frames_per_second <= 0:
        raise ValueError("The WAV file has an invalid sample rate.")

    return frames / frames_per_second / 60