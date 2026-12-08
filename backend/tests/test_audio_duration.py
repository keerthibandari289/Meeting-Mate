import tempfile
import unittest
import wave
from pathlib import Path

from app.audio_duration import wav_duration_minutes


class AudioDurationTests(unittest.TestCase):
    def test_90_seconds_is_one_and_a_half_minutes(self):
        sample_rate = 8000

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.wav"
            with wave.open(str(path), "wb") as audio:
                audio.setnchannels(1)
                audio.setsampwidth(1)
                audio.setframerate(sample_rate)
                audio.writeframes(b"\x80" * (sample_rate * 90))

            self.assertAlmostEqual(wav_duration_minutes(path), 1.5)