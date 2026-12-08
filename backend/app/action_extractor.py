import json
import re

from app.groq_client import call_groq_with_retry, get_groq_client, redact_secrets
from app.meeting_summary import split_transcript_chunks
from app.schemas import ExtractedMeetingActions

ACTION_EXTRACTION_MODEL = "openai/gpt-oss-120b"
MAX_EXTRACTION_CHUNK_CHARS = 18000

_ALLOWED_ACTION_STATUSES = {"pending", "in progress", "completed"}
_CODE_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)

_EXTRACTION_SYSTEM_PROMPT = """
You are an intelligent meeting action extraction assistant.

Analyze the meeting transcript and return a single valid JSON object with ALL four top-level keys below.

Required JSON schema:

{
    "action_items": [
        {
            "task": "Description of task",
            "assigned_to": "Person responsible or null",
            "deadline": "Explicit deadline or null",
            "status": "pending"
        }
    ],
    "decisions": [
        {
            "decision": "Confirmed decision"
        }
    ],
    "follow_up_items": [
        {
            "description": "Follow-up activity",
            "follow_up_date": "Explicit date or null"
        }
    ],
    "next_meeting": {
        "suggested": true,
        "is_confirmed": false,
        "date": "Explicitly mentioned date or null",
        "time": "Explicitly mentioned time or null",
        "reason": "Reason or null"
    }
}

IMPORTANT RULES:

1. Never invent or fabricate tasks, people, dates, decisions, or follow-up items.
2. Extract only information explicitly supported by the transcript.
3. Keep task deadlines separate from follow-up dates.
4. A task deadline is when a task must be completed.
5. A follow-up date is when progress should be reviewed.
6. Do not treat tentative suggestions as confirmed decisions.
7. Use null when optional metadata (assigned_to, deadline, follow_up_date, date, time, reason) is missing.
8. ALWAYS include all four top-level keys ("action_items", "decisions", "follow_up_items", "next_meeting").
   If no items are identified for any list, return [] (an empty array), especially "follow_up_items": []. Never omit any top-level key.
9. Set status to one of "pending", "in progress", or "completed" (default "pending").
10. Set next_meeting.suggested to true only when the transcript explicitly indicates a need or suggestion for another meeting.
11. Return valid JSON without Markdown code fences.
"""


class ActionExtractionError(Exception):
    """Raised when action item extraction fails."""


def _normalize_key(text):
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _clean_optional_str(value):
    if value is None:
        return None
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned or None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return None


def _normalize_action_status(value):
    if isinstance(value, str):
        cleaned = value.strip().lower().replace("_", " ")
        if cleaned in _ALLOWED_ACTION_STATUSES:
            return cleaned
    return "pending"


def _parse_json_object(content):
    cleaned = _CODE_FENCE_RE.sub("", content.strip())
    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError("AI extraction response must be a JSON object.")
    return parsed


def _normalize_action_items(raw_items):
    if not isinstance(raw_items, list):
        return []

    normalized = []
    seen = {}
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        task = _clean_optional_str(item.get("task"))
        if not task:
            continue
        assigned_to = _clean_optional_str(item.get("assigned_to"))
        deadline = _clean_optional_str(item.get("deadline"))
        status = _normalize_action_status(item.get("status"))

        key = (_normalize_key(task), _normalize_key(assigned_to))
        if key in seen:
            existing = normalized[seen[key]]
            if not existing.get("deadline") and deadline:
                existing["deadline"] = deadline
            if existing.get("status") == "pending" and status != "pending":
                existing["status"] = status
        else:
            seen[key] = len(normalized)
            normalized.append(
                {
                    "task": task,
                    "assigned_to": assigned_to,
                    "deadline": deadline,
                    "status": status,
                }
            )
    return normalized


def _normalize_decisions(raw_decisions):
    if not isinstance(raw_decisions, list):
        return []

    normalized = []
    seen = set()
    for dec in raw_decisions:
        raw_text = dec.get("decision") if isinstance(dec, dict) else dec
        cleaned_dec = _clean_optional_str(raw_text)
        if not cleaned_dec:
            continue
        key = _normalize_key(cleaned_dec)
        if key not in seen:
            seen.add(key)
            normalized.append({"decision": cleaned_dec})
    return normalized


def _normalize_follow_up_items(result):
    """Safely extract and normalize follow_up_items without failing or fabricating items."""
    try:
        raw_follow_ups = result.get("follow_up_items")
        if raw_follow_ups is None:
            for alias in ("follow_ups", "followUpItems", "followUps", "followup_items"):
                if alias in result and result[alias] is not None:
                    raw_follow_ups = result[alias]
                    break

        if not isinstance(raw_follow_ups, list):
            return []

        normalized = []
        seen = {}
        for item in raw_follow_ups:
            if isinstance(item, str):
                desc = _clean_optional_str(item)
                fu_date = None
            elif isinstance(item, dict):
                desc = _clean_optional_str(
                    item.get("description")
                    or item.get("activity")
                    or item.get("follow_up")
                    or item.get("task")
                    or item.get("title")
                )
                fu_date = _clean_optional_str(
                    item.get("follow_up_date")
                    if "follow_up_date" in item
                    else item.get("date")
                )
            else:
                continue

            if not desc:
                continue

            key = _normalize_key(desc)
            if key in seen:
                existing = normalized[seen[key]]
                if not existing.get("follow_up_date") and fu_date:
                    existing["follow_up_date"] = fu_date
            else:
                seen[key] = len(normalized)
                normalized.append(
                    {
                        "description": desc,
                        "follow_up_date": fu_date,
                    }
                )
        return normalized
    except Exception:
        return []


def _normalize_next_meeting(raw_next_meeting):
    if not isinstance(raw_next_meeting, dict):
        return {
            "suggested": False,
            "is_confirmed": False,
            "date": None,
            "time": None,
            "reason": None,
        }

    suggested = bool(raw_next_meeting.get("suggested", False))
    is_confirmed = bool(raw_next_meeting.get("is_confirmed", False)) if suggested else False
    return {
        "suggested": suggested,
        "is_confirmed": is_confirmed,
        "date": _clean_optional_str(raw_next_meeting.get("date")),
        "time": _clean_optional_str(raw_next_meeting.get("time")),
        "reason": _clean_optional_str(raw_next_meeting.get("reason")),
    }


def _validate_extracted_payload(result):
    if not isinstance(result, dict):
        raise ValueError("AI extraction response must be a JSON object.")

    normalized = {
        "action_items": _normalize_action_items(result.get("action_items")),
        "decisions": _normalize_decisions(result.get("decisions")),
        "follow_up_items": _normalize_follow_up_items(result),
        "next_meeting": _normalize_next_meeting(result.get("next_meeting")),
    }
    validated = ExtractedMeetingActions.model_validate(normalized)
    return validated.model_dump()


def _merge_extracted_results(chunk_results):
    """Merge and deduplicate extracted insights across multiple transcript chunks."""

    merged_actions = []
    merged_decisions = []
    merged_follow_ups = []
    merged_next_meeting = {
        "suggested": False,
        "is_confirmed": False,
        "date": None,
        "time": None,
        "reason": None,
    }

    for raw_res in chunk_results:
        res = _validate_extracted_payload(raw_res)
        merged_actions.extend(res["action_items"])
        merged_decisions.extend(res["decisions"])
        merged_follow_ups.extend(res["follow_up_items"])

        nm = res["next_meeting"]
        if nm.get("suggested"):
            merged_next_meeting["suggested"] = True
            if nm.get("is_confirmed"):
                merged_next_meeting["is_confirmed"] = True
            if not merged_next_meeting["date"] and nm.get("date"):
                merged_next_meeting["date"] = nm.get("date")
            if not merged_next_meeting["time"] and nm.get("time"):
                merged_next_meeting["time"] = nm.get("time")
            if not merged_next_meeting["reason"] and nm.get("reason"):
                merged_next_meeting["reason"] = nm.get("reason")

    return _validate_extracted_payload(
        {
            "action_items": merged_actions,
            "decisions": merged_decisions,
            "follow_up_items": merged_follow_ups,
            "next_meeting": merged_next_meeting,
        }
    )


def _extract_single_chunk(client, transcript_chunk):
    response = call_groq_with_retry(
        lambda: client.chat.completions.create(
            model=ACTION_EXTRACTION_MODEL,
            messages=[
                {"role": "system", "content": _EXTRACTION_SYSTEM_PROMPT},
                {"role": "user", "content": f"Meeting transcript:\n\n{transcript_chunk}"},
            ],
            temperature=0.1,
            max_completion_tokens=2048,
            response_format={"type": "json_object"},
        )
    )

    content = response.choices[0].message.content
    if not content:
        raise ValueError("AI returned an empty response.")

    result = _parse_json_object(content)
    return _validate_extracted_payload(result)


def extract_meeting_actions(
    transcript,
    max_chunk_chars=MAX_EXTRACTION_CHUNK_CHARS,
):
    if not isinstance(transcript, str):
        raise ValueError("Transcript must be a string.")

    if not transcript.strip():
        raise ValueError("Transcript cannot be empty.")

    try:
        client = get_groq_client()
        chunks = split_transcript_chunks(transcript, max_chars=max_chunk_chars)

        if len(chunks) == 1:
            return _extract_single_chunk(client, chunks[0])

        chunk_results = [
            _extract_single_chunk(
                client,
                f"[Segment {idx} of {len(chunks)}]\n{chunk}",
            )
            for idx, chunk in enumerate(chunks, 1)
        ]
        return _merge_extracted_results(chunk_results)

    except (ValueError, json.JSONDecodeError):
        raise

    except Exception as error:
        raise ActionExtractionError(
            f"Action extraction failed: "
            f"{type(error).__name__}: {redact_secrets(str(error))}"
        ) from error
