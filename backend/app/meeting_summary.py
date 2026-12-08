from app.groq_client import call_groq_with_retry, get_groq_client, redact_secrets

SUMMARY_MODEL = "openai/gpt-oss-120b"
MAX_SUMMARY_CHUNK_CHARS = 18000
SUMMARY_CHUNK_OVERLAP_CHARS = 400

_SUMMARY_SYSTEM_PROMPT = """
You are an AI meeting assistant.

Analyze the meeting transcript carefully.

Generate the following sections:

1. MEETING SUMMARY
Write a clear and concise summary.

2. KEY DISCUSSION POINTS
List the important topics discussed.

3. DECISIONS MADE
List only decisions explicitly confirmed in the transcript.
If none, write "No confirmed decisions."

4. ACTION ITEMS
Identify tasks assigned to participants.
Include the responsible person and deadline only
when explicitly mentioned.
Do not invent names or deadlines.

5. FOLLOW-UP ITEMS
Identify follow-up discussions or meetings.
Keep task deadlines separate from follow-up dates.

Do not invent information that is not present
in the transcript.
"""

_REDUCE_SYSTEM_PROMPT = """
You are an AI meeting assistant merging partial summaries from consecutive segments of one meeting.

Combine the segment summaries into ONE cohesive, deduplicated final report with these exact sections:

1. MEETING SUMMARY
2. KEY DISCUSSION POINTS
3. DECISIONS MADE
4. ACTION ITEMS
5. FOLLOW-UP ITEMS

Rules:
- Preserve every person's name, date, deadline, number, and responsibility accurately.
- Merge duplicate points, decisions, and tasks without repeating them.
- Keep task deadlines separate from follow-up dates.
- If no confirmed decisions exist across all segments, write "No confirmed decisions."
- Never invent information not present in the segment summaries.
"""


class MeetingSummaryError(Exception):
    """Raised when meeting summarization fails."""


def split_transcript_chunks(
    transcript,
    max_chars=MAX_SUMMARY_CHUNK_CHARS,
    overlap_chars=SUMMARY_CHUNK_OVERLAP_CHARS,
):
    """Split a long transcript into overlapping character-bounded segments."""

    cleaned = transcript.strip()
    if len(cleaned) <= max_chars:
        return [cleaned]

    chunks = []
    start = 0
    total_len = len(cleaned)

    while start < total_len:
        end = min(start + max_chars, total_len)
        if end < total_len:
            # Prefer splitting on paragraph, newline, or sentence boundary.
            split_at = cleaned.rfind("\n\n", start + max_chars // 2, end)
            if split_at == -1:
                split_at = cleaned.rfind("\n", start + max_chars // 2, end)
            if split_at == -1:
                split_at = cleaned.rfind(". ", start + max_chars // 2, end)
                if split_at != -1:
                    split_at += 1
            if split_at == -1:
                split_at = cleaned.rfind(" ", start + max_chars // 2, end)
            if split_at > start:
                end = split_at

        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= total_len:
            break

        next_start = max(end - overlap_chars, start + 1)
        start = next_start

    return chunks


def _run_summary_completion(client, system_prompt, user_content):
    response = call_groq_with_retry(
        lambda: client.chat.completions.create(
            model=SUMMARY_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            temperature=0.2,
            max_completion_tokens=2048,
        )
    )
    content = response.choices[0].message.content
    if not content or not content.strip():
        raise ValueError("The AI returned an empty summary.")
    return content.strip()


def generate_meeting_summary(transcript, max_chunk_chars=MAX_SUMMARY_CHUNK_CHARS):
    if not isinstance(transcript, str):
        raise ValueError("Transcript must be a string.")

    if not transcript.strip():
        raise ValueError("Transcript cannot be empty.")

    try:
        client = get_groq_client()
        chunks = split_transcript_chunks(transcript, max_chars=max_chunk_chars)

        if len(chunks) == 1:
            summary = _run_summary_completion(
                client,
                _SUMMARY_SYSTEM_PROMPT,
                f"Meeting transcript:\n\n{chunks[0]}",
            )
            return {
                "model": SUMMARY_MODEL,
                "summary": summary,
                "chunks_processed": 1,
            }

        partial_summaries = []
        for idx, chunk in enumerate(chunks, 1):
            partial = _run_summary_completion(
                client,
                _SUMMARY_SYSTEM_PROMPT,
                f"Meeting transcript segment {idx} of {len(chunks)}:\n\n{chunk}",
            )
            partial_summaries.append(f"--- Segment {idx} Summary ---\n{partial}")

        combined_partials = "\n\n".join(partial_summaries)
        # If combined partials itself exceeds max_chunk_chars, reduce hierarchically.
        while len(combined_partials) > max_chunk_chars and len(partial_summaries) > 1:
            grouped = []
            for i in range(0, len(partial_summaries), 3):
                batch = "\n\n".join(partial_summaries[i : i + 3])
                grouped.append(
                    _run_summary_completion(
                        client,
                        _REDUCE_SYSTEM_PROMPT,
                        f"Segment summaries to merge:\n\n{batch}",
                    )
                )
            partial_summaries = grouped
            combined_partials = "\n\n".join(partial_summaries)

        final_summary = _run_summary_completion(
            client,
            _REDUCE_SYSTEM_PROMPT,
            f"Segment summaries to merge:\n\n{combined_partials}",
        )

        return {
            "model": SUMMARY_MODEL,
            "summary": final_summary,
            "chunks_processed": len(chunks),
        }

    except ValueError:
        raise

    except Exception as error:
        raise MeetingSummaryError(
            f"Meeting summarization failed: "
            f"{type(error).__name__}: {redact_secrets(str(error))}"
        ) from error
