
import uuid


VALID_STATUSES = {
    "pending",
    "processing",
    "completed",
    "failed"
}


class ChunkManager:

    def __init__(self, max_attempts=3):
        if max_attempts < 1:
            raise ValueError("Maximum attempts must be at least 1.")

        self.max_attempts = max_attempts
        self.chunks = []

    def add_chunks(self, audio_chunks):

        for audio in audio_chunks:

            record = {
                "chunk_id": str(uuid.uuid4()),
                "chunk_number": audio["chunk_number"],
                "file_path": audio["file_path"],
                "start_seconds": audio["start_seconds"],
                "end_seconds": audio["end_seconds"],
                "status": "pending",
                "attempts": 0,
                "transcript": None,
                "error": None
            }

            self.chunks.append(record)

        return self.chunks

    def get_chunk(self, chunk_id):

        for chunk in self.chunks:
            if chunk["chunk_id"] == chunk_id:
                return chunk

        raise ValueError("Chunk not found.")

    def get_next_pending(self):

        pending = [
            chunk for chunk in self.chunks
            if chunk["status"] == "pending"
        ]

        return min(
            pending,
            key=lambda chunk: chunk["chunk_number"],
            default=None
        )

    def mark_processing(self, chunk_id):

        chunk = self.get_chunk(chunk_id)

        if chunk["status"] != "pending":
            raise ValueError("Only pending chunks can be processed.")

        if chunk["attempts"] >= self.max_attempts:
            raise ValueError("Maximum attempts reached.")

        chunk["status"] = "processing"
        chunk["attempts"] += 1

        return chunk

    def mark_completed(self, chunk_id, transcript):

        chunk = self.get_chunk(chunk_id)

        if chunk["status"] != "processing":
            raise ValueError("Chunk is not being processed.")

        if not isinstance(transcript, str) or not transcript.strip():
            raise ValueError("Transcript cannot be empty.")

        chunk["status"] = "completed"
        chunk["transcript"] = transcript.strip()
        chunk["error"] = None

        return chunk

    def mark_failed(self, chunk_id, error):

        chunk = self.get_chunk(chunk_id)

        if chunk["status"] != "processing":
            raise ValueError("Chunk is not being processed.")

        chunk["status"] = "failed"
        chunk["error"] = str(error)

        return chunk

    def retry_failed(self):

        retried = []

        for chunk in self.chunks:

            if (
                chunk["status"] == "failed"
                and chunk["attempts"] < self.max_attempts
            ):
                chunk["status"] = "pending"
                chunk["error"] = None
                retried.append(chunk)

        return retried

    def get_progress(self):

        total = len(self.chunks)

        completed = sum(
            chunk["status"] == "completed"
            for chunk in self.chunks
        )

        failed = sum(
            chunk["status"] == "failed"
            for chunk in self.chunks
        )

        processing = sum(
            chunk["status"] == "processing"
            for chunk in self.chunks
        )

        pending = sum(
            chunk["status"] == "pending"
            for chunk in self.chunks
        )

        return {
            "total": total,
            "completed": completed,
            "failed": failed,
            "processing": processing,
            "pending": pending,
            "percentage": round(
                completed / total * 100, 2
            ) if total else 0
        }

    def get_ordered_transcripts(self):

        ordered = sorted(
            self.chunks,
            key=lambda chunk: chunk["chunk_number"]
        )

        if any(
            chunk["status"] != "completed"
            for chunk in ordered
        ):
            raise ValueError(
                "All chunks must be completed first."
            )

        return [
            chunk["transcript"]
            for chunk in ordered
        ]
