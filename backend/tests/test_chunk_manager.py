
import unittest

from app.chunk_manager import ChunkManager


class ChunkManagerTests(unittest.TestCase):

    def setUp(self):
        self.manager = ChunkManager(max_attempts=3)

        self.audio_chunks = [
            {
                "chunk_number": 1,
                "file_path": "chunk_0001.wav",
                "start_seconds": 0,
                "end_seconds": 300
            },
            {
                "chunk_number": 2,
                "file_path": "chunk_0002.wav",
                "start_seconds": 295,
                "end_seconds": 595
            },
            {
                "chunk_number": 3,
                "file_path": "chunk_0003.wav",
                "start_seconds": 590,
                "end_seconds": 700
            }
        ]

        self.manager.add_chunks(self.audio_chunks)

    def test_chunks_are_registered(self):
        self.assertEqual(len(self.manager.chunks), 3)

        for chunk in self.manager.chunks:
            self.assertEqual(chunk["status"], "pending")

    def test_unique_chunk_ids(self):
        ids = [
            chunk["chunk_id"]
            for chunk in self.manager.chunks
        ]

        self.assertEqual(len(ids), len(set(ids)))

    def test_next_pending_chunk(self):
        chunk = self.manager.get_next_pending()

        self.assertEqual(chunk["chunk_number"], 1)

    def test_complete_chunk(self):
        chunk = self.manager.get_next_pending()

        self.manager.mark_processing(chunk["chunk_id"])

        self.manager.mark_completed(
            chunk["chunk_id"],
            "The meeting started at 10 AM."
        )

        self.assertEqual(chunk["status"], "completed")
        self.assertEqual(chunk["attempts"], 1)

    def test_failed_chunk_retry(self):
        chunk = self.manager.get_next_pending()

        self.manager.mark_processing(chunk["chunk_id"])
        self.manager.mark_failed(
            chunk["chunk_id"],
            "Temporary transcription error"
        )

        retried = self.manager.retry_failed()

        self.assertEqual(len(retried), 1)
        self.assertEqual(chunk["status"], "pending")

    def test_retry_limit(self):
        chunk = self.manager.get_next_pending()

        for attempt in range(3):
            self.manager.mark_processing(chunk["chunk_id"])
            self.manager.mark_failed(
                chunk["chunk_id"],
                "Transcription failed"
            )

            if attempt < 2:
                self.manager.retry_failed()

        self.assertEqual(chunk["status"], "failed")
        self.assertEqual(chunk["attempts"], 3)

    def test_progress_tracking(self):
        progress = self.manager.get_progress()

        self.assertEqual(progress["total"], 3)
        self.assertEqual(progress["pending"], 3)
        self.assertEqual(progress["completed"], 0)
        self.assertEqual(progress["percentage"], 0)

    def test_ordered_transcripts(self):
        for chunk in reversed(self.manager.chunks):

            self.manager.mark_processing(chunk["chunk_id"])

            self.manager.mark_completed(
                chunk["chunk_id"],
                f"Transcript {chunk['chunk_number']}"
            )

        transcripts = self.manager.get_ordered_transcripts()

        self.assertEqual(
            transcripts,
            [
                "Transcript 1",
                "Transcript 2",
                "Transcript 3"
            ]
        )

    def test_incomplete_transcripts_rejected(self):
        with self.assertRaises(ValueError):
            self.manager.get_ordered_transcripts()


if __name__ == "__main__":
    unittest.main()
