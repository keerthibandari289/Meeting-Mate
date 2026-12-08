import re

_CLEAN_WORD_RE = re.compile(r"[^\w]+", re.UNICODE)


def _normalize_word(word):
    return _CLEAN_WORD_RE.sub("", word).lower()


def _find_word_overlap(prev_words, next_words, max_overlap_words=40, min_overlap_words=2):
    """Return how many leading words in next_words overlap the tail of prev_words."""

    max_candidate = min(len(prev_words), len(next_words), max_overlap_words)
    if max_candidate < min_overlap_words:
        return 0

    prev_norm = [_normalize_word(w) for w in prev_words]
    next_norm = [_normalize_word(w) for w in next_words]

    for overlap in range(max_candidate, min_overlap_words - 1, -1):
        prev_slice = prev_norm[-overlap:]
        next_slice = next_norm[:overlap]
        if any(not w for w in prev_slice) or any(not w for w in next_slice):
            continue
        if prev_slice == next_slice:
            return overlap

    return 0


def merge_chunk_transcripts(ordered_transcripts, max_overlap_words=40):
    """Merge ordered chunk transcripts while removing duplicated overlap phrases."""

    if not isinstance(ordered_transcripts, list):
        raise ValueError("ordered_transcripts must be a list.")

    merged_words = []

    for piece in ordered_transcripts:
        if not isinstance(piece, str):
            raise ValueError("Each chunk transcript must be a string.")
        words = piece.strip().split()
        if not words:
            continue

        if not merged_words:
            merged_words.extend(words)
            continue

        overlap = _find_word_overlap(
            merged_words,
            words,
            max_overlap_words=max_overlap_words,
        )
        merged_words.extend(words[overlap:])

    return " ".join(merged_words)


def merge_chunk_segments(chunk_results):
    """Adjust segment timestamps by chunk start offset and remove duplicate overlap segments."""

    merged_segments = []

    for chunk in chunk_results:
        offset = float(chunk.get("start_seconds") or 0.0)
        segments = chunk.get("segments") or []

        for seg in segments:
            text = (seg.get("text") or "").strip()
            if not text:
                continue

            start = round(float(seg.get("start") or 0.0) + offset, 3)
            end = round(float(seg.get("end") or 0.0) + offset, 3)

            if merged_segments:
                prev = merged_segments[-1]
                prev_norm = " ".join(_normalize_word(w) for w in prev["text"].split() if _normalize_word(w))
                curr_norm = " ".join(_normalize_word(w) for w in text.split() if _normalize_word(w))
                # Skip duplicate segments emitted in the overlap window.
                if start < prev["end"] and (
                    curr_norm == prev_norm
                    or (curr_norm and curr_norm in prev_norm)
                ):
                    continue

            merged_segments.append(
                {
                    "start": start,
                    "end": end,
                    "text": text,
                }
            )

    return merged_segments
