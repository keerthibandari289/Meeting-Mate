from collections import defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.database import DatabaseError, ValidationError, get_connection
from app.meeting_repository import (
    ALLOWED_MEETING_STATUSES,
    _escape_like_pattern,
    _parse_date_filter,
    _validate_meeting_status,
    _validate_positive_id,
)

ALLOWED_GRANULARITIES = {"daily", "weekly", "monthly"}


def _resolve_user_today(user_timezone="UTC"):
    try:
        zone = ZoneInfo(user_timezone or "UTC")
    except ZoneInfoNotFoundError:
        zone = timezone.utc
    return datetime.now(timezone.utc).astimezone(zone).date()


def _extract_meeting_datetime(meeting_row):
    for raw in (meeting_row["meeting_date"], meeting_row["created_at"]):
        if not raw:
            continue
        cleaned = str(raw).strip().replace("T", " ")
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return datetime.strptime(cleaned[:19], fmt)
            except ValueError:
                continue
        if len(cleaned) >= 10:
            try:
                return datetime.strptime(cleaned[:10], "%Y-%m-%d")
            except ValueError:
                continue
    return None


def _parse_iso_deadline_date(deadline_value):
    if not isinstance(deadline_value, str):
        return None
    cleaned = deadline_value.strip()
    if len(cleaned) < 10:
        return None
    try:
        return datetime.strptime(cleaned[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _build_meeting_filter_sql(
    user_id,
    start_date=None,
    end_date=None,
    status=None,
    search=None,
):
    conditions = ["m.user_id = ?"]
    params = [user_id]

    start_dt, start_date_only = (
        _parse_date_filter(start_date, "start_date")
        if start_date is not None and str(start_date).strip() != ""
        else (None, False)
    )
    end_dt, end_date_only = (
        _parse_date_filter(end_date, "end_date")
        if end_date is not None and str(end_date).strip() != ""
        else (None, False)
    )

    if start_dt is not None and end_dt is not None:
        effective_end = (
            end_dt + timedelta(days=1) - timedelta(microseconds=1)
            if end_date_only
            else end_dt
        )
        if start_dt > effective_end:
            raise ValidationError("start_date cannot be after end_date.")

    if start_dt is not None:
        conditions.append("COALESCE(m.meeting_date, m.created_at) >= ?")
        params.append(
            start_dt.strftime("%Y-%m-%d 00:00:00" if start_date_only else "%Y-%m-%d %H:%M:%S")
        )

    if end_dt is not None:
        if end_date_only:
            next_day = (end_dt + timedelta(days=1)).strftime("%Y-%m-%d 00:00:00")
            conditions.append("COALESCE(m.meeting_date, m.created_at) < ?")
            params.append(next_day)
        else:
            conditions.append("COALESCE(m.meeting_date, m.created_at) <= ?")
            params.append(end_dt.strftime("%Y-%m-%d %H:%M:%S"))

    if status is not None and str(status).strip() != "":
        normalized_status = _validate_meeting_status(str(status).strip().lower())
        conditions.append("m.status = ?")
        params.append(normalized_status)

    if search is not None and str(search).strip() != "":
        escaped = _escape_like_pattern(str(search).strip())
        conditions.append("m.title LIKE ? ESCAPE '\\'")
        params.append(f"%{escaped}%")

    return " AND ".join(conditions), params


def _build_trend_series(meetings_with_dates, bucket_mode):
    buckets = defaultdict(
        lambda: {"count": 0, "completed": 0, "processing": 0, "failed": 0, "label": None}
    )

    for meeting_status, dt in meetings_with_dates:
        if dt is None:
            continue
        if bucket_mode == "daily":
            period_key = dt.strftime("%Y-%m-%d")
            label = period_key
        elif bucket_mode == "weekly":
            iso_year, iso_week, _ = dt.isocalendar()
            period_key = f"{iso_year}-W{iso_week:02d}"
            week_start = (dt - timedelta(days=dt.weekday())).strftime("%Y-%m-%d")
            label = week_start
        else:
            period_key = dt.strftime("%Y-%m")
            label = period_key

        entry = buckets[period_key]
        entry["count"] += 1
        if entry["label"] is None:
            entry["label"] = label
        if meeting_status in ALLOWED_MEETING_STATUSES:
            entry[meeting_status] += 1

    return [
        {
            "period": key,
            "label": buckets[key]["label"] or key,
            "count": buckets[key]["count"],
            "completed": buckets[key]["completed"],
            "processing": buckets[key]["processing"],
            "failed": buckets[key]["failed"],
        }
        for key in sorted(buckets.keys())
    ]


def get_user_analytics_overview(
    user_id,
    start_date=None,
    end_date=None,
    status=None,
    search=None,
    granularity="daily",
    user_timezone="UTC",
):
    """Compute authenticated user's meeting, duration, action-item, decision, and trend analytics."""

    validated_user_id = _validate_positive_id(user_id, "user_id")
    normalized_granularity = (granularity or "daily").strip().lower()
    if normalized_granularity not in ALLOWED_GRANULARITIES:
        raise ValidationError(
            "Invalid granularity. Must be 'daily', 'weekly', or 'monthly'."
        )

    where_sql, params = _build_meeting_filter_sql(
        validated_user_id,
        start_date=start_date,
        end_date=end_date,
        status=status,
        search=search,
    )

    connection = get_connection()
    try:
        cursor = connection.cursor()

        # 1. Filtered meetings joined with processing duration (single query)
        cursor.execute(
            f"""
            SELECT
                m.id,
                m.title,
                m.status,
                m.meeting_date,
                m.created_at,
                pj.duration_seconds
            FROM meetings m
            LEFT JOIN processing_jobs pj ON pj.meeting_id = m.id
            WHERE {where_sql}
            ORDER BY COALESCE(m.meeting_date, m.created_at) ASC, m.id ASC
            """,
            params,
        )
        meeting_rows = cursor.fetchall()

        # 2. Action items for the exact filtered meetings set (single query)
        cursor.execute(
            f"""
            SELECT
                ai.id,
                ai.meeting_id,
                ai.status,
                ai.deadline,
                m.title AS meeting_title,
                m.meeting_date
            FROM action_items ai
            INNER JOIN meetings m ON m.id = ai.meeting_id
            WHERE {where_sql}
            """,
            params,
        )
        action_rows = cursor.fetchall()

        # 3. Decisions count for filtered meetings (single scalar query)
        cursor.execute(
            f"""
            SELECT COUNT(*) AS cnt
            FROM decisions d
            INNER JOIN meetings m ON m.id = d.meeting_id
            WHERE {where_sql}
            """,
            params,
        )
        decisions_total = int(cursor.fetchone()["cnt"] or 0)

        # 4. Follow-ups count for filtered meetings (single scalar query)
        cursor.execute(
            f"""
            SELECT COUNT(*) AS cnt
            FROM follow_ups f
            INNER JOIN meetings m ON m.id = f.meeting_id
            WHERE {where_sql}
            """,
            params,
        )
        follow_ups_total = int(cursor.fetchone()["cnt"] or 0)

    except ValidationError:
        raise
    except Exception as error:
        raise DatabaseError(f"Failed to compute meeting analytics: {error}") from error
    finally:
        connection.close()

    # Aggregate meeting counts and durations
    total_meetings = len(meeting_rows)
    completed_meetings = 0
    processing_meetings = 0
    failed_meetings = 0
    duration_values = []
    duration_refs = []
    meetings_with_dates = []
    duration_daily_buckets = defaultdict(list)
    weekday_counts = defaultdict(int)

    for row in meeting_rows:
        st = row["status"]
        if st == "completed":
            completed_meetings += 1
        elif st == "processing":
            processing_meetings += 1
        elif st == "failed":
            failed_meetings += 1

        dt = _extract_meeting_datetime(row)
        meetings_with_dates.append((st, dt))
        if dt is not None:
            weekday_counts[dt.weekday()] += 1

        raw_dur = row["duration_seconds"]
        if raw_dur is not None:
            try:
                dur = float(raw_dur)
            except (TypeError, ValueError):
                dur = 0.0
            if dur > 0:
                duration_values.append(dur)
                ref = {
                    "id": row["id"],
                    "title": row["title"],
                    "duration_seconds": round(dur, 2),
                    "meeting_date": row["meeting_date"] or row["created_at"],
                }
                duration_refs.append(ref)
                if dt is not None:
                    duration_daily_buckets[dt.strftime("%Y-%m-%d")].append(dur)

    total_duration_seconds = round(sum(duration_values), 2)
    average_duration_seconds = (
        round(total_duration_seconds / len(duration_values), 2)
        if duration_values
        else 0.0
    )
    longest_meeting = (
        max(duration_refs, key=lambda r: (r["duration_seconds"], -r["id"]))
        if duration_refs
        else None
    )
    shortest_meeting = (
        min(duration_refs, key=lambda r: (r["duration_seconds"], r["id"]))
        if duration_refs
        else None
    )

    duration_trends = []
    for day_key in sorted(duration_daily_buckets.keys()):
        durs = duration_daily_buckets[day_key]
        day_total = round(sum(durs), 2)
        duration_trends.append(
            {
                "period": day_key,
                "date": day_key,
                "total_duration_seconds": day_total,
                "average_duration_seconds": round(day_total / len(durs), 2),
                "max_duration_seconds": round(max(durs), 2),
                "min_duration_seconds": round(min(durs), 2),
                "meeting_count": len(durs),
            }
        )

    # Aggregate action items and overdue status
    today_date = _resolve_user_today(user_timezone)
    total_actions = len(action_rows)
    completed_actions = 0
    pending_actions = 0
    in_progress_actions = 0
    overdue_actions = 0
    per_meeting_actions = {}

    for row in action_rows:
        st = row["status"]
        if st == "completed":
            completed_actions += 1
        elif st == "in progress":
            in_progress_actions += 1
        else:
            pending_actions += 1

        if st != "completed":
            deadline_date = _parse_iso_deadline_date(row["deadline"])
            if deadline_date is not None and deadline_date < today_date:
                overdue_actions += 1

        m_id = row["meeting_id"]
        entry = per_meeting_actions.get(m_id)
        if entry is None:
            entry = {
                "meeting_id": m_id,
                "title": row["meeting_title"],
                "meeting_date": row["meeting_date"],
                "action_item_count": 0,
                "completed_count": 0,
            }
            per_meeting_actions[m_id] = entry
        entry["action_item_count"] += 1
        if st == "completed":
            entry["completed_count"] += 1

    completion_percentage = (
        round((completed_actions / total_actions) * 100.0, 1)
        if total_actions > 0
        else 0.0
    )

    def _pct(count):
        return round((count / total_actions) * 100.0, 1) if total_actions > 0 else 0.0

    action_status_distribution = [
        {
            "status": "completed",
            "count": completed_actions,
            "percentage": _pct(completed_actions),
        },
        {
            "status": "in_progress",
            "count": in_progress_actions,
            "percentage": _pct(in_progress_actions),
        },
        {
            "status": "pending",
            "count": pending_actions,
            "percentage": _pct(pending_actions),
        },
    ]

    daily_trends = _build_trend_series(meetings_with_dates, "daily")
    weekly_trends = _build_trend_series(meetings_with_dates, "weekly")
    monthly_trends = _build_trend_series(meetings_with_dates, "monthly")

    if normalized_granularity == "weekly":
        active_trends = weekly_trends
    elif normalized_granularity == "monthly":
        active_trends = monthly_trends
    else:
        active_trends = daily_trends

    # Compute DB-backed insights strictly from observed records
    busiest_day = None
    if daily_trends:
        top_day = max(daily_trends, key=lambda item: (item["count"], item["period"]))
        busiest_day = {"date": top_day["period"], "count": top_day["count"]}

    busiest_weekday = None
    if weekday_counts:
        top_wd = max(weekday_counts.items(), key=lambda pair: (pair[1], -pair[0]))
        busiest_weekday = {"weekday": top_wd[0], "count": top_wd[1]}

    most_active_period = None
    if monthly_trends:
        top_month = max(monthly_trends, key=lambda item: (item["count"], item["period"]))
        most_active_period = {
            "period": top_month["period"],
            "label": top_month["label"],
            "count": top_month["count"],
        }

    top_action_item_meetings = sorted(
        per_meeting_actions.values(),
        key=lambda item: (item["action_item_count"], item["completed_count"], -item["meeting_id"]),
        reverse=True,
    )[:3]

    return {
        "meetings": {
            "total": total_meetings,
            "completed": completed_meetings,
            "processing": processing_meetings,
            "failed": failed_meetings,
            "total_duration_seconds": total_duration_seconds,
            "average_duration_seconds": average_duration_seconds,
            "longest_duration_seconds": (
                longest_meeting["duration_seconds"] if longest_meeting else 0.0
            ),
            "shortest_duration_seconds": (
                shortest_meeting["duration_seconds"] if shortest_meeting else 0.0
            ),
            "longest_meeting": longest_meeting,
            "shortest_meeting": shortest_meeting,
        },
        "action_items": {
            "total": total_actions,
            "completed": completed_actions,
            "pending": pending_actions,
            "in_progress": in_progress_actions,
            "overdue": overdue_actions,
            "completion_percentage": completion_percentage,
        },
        "decisions": {"total": decisions_total},
        "follow_ups": {"total": follow_ups_total},
        "meeting_trends": active_trends,
        "daily_trends": daily_trends,
        "weekly_trends": weekly_trends,
        "monthly_trends": monthly_trends,
        "duration_trends": duration_trends,
        "action_status_distribution": action_status_distribution,
        "insights": {
            "busiest_day": busiest_day,
            "busiest_weekday": busiest_weekday,
            "most_active_period": most_active_period,
            "average_duration_seconds": average_duration_seconds,
            "total_decisions": decisions_total,
            "total_follow_ups": follow_ups_total,
            "action_completion_percentage": completion_percentage,
            "top_action_item_meetings": top_action_item_meetings,
        },
    }
