
import tempfile
import unittest
import wave

from pathlib import Path

from app.audio_segmentation import (
    DEFAULT_MAX_CHUNK_BYTES,
    WAV_HEADER_BYTES,
    split_wav,
)


class AudioSegmentationTests(unittest.TestCase):

    def create_sample_wav(self, path):

        sample_rate = 8000
        duration_seconds = 2.25

        with wave.open(str(path), "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(1)
            audio.setframerate(sample_rate)

            audio.writeframes(
                b"\x80" * (sample_rate * int(duration_seconds))
                + b"\x80" * 2000
            )

    def test_split_wav_with_overlap(self):

        with tempfile.TemporaryDirectory() as folder:

            input_path = Path(folder) / "meeting.wav"
            output_dir = Path(folder) / "chunks"

            self.create_sample_wav(input_path)

            chunks = split_wav(
                input_path,
                output_dir,
                max_chunk_bytes=8000 + WAV_HEADER_BYTES,
                overlap_seconds=0.25
            )

            self.assertEqual(len(chunks), 3)

            self.assertAlmostEqual(
                chunks[0]["start_seconds"], 0
            )

            self.assertAlmostEqual(
                chunks[1]["start_seconds"], 0.75
            )

            self.assertAlmostEqual(
                chunks[2]["start_seconds"], 1.5
            )

            for chunk in chunks:
                self.assertTrue(
                    Path(chunk["file_path"]).exists()
                )

    def test_chunk_size_limit(self):

        with tempfile.TemporaryDirectory() as folder:

            input_path = Path(folder) / "meeting.wav"
            output_dir = Path(folder) / "chunks"

            self.create_sample_wav(input_path)

            chunks = split_wav(
                input_path,
                output_dir,
                max_chunk_bytes=8000,
                overlap_seconds=0.25
            )

            for chunk in chunks:
                actual_size = Path(chunk["file_path"]).stat().st_size
                self.assertEqual(chunk["size_bytes"], actual_size)
                self.assertLessEqual(actual_size, 8000)

    def test_default_max_chunk_bytes_targets_18mb_below_20mb_limit(self):
        self.assertEqual(DEFAULT_MAX_CHUNK_BYTES, 18_000_000)

    def test_missing_input_file(self):

        with tempfile.TemporaryDirectory() as folder:

            with self.assertRaises(FileNotFoundError):
                split_wav(
                    Path(folder) / "missing.wav",
                    Path(folder) / "chunks"
                )

    def test_invalid_overlap(self):

        with tempfile.TemporaryDirectory() as folder:

            input_path = Path(folder) / "meeting.wav"
            self.create_sample_wav(input_path)

            with self.assertRaises(ValueError):
                split_wav(
                    input_path,
                    Path(folder) / "chunks",
                    max_chunk_bytes=8000,
                    overlap_seconds=5
                )


if __name__ == "__main__":
    unittest.main()
