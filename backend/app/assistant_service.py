from collections import OrderedDict
from datetime import datetime
import json
import logging
import re
import threading
import uuid

from app.database import DatabaseError, ValidationError, get_connection
from app.groq_client import (
    call_groq_with_retry,
    get_groq_client,
    get_tpm_pacer,
    is_rate_limit_error,
    redact_secrets,
)
from app.language_config import SUPPORTED_LANGUAGES, get_language_name

logger = logging.getLogger(__name__)

ASSISTANT_MODEL = "openai/gpt-oss-120b"
MAX_QUESTION_CHARS = 2000
MAX_CONTEXT_CHARS = 9500
MAX_HISTORY_MESSAGES = 6
MAX_USERS_IN_MEMORY = 256
MAX_CONVERSATIONS_PER_USER = 20
NOT_FOUND_MESSAGE = "I couldn't find this information in your stored meetings."

_MONTH_LOOKUP = {
    "january": 1,
    "jan": 1,
    "february": 2,
    "feb": 2,
    "march": 3,
    "mar": 3,
    "april": 4,
    "apr": 4,
    "may": 5,
    "june": 6,
    "jun": 6,
    "july": 7,
    "jul": 7,
    "august": 8,
    "aug": 8,
    "september": 9,
    "sept": 9,
    "sep": 9,
    "october": 10,
    "oct": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
}

_STOPWORDS = {
    "a",
    "about",
    "all",
    "an",
    "and",
    "any",
    "are",
    "as",
    "at",
    "be",
    "been",
    "both",
    "but",
    "by",
    "can",
    "compare",
    "could",
    "did",
    "do",
    "does",
    "during",
    "earliest",
    "find",
    "first",
    "for",
    "from",
    "get",
    "give",
    "had",
    "has",
    "have",
    "how",
    "i",
    "in",
    "into",
    "is",
    "it",
    "its",
    "last",
    "latest",
    "list",
    "made",
    "me",
    "meeting",
    "meetings",
    "most",
    "my",
    "of",
    "on",
    "or",
    "our",
    "overview",
    "please",
    "previous",
    "recent",
    "regarding",
    "show",
    "summarize",
    "summary",
    "tell",
    "that",
    "the",
    "their",
    "them",
    "there",
    "these",
    "they",
    "this",
    "those",
    "to",
    "two",
    "us",
    "versus",
    "vs",
    "was",
    "we",
    "were",
    "what",
    "when",
    "where",
    "which",
    "who",
    "why",
    "will",
    "with",
    "you",
    "your",
}

_GENERIC_DOMAIN_TOKENS = {
    "action",
    "actions",
    "activities",
    "activity",
    "agreed",
    "assigned",
    "confirmed",
    "decided",
    "decision",
    "decisions",
    "difference",
    "differences",
    "discuss",
    "discussed",
    "discussion",
    "follow",
    "followup",
    "followups",
    "important",
    "item",
    "items",
    "key",
    "mentioned",
    "notes",
    "pending",
    "point",
    "points",
    "project",
    "recent",
    "recorded",
    "said",
    "stored",
    "suggested",
    "suggestion",
    "suggestions",
    "talked",
    "task",
    "tasks",
    "topic",
    "topics",
    "transcript",
    "transcripts",
}

_TOKEN_RE = re.compile(r"[0-9A-Za-z\u0080-\uffff]{2,}")
_YEAR_RE = re.compile(r"\b(20[0-3]\d)\b")

_CONVERSATION_LOCK = threading.Lock()
_CONVERSATION_STORE: OrderedDict[int, OrderedDict[str, list[dict]]] = OrderedDict()


class AssistantError(RuntimeError):
    """Raised when AI assistant upstream processing fails."""

    def __init__(self, message: str, *, is_rate_limit: bool = False):
        super().__init__(message)
        self.is_rate_limit = is_rate_limit


def _normalize_conversation_id(conversation_id: str | None) -> str:
    if isinstance(conversation_id, str) and conversation_id.strip():
        cleaned = re.sub(r"[^a-zA-Z0-9_-]", "", conversation_id.strip())
        if cleaned:
            return cleaned[:64]
    return f"conv-{uuid.uuid4().hex[:16]}"


def _get_conversation_history(user_id: int, conversation_id: str) -> list[dict]:
    with _CONVERSATION_LOCK:
        user_convs = _CONVERSATION_STORE.get(user_id)
        if not user_convs or conversation_id not in user_convs:
            return []
        user_convs.move_to_end(conversation_id)
        _CONVERSATION_STORE.move_to_end(user_id)
        return list(user_convs[conversation_id])


def _append_conversation_turn(
    user_id: int,
    conversation_id: str,
    user_message: str,
    assistant_answer: str,
) -> None:
    with _CONVERSATION_LOCK:
        user_convs = _CONVERSATION_STORE.get(user_id)
        if user_convs is None:
            user_convs = OrderedDict()
            _CONVERSATION_STORE[user_id] = user_convs
            while len(_CONVERSATION_STORE) > MAX_USERS_IN_MEMORY:
                _CONVERSATION_STORE.popitem(last=False)
        else:
            _CONVERSATION_STORE.move_to_end(user_id)

        history = user_convs.get(conversation_id, [])
        history.append({"role": "user", "content": user_message})
        history.append({"role": "assistant", "content": assistant_answer})
        user_convs[conversation_id] = history[-MAX_HISTORY_MESSAGES:]
        user_convs.move_to_end(conversation_id)
        while len(user_convs) > MAX_CONVERSATIONS_PER_USER:
            user_convs.popitem(last=False)


def clear_conversation_history(user_id: int, conversation_id: str | None = None) -> None:
    with _CONVERSATION_LOCK:
        user_convs = _CONVERSATION_STORE.get(user_id)
        if not user_convs:
            return
        if conversation_id:
            cleaned = _normalize_conversation_id(conversation_id)
            user_convs.pop(cleaned, None)
        else:
            user_convs.clear()


def _parse_json_list(raw_value: str | None) -> list:
    if not raw_value:
        return []
    try:
        parsed = json.loads(raw_value)
        return parsed if isinstance(parsed, list) else []
    except (json.JSONDecodeError, TypeError):
        return []


def _parse_date_month_year(raw_date: str | None) -> tuple[int | None, int | None]:
    if not raw_date:
        return None, None
    text = str(raw_date).strip()
    m = re.search(r"(\d{4})-(\d{2})", text)
    if m:
        return int(m.group(2)), int(m.group(1))
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d %B %Y", "%d %b %Y"):
        try:
            dt = datetime.strptime(text[:19], fmt)
            return dt.month, dt.year
        except ValueError:
            continue
    return None, None


def _truncate_clean(text: str | None, max_chars: int) -> str:
    if not isinstance(text, str):
        return ""
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_chars:
        return cleaned
    clipped = cleaned[: max(0, max_chars - 3)].rsplit(" ", 1)[0]
    return f"{clipped or cleaned[: max(0, max_chars - 3)]}..."


def _extract_relevant_excerpts(
    transcript_text: str | None,
    query_tokens: set[str],
    window_chars: int = 480,
    max_windows: int = 2,
) -> list[str]:
    if not isinstance(transcript_text, str) or not transcript_text.strip():
        return []
    normalized = " ".join(transcript_text.split())
    if len(normalized) <= window_chars:
        return [normalized]

    lowered = normalized.lower()
    hit_positions = []
    for token in sorted(query_tokens, key=len, reverse=True):
        start = 0
        while len(hit_positions) < 20:
            idx = lowered.find(token, start)
            if idx == -1:
                break
            hit_positions.append(idx)
            start = idx + len(token)

    if not hit_positions:
        return [_truncate_clean(normalized, window_chars)]

    hit_positions.sort()
    windows = []
    used_ranges = []
    half = window_chars // 2

    for pos in hit_positions:
        if len(windows) >= max_windows:
            break
        w_start = max(0, pos - half)
        w_end = min(len(normalized), w_start + window_chars)
        if w_start > 0:
            space_idx = normalized.find(" ", w_start)
            if space_idx != -1 and space_idx - w_start < 30:
                w_start = space_idx + 1
        if w_end < len(normalized):
            space_idx = normalized.rfind(" ", w_start, w_end)
            if space_idx > w_start + 40:
                w_end = space_idx

        overlaps = any(
            not (w_end <= u_start or w_start >= u_end)
            for u_start, u_end in used_ranges
        )
        if overlaps:
            continue

        used_ranges.append((w_start, w_end))
        snippet = normalized[w_start:w_end].strip()
        if w_start > 0:
            snippet = f"...{snippet}"
        if w_end < len(normalized):
            snippet = f"{snippet}..."
        windows.append(snippet)

    return windows or [_truncate_clean(normalized, window_chars)]


def _analyze_question(question: str, history: list[dict]) -> dict:
    raw_lower = question.lower()
    all_tokens = [tok.lower() for tok in _TOKEN_RE.findall(question)]

    month_numbers = {
        _MONTH_LOOKUP[tok]
        for tok in all_tokens
        if tok in _MONTH_LOOKUP
    }
    year_strings = set(_YEAR_RE.findall(question))

    topic_tokens = {
        tok
        for tok in all_tokens
        if tok not in _STOPWORDS
        and tok not in _GENERIC_DOMAIN_TOKENS
        and tok not in _MONTH_LOOKUP
        and tok not in year_strings
    }

    is_comparison = bool(
        re.search(r"\b(compare|comparison|difference|versus|vs|between)\b", raw_lower)
        or ("two" in all_tokens and ("meeting" in all_tokens or "meetings" in all_tokens))
    )
    is_overview = bool(
        re.search(
            r"\b(summarize|summary|overview|all meetings|previous meetings|last meeting|latest meeting|most recent)\b",
            raw_lower,
        )
    )
    is_latest = bool(re.search(r"\b(last|latest|most recent|newest)\b", raw_lower))
    wants_action_items = bool(
        re.search(r"\b(task|tasks|action item|action items|assigned|pending|deadline|responsibilit)\w*\b", raw_lower)
    )
    wants_decisions = bool(
        re.search(r"\b(decision|decisions|decided|agreed|confirmed|suggestion|suggestions|suggested)\b", raw_lower)
    )
    wants_follow_ups = bool(
        re.search(r"\b(follow[- ]?up|followups|next meeting)\b", raw_lower)
    )
    wants_mine = bool(
        re.search(r"\b(assigned to me|my task|my tasks|my action|for me)\b", raw_lower)
    )

    history_tokens = set()
    if not topic_tokens and history:
        for turn in history[-2:]:
            for tok in _TOKEN_RE.findall(turn.get("content", "")):
                tl = tok.lower()
                if tl not in _STOPWORDS and tl not in _GENERIC_DOMAIN_TOKENS:
                    history_tokens.add(tl)

    return {
        "raw_lower": raw_lower,
        "topic_tokens": topic_tokens,
        "history_tokens": history_tokens,
        "match_tokens": topic_tokens or history_tokens,
        "month_numbers": month_numbers,
        "year_strings": year_strings,
        "is_comparison": is_comparison,
        "is_overview": is_overview,
        "is_latest": is_latest,
        "wants_action_items": wants_action_items,
        "wants_decisions": wants_decisions,
        "wants_follow_ups": wants_follow_ups,
        "wants_mine": wants_mine,
    }


def _load_user_meeting_corpus(user_id: int, target_language: str) -> tuple[str | None, list[dict]]:
    """Fetch strictly user-owned meeting data across existing SQLite tables."""
    connection = get_connection()
    try:
        cursor = connection.cursor()
        user_row = cursor.execute(
            "SELECT id, name FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        user_name = user_row["name"] if user_row else None

        meeting_rows = cursor.execute(
            """
            SELECT id, user_id, title, meeting_date, status, created_at
            FROM meetings
            WHERE user_id = ?
            ORDER BY COALESCE(meeting_date, created_at) DESC, id DESC
            """,
            (user_id,),
        ).fetchall()
        if not meeting_rows:
            return user_name, []

        meetings_by_id: OrderedDict[int, dict] = OrderedDict()
        meeting_ids = []
        for row in meeting_rows:
            mid = row["id"]
            meeting_ids.append(mid)
            meetings_by_id[mid] = {
                "meeting_id": mid,
                "title": row["title"],
                "meeting_date": str(row["meeting_date"] or row["created_at"] or ""),
                "status": row["status"],
                "transcript": "",
                "summary": "",
                "action_items": [],
                "decisions": [],
                "follow_ups": [],
                "translation": None,
                "suggestions": [],
            }

        placeholders = ", ".join("?" for _ in meeting_ids)

        for row in cursor.execute(
            f"""
            SELECT meeting_id, original_transcript, translated_transcript
            FROM transcripts
            WHERE meeting_id IN ({placeholders})
            ORDER BY id ASC
            """,
            meeting_ids,
        ).fetchall():
            item = meetings_by_id[row["meeting_id"]]
            item["transcript"] = row["original_transcript"] or row["translated_transcript"] or ""

        for row in cursor.execute(
            f"""
            SELECT meeting_id, original_summary, translated_summary
            FROM summaries
            WHERE meeting_id IN ({placeholders})
            ORDER BY id ASC
            """,
            meeting_ids,
        ).fetchall():
            item = meetings_by_id[row["meeting_id"]]
            item["summary"] = row["original_summary"] or row["translated_summary"] or ""

        for row in cursor.execute(
            f"""
            SELECT meeting_id, task, assigned_to, deadline, status
            FROM action_items
            WHERE meeting_id IN ({placeholders})
            ORDER BY id ASC
            """,
            meeting_ids,
        ).fetchall():
            meetings_by_id[row["meeting_id"]]["action_items"].append(dict(row))

        for row in cursor.execute(
            f"""
            SELECT meeting_id, decision
            FROM decisions
            WHERE meeting_id IN ({placeholders})
            ORDER BY id ASC
            """,
            meeting_ids,
        ).fetchall():
            meetings_by_id[row["meeting_id"]]["decisions"].append(row["decision"])

        for row in cursor.execute(
            f"""
            SELECT meeting_id, description, follow_up_date
            FROM follow_ups
            WHERE meeting_id IN ({placeholders})
            ORDER BY id ASC
            """,
            meeting_ids,
        ).fetchall():
            meetings_by_id[row["meeting_id"]]["follow_ups"].append(dict(row))

        for row in cursor.execute(
            f"""
            SELECT meeting_id, language_code, translated_summary, translated_transcript,
                   translated_key_points_json, translated_action_items_json,
                   translated_decisions_json, translated_follow_ups_json
            FROM meeting_translations
            WHERE meeting_id IN ({placeholders})
            ORDER BY CASE WHEN language_code = ? THEN 0 ELSE 1 END, id DESC
            """,
            [*meeting_ids, target_language],
        ).fetchall():
            item = meetings_by_id[row["meeting_id"]]
            if item["translation"] is None or row["language_code"] == target_language:
                item["translation"] = dict(row)

        for row in cursor.execute(
            f"""
            SELECT meeting_id, title, suggested_date, suggested_time, reason,
                   is_confirmed_in_transcript, approval_status
            FROM meeting_suggestions
            WHERE meeting_id IN ({placeholders})
              AND (user_id = ? OR user_id IS NULL)
            ORDER BY id ASC
            """,
            [*meeting_ids, user_id],
        ).fetchall():
            meetings_by_id[row["meeting_id"]]["suggestions"].append(dict(row))

        return user_name, list(meetings_by_id.values())
    except Exception as error:
        raise DatabaseError(f"Failed to load stored meeting context: {error}") from error
    finally:
        connection.close()


def _score_meeting(
    meeting: dict,
    analysis: dict,
    user_name: str | None,
    recency_rank: int,
) -> tuple[float, list[str], bool]:
    """Score one owned meeting and identify which sections matched."""

    tokens = analysis["match_tokens"]
    month_nums = analysis["month_numbers"]
    year_strs = analysis["year_strings"]

    score = 0.0
    semantic_hit = False
    matched_sections: list[str] = []

    m_month, m_year = _parse_date_month_year(meeting.get("meeting_date"))
    if month_nums and m_month in month_nums:
        score += 10.0
        semantic_hit = True
        matched_sections.append("summary")
    if year_strs and m_year and str(m_year) in year_strs:
        score += 4.0
        semantic_hit = True

    def _count_hits(text: str | None) -> int:
        if not text or not tokens:
            return 0
        lowered = text.lower()
        hits = 0
        for tok in tokens:
            if tok.isascii():
                if re.search(rf"(?<!\w){re.escape(tok)}(?!\w)", lowered):
                    hits += 1
            elif tok in lowered:
                hits += 1
        return hits

    title_hits = _count_hits(meeting.get("title"))
    if title_hits:
        score += title_hits * 8.0
        semantic_hit = True
        matched_sections.append("summary")

    summary_hits = _count_hits(meeting.get("summary"))
    if summary_hits:
        score += summary_hits * 4.5
        semantic_hit = True
        matched_sections.append("summary")

    decision_hits = sum(_count_hits(d) for d in meeting["decisions"])
    if decision_hits:
        score += decision_hits * 5.0
        semantic_hit = True
        matched_sections.append("decision")

    action_hits = 0
    user_name_lower = user_name.strip().lower() if user_name else ""
    first_name_lower = user_name_lower.split()[0] if user_name_lower else ""
    for item in meeting["action_items"]:
        combined = " ".join(
            str(item.get(k) or "")
            for k in ("task", "assigned_to", "deadline", "status")
        )
        hits = _count_hits(combined)
        action_hits += hits
        if analysis["wants_mine"] and first_name_lower:
            assignee = str(item.get("assigned_to") or "").strip().lower()
            if assignee and (first_name_lower in assignee or user_name_lower in assignee):
                score += 6.0
                semantic_hit = True
                matched_sections.append("action_item")

    if action_hits:
        score += action_hits * 5.0
        semantic_hit = True
        matched_sections.append("action_item")

    followup_hits = sum(
        _count_hits(f"{fu.get('description') or ''} {fu.get('follow_up_date') or ''}")
        for fu in meeting["follow_ups"]
    )
    if followup_hits:
        score += followup_hits * 4.5
        semantic_hit = True
        matched_sections.append("follow_up")

    transcript_hits = _count_hits(meeting.get("transcript"))
    if transcript_hits:
        score += transcript_hits * 3.0
        semantic_hit = True
        matched_sections.append("transcript")

    tr = meeting.get("translation")
    if tr:
        tr_text = " ".join(
            [
                str(tr.get("translated_summary") or ""),
                str(tr.get("translated_transcript") or ""),
                str(tr.get("translated_action_items_json") or ""),
                str(tr.get("translated_decisions_json") or ""),
                str(tr.get("translated_follow_ups_json") or ""),
            ]
        )
        tr_hits = _count_hits(tr_text)
        if tr_hits:
            score += tr_hits * 4.0
            semantic_hit = True
            matched_sections.append("translation")

    suggestion_hits = sum(
        _count_hits(f"{s.get('title') or ''} {s.get('reason') or ''}")
        for s in meeting["suggestions"]
    )
    if suggestion_hits:
        score += suggestion_hits * 2.5
        semantic_hit = True
        matched_sections.append("suggestion")

    # Structural boosts when question targets a category without specific topic mismatches
    if analysis["wants_decisions"] and meeting["decisions"]:
        score += 2.5
        matched_sections.append("decision")
    if analysis["wants_decisions"] and meeting["suggestions"]:
        score += 1.0
        matched_sections.append("suggestion")
    if analysis["wants_action_items"] and meeting["action_items"]:
        pending_count = sum(
            1 for a in meeting["action_items"] if str(a.get("status") or "").lower() != "completed"
        )
        score += 2.5 + (0.5 * min(pending_count, 4))
        matched_sections.append("action_item")
    if analysis["wants_follow_ups"] and meeting["follow_ups"]:
        score += 2.5
        matched_sections.append("follow_up")
    if analysis["is_overview"] and (meeting.get("summary") or meeting.get("transcript")):
        score += 2.0
        matched_sections.append("summary" if meeting.get("summary") else "transcript")

    # Small recency bonus ensures recent meetings rank naturally on ties
    score += 1.0 / (1.0 + recency_rank)

    # Deduplicate matched section ordering
    ordered_sections = []
    for sec in matched_sections:
        if sec not in ordered_sections:
            ordered_sections.append(sec)

    return score, ordered_sections, semantic_hit


def _retrieve_relevant_meetings(
    corpus: list[dict],
    analysis: dict,
    user_name: str | None,
) -> tuple[list[tuple[dict, list[str]]], bool]:
    """Rank user meetings and detect when stored records lack the requested topic/date."""
    if not corpus:
        return [], False

    scored = []
    any_semantic_hit = False
    for idx, meeting in enumerate(corpus):
        score, sections, semantic_hit = _score_meeting(meeting, analysis, user_name, idx)
        if semantic_hit:
            any_semantic_hit = True
        scored.append((score, semantic_hit, idx, meeting, sections))

    # Reject hallucination risk when user asked about an explicit topic or month/year
    # that matched zero stored meetings anywhere.
    if (analysis["topic_tokens"] or analysis["month_numbers"] or analysis["year_strings"]) and not any_semantic_hit:
        return [], False

    if analysis["month_numbers"]:
        # Prefer explicit date matches when user asked about a specific month
        month_matches = [entry for entry in scored if entry[1]]
        if month_matches:
            scored = month_matches

    if analysis["is_comparison"]:
        limit = min(4, max(2, len(scored)))
        # Keep top matches first; if only 1 hit semantically, still include next most recent meeting for comparison
        scored.sort(key=lambda x: (-x[0], x[2]))
        selected = scored[:limit]
    elif analysis["is_overview"] or analysis["wants_action_items"] or analysis["wants_follow_ups"]:
        if analysis["topic_tokens"]:
            scored.sort(key=lambda x: (-x[1], -x[0], x[2]))
        elif analysis["is_latest"]:
            scored.sort(key=lambda x: x[2])
        else:
            scored.sort(key=lambda x: (-x[0], x[2]))
        limit = 1 if analysis["is_latest"] and not analysis["is_comparison"] else min(6, len(scored))
        selected = scored[:limit]
    else:
        scored.sort(key=lambda x: (-x[0], x[2]))
        if any_semantic_hit:
            semantic_only = [entry for entry in scored if entry[1]]
            selected = semantic_only[:4]
        else:
            selected = scored[:4]

    return [(entry[3], entry[4]) for entry in selected], True


def _build_context_and_sources(
    selected: list[tuple[dict, list[str]]],
    analysis: dict,
    target_language: str,
) -> tuple[str, list[dict]]:
    """Build token-bounded grounded context blocks and matching source citations."""

    blocks = []
    sources = []
    used_chars = 0
    seen_sources = set()

    for meeting, sections in selected:
        mid = meeting["meeting_id"]
        title = meeting["title"]
        mdate = meeting["meeting_date"]
        status = meeting["status"]

        lines = [f"### Meeting #{mid}: {title} (Date: {mdate or 'N/A'}, Status: {status})"]
        candidate_sources = []

        tr = meeting.get("translation") if target_language != "en" else None
        summary_text = (tr.get("translated_summary") if tr else None) or meeting.get("summary")
        if summary_text:
            clipped_summary = _truncate_clean(summary_text, 1100)
            lines.append(f"[Summary]: {clipped_summary}")
            candidate_sources.append(("summary", _truncate_clean(clipped_summary, 200)))

        if meeting["decisions"]:
            dec_lines = [f"- {d}" for d in meeting["decisions"][:15]]
            lines.append("[Confirmed Decisions]:\n" + "\n".join(dec_lines))
            candidate_sources.append(("decision", _truncate_clean("; ".join(meeting["decisions"][:2]), 200)))

        if meeting["action_items"]:
            ai_lines = []
            for item in meeting["action_items"][:20]:
                assignee = item.get("assigned_to") or "Unassigned"
                deadline = item.get("deadline") or "No deadline"
                st = item.get("status") or "pending"
                ai_lines.append(f"- [{st}] {item['task']} (Assigned to: {assignee}, Deadline: {deadline})")
            lines.append("[Action Items]:\n" + "\n".join(ai_lines))
            first_ai = meeting["action_items"][0]
            candidate_sources.append(
                (
                    "action_item",
                    _truncate_clean(
                        f"[{first_ai.get('status', 'pending')}] {first_ai['task']}", 200
                    ),
                )
            )

        if meeting["follow_ups"]:
            fu_lines = [
                f"- {fu['description']} (Date: {fu.get('follow_up_date') or 'Not specified'})"
                for fu in meeting["follow_ups"][:12]
            ]
            lines.append("[Follow-Up Activities]:\n" + "\n".join(fu_lines))
            candidate_sources.append(("follow_up", _truncate_clean(meeting["follow_ups"][0]["description"], 200)))

        if meeting["suggestions"]:
            sug_lines = [
                f"- {s['title']} (Suggested Date: {s.get('suggested_date') or 'N/A'}, "
                f"Time: {s.get('suggested_time') or 'N/A'}, Approval Status: {s.get('approval_status')}, "
                f"Confirmed in Transcript: {bool(s.get('is_confirmed_in_transcript'))}, Reason: {s.get('reason') or 'N/A'})"
                for s in meeting["suggestions"][:5]
            ]
            lines.append("[AI-Generated Suggestions (NOT confirmed decisions unless approved)]:\n" + "\n".join(sug_lines))
            candidate_sources.append(("suggestion", _truncate_clean(meeting["suggestions"][0]["title"], 200)))

        if tr and tr.get("translated_summary"):
            tr_dec = _parse_json_list(tr.get("translated_decisions_json"))
            tr_snippet = tr.get("translated_summary") or "; ".join(str(x) for x in tr_dec[:2])
            if tr_snippet:
                candidate_sources.append(("translation", _truncate_clean(tr_snippet, 200)))

        transcript_text = (tr.get("translated_transcript") if tr else None) or meeting.get("transcript")
        if transcript_text:
            excerpts = _extract_relevant_excerpts(
                transcript_text,
                analysis["match_tokens"],
                window_chars=460,
                max_windows=2 if analysis["match_tokens"] else 1,
            )
            if excerpts:
                lines.append("[Transcript Excerpts]:\n" + "\n".join(f"- {ex}" for ex in excerpts))
                candidate_sources.append(("transcript", _truncate_clean(excerpts[0], 200)))

        block = "\n".join(lines)
        remaining_budget = MAX_CONTEXT_CHARS - used_chars
        if remaining_budget <= 200:
            break
        if len(block) > remaining_budget:
            block = _truncate_clean(block, remaining_budget)
        blocks.append(block)
        used_chars += len(block) + 2

        # Prioritize sections that matched query intent first
        priority_map = {sec: rank for rank, sec in enumerate(sections)}
        candidate_sources.sort(key=lambda item: priority_map.get(item[0], 99))
        for src_type, excerpt in candidate_sources[:2]:
            key = (mid, src_type)
            if key not in seen_sources and len(sources) < 8:
                seen_sources.add(key)
                sources.append(
                    {
                        "meeting_id": mid,
                        "meeting_title": title,
                        "meeting_date": mdate,
                        "source_type": src_type,
                        "excerpt": excerpt,
                    }
                )

    return "\n\n".join(blocks), sources


def _translate_not_found(target_language: str) -> str:
    if target_language == "en":
        return NOT_FOUND_MESSAGE
    try:
        from app.translation import translate_text

        translated = translate_text(NOT_FOUND_MESSAGE, target_language)
        val = (translated.get("translated_text") or "").strip()
        return val or NOT_FOUND_MESSAGE
    except Exception:
        return NOT_FOUND_MESSAGE


def answer_meeting_question(
    *,
    user_id: int,
    message: str,
    conversation_id: str | None = None,
    target_language: str | None = None,
) -> dict:
    """Execute SQLite RAG retrieval over user-owned meetings and synthesize a grounded response via Groq."""

    if not isinstance(message, str) or not message.strip():
        raise ValidationError("Question cannot be empty.")

    cleaned_question = message.strip()
    if len(cleaned_question) > MAX_QUESTION_CHARS:
        raise ValidationError(
            f"Question must not exceed {MAX_QUESTION_CHARS} characters."
        )

    cleaned_lang = (
        target_language.strip().lower()
        if isinstance(target_language, str) and target_language.strip()
        else "en"
    )
    if cleaned_lang not in SUPPORTED_LANGUAGES:
        cleaned_lang = "en"

    conv_id = _normalize_conversation_id(conversation_id)
    history = _get_conversation_history(user_id, conv_id)

    user_name, corpus = _load_user_meeting_corpus(user_id, cleaned_lang)
    analysis = _analyze_question(cleaned_question, history)
    selected, has_grounded_match = _retrieve_relevant_meetings(corpus, analysis, user_name)

    if not corpus or not selected or not has_grounded_match:
        not_found_reply = _translate_not_found(cleaned_lang)
        _append_conversation_turn(user_id, conv_id, cleaned_question, not_found_reply)
        return {
            "answer": not_found_reply,
            "conversation_id": conv_id,
            "sources": [],
            "model": ASSISTANT_MODEL,
            "language": cleaned_lang,
        }

    context_text, sources = _build_context_and_sources(selected, analysis, cleaned_lang)
    lang_name = get_language_name(cleaned_lang)

    system_prompt = (
        "You are the Meeting Mate AI Assistant helping the signed-in user query their own stored meetings.\n"
        "STRICT RULES:\n"
        "1. Answer ONLY using facts explicitly present in the RETRIEVED MEETING CONTEXT below.\n"
        "2. NEVER invent meetings, dates, participants, decisions, tasks, follow-ups, or transcript quotes.\n"
        "3. If the answer cannot be verified from the retrieved context, say exactly (in English or the target language equivalent): "
        f'"{NOT_FOUND_MESSAGE}"\n'
        "4. Clearly distinguish Confirmed Decisions ([Confirmed Decisions]) from AI-Generated Next-Meeting Suggestions ([AI-Generated Suggestions]).\n"
        "5. Preserve exact names, dates, deadlines, statuses, and assigned responsibilities.\n"
        f"6. Respond clearly and concisely in {lang_name} ({cleaned_lang}).\n"
        f"7. The current signed-in user is: {user_name or 'the account owner'}. Treat questions about 'me' or 'my tasks' as referring to this user."
    )

    messages = [{"role": "system", "content": system_prompt}]
    for turn in history[-4:]:
        messages.append({"role": turn["role"], "content": turn["content"]})
    messages.append(
        {
            "role": "user",
            "content": (
                f"RETRIEVED MEETING CONTEXT:\n{context_text}\n\n"
                f"USER QUESTION:\n{cleaned_question}"
            ),
        }
    )

    est_tokens = sum(len(m["content"]) for m in messages) // 4 + 350
    pacer = get_tpm_pacer()
    reservation_id = pacer.wait_and_reserve(ASSISTANT_MODEL, est_tokens)
    actual_tokens = None

    try:
        client = get_groq_client()

        def _invoke():
            return client.chat.completions.create(
                model=ASSISTANT_MODEL,
                messages=messages,
                temperature=0.1,
                max_completion_tokens=900,
            )

        response = call_groq_with_retry(_invoke, tpm_model=ASSISTANT_MODEL)
        usage = getattr(response, "usage", None)
        if usage is not None:
            actual_tokens = getattr(usage, "total_tokens", None)

        raw_answer = ""
        if getattr(response, "choices", None):
            msg_obj = response.choices[0].message
            raw_answer = (getattr(msg_obj, "content", None) or "").strip()

        if not raw_answer:
            raise AssistantError("AI assistant returned an empty response.")

    except AssistantError:
        pacer.release_reservation(reservation_id, ASSISTANT_MODEL)
        raise
    except Exception as error:
        pacer.release_reservation(reservation_id, ASSISTANT_MODEL)
        safe_detail = redact_secrets(str(error) or type(error).__name__)
        logger.warning("Assistant Groq call failed for user_id=%s: %s", user_id, safe_detail)
        raise AssistantError(
            f"Meeting Assistant request failed: {safe_detail}",
            is_rate_limit=is_rate_limit_error(error),
        ) from error
    else:
        pacer.commit_reservation(reservation_id, ASSISTANT_MODEL, actual_tokens=actual_tokens)

    normalized_answer_lower = raw_answer.lower()
    if (
        "couldn't find this information in your stored meetings" in normalized_answer_lower
        or "could not find this information in your stored meetings" in normalized_answer_lower
    ):
        final_sources = []
    else:
        final_sources = sources

    _append_conversation_turn(user_id, conv_id, cleaned_question, raw_answer)
    return {
        "answer": raw_answer,
        "conversation_id": conv_id,
        "sources": final_sources,
        "model": ASSISTANT_MODEL,
        "language": cleaned_lang,
    }
