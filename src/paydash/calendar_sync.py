"""iCalendar feed fetching, event expansion, and synchronization service."""

from __future__ import annotations

from datetime import datetime, timedelta

import httpx
import recurring_ical_events
from icalendar import Calendar

from paydash.db import LessonRepository
from paydash.models import ParsedEvent


def extract_student_name(summary: str) -> str:
    """Extract the student name from a calendar event summary.

    Splits on ``-`` and ``(`` to strip lesson notes or durations.

    Args:
        summary: Raw event summary string.

    Returns:
        Normalized student name.
    """
    return summary.split("-")[0].split("(")[0].strip()


def parse_ical_events(
    ical_bytes: bytes,
    start_dt: datetime,
    end_dt: datetime,
) -> list[ParsedEvent]:
    """Parse iCalendar bytes and expand recurring events within a window.

    Args:
        ical_bytes: Raw iCalendar (``.ics``) payload.
        start_dt: Inclusive window start datetime.
        end_dt: Inclusive window end datetime.

    Returns:
        List of normalized ParsedEvent objects ready for persistence.
    """
    cal = Calendar.from_ical(ical_bytes)
    events = recurring_ical_events.of(cal).between(start_dt, end_dt)

    parsed: list[ParsedEvent] = []
    for ev in events:
        dtstart_prop = ev.get("DTSTART")
        if dtstart_prop is None:
            continue

        uid = str(ev.get("UID", ""))
        summary = str(ev.get("SUMMARY", "Занятие")).strip()
        dtstart = dtstart_prop.dt
        if isinstance(dtstart, datetime):
            local_dt = dtstart.astimezone() if dtstart.tzinfo is not None else dtstart
            lesson_date = local_dt.date().isoformat()
            lesson_time = local_dt.strftime("%H:%M")
        else:
            lesson_date = dtstart.isoformat()
            lesson_time = ""
        lesson_key = f"{uid}_{lesson_date}"
        student_name = extract_student_name(summary)

        parsed.append(
            ParsedEvent(
                lesson_key=lesson_key,
                title=summary,
                student_name=student_name,
                lesson_date=lesson_date,
                lesson_time=lesson_time,
            )
        )
    return parsed


def sync_calendar(
    repo: LessonRepository,
    ical_url: str,
    default_price: int,
    days_back: int = 90,
    days_ahead: int = 60,
    client: httpx.Client | None = None,
) -> int:
    """Fetch an iCalendar feed and synchronize lessons into the repository.

    Args:
        repo: LessonRepository instance to persist synced lessons.
        ical_url: URL of the iCalendar feed. No-op if empty.
        default_price: Default lesson price for new students.
        days_back: Number of days before now to include.
        days_ahead: Number of days after now to include.
        client: Optional preconfigured ``httpx.Client`` for testing or reuse.

    Returns:
        Number of events synced into the repository.
    """
    if not ical_url:
        return 0

    if client is not None:
        resp = client.get(ical_url, timeout=20.0)
        resp.raise_for_status()
        content = resp.content
    else:
        with httpx.Client(timeout=20.0) as owned_client:
            resp = owned_client.get(ical_url)
            resp.raise_for_status()
            content = resp.content

    now = datetime.now()
    start_dt = now - timedelta(days=days_back)
    end_dt = now + timedelta(days=days_ahead)
    parsed = parse_ical_events(content, start_dt=start_dt, end_dt=end_dt)
    return repo.upsert_synced_lessons(parsed, default_price=default_price)
