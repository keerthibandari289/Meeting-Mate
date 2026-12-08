
import unittest

from app.audio_formats import (
    get_audio_format,
    validate_audio_signature,
    UnsupportedAudioFormat,
)


class AudioFormatTests(unittest.TestCase):

    def test_supported_formats(self):
        formats = {
            "meeting.wav": "WAV",
            "meeting.mp3": "MP3",
            "meeting.m4a": "M4A",
            "meeting.mp4": "MP4",
            "meeting.flac": "FLAC",
            "meeting.ogg": "OGG",
            "meeting.webm": "WEBM",
            "meeting.mpeg": "MPEG",
            "meeting.mpga": "MPGA",
        }

        for filename, expected in formats.items():
            with self.subTest(filename=filename):
                self.assertEqual(
                    get_audio_format(filename),
                    expected
                )

    def test_uppercase_extension(self):
        self.assertEqual(
            get_audio_format("MEETING.MP3"),
            "MP3"
        )

    def test_unsupported_format(self):
        with self.assertRaises(UnsupportedAudioFormat):
            get_audio_format("meeting.txt")

    def test_valid_wav_signature(self):
        header = b"RIFF" + b"\x00" * 4 + b"WAVE"

        self.assertEqual(
            validate_audio_signature("meeting.wav", header),
            "WAV"
        )

    def test_valid_mp3_signature(self):
        header = b"ID3" + b"\x00" * 20

        self.assertEqual(
            validate_audio_signature("meeting.mp3", header),
            "MP3"
        )

    def test_valid_flac_signature(self):
        self.assertEqual(
            validate_audio_signature("meeting.flac", b"fLaC"),
            "FLAC"
        )

    def test_invalid_signature(self):
        with self.assertRaises(UnsupportedAudioFormat):
            validate_audio_signature(
                "meeting.wav",
                b"NOT_A_WAV_FILE"
            )


if __name__ == "__main__":
    unittest.main()
