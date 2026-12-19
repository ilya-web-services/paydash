from datetime import datetime
from pathlib import Path

import httpx

from paydash.calendar_sync import (
    extract_student_name,
    parse_ical_events,
    sync_calendar,
)
from paydash.db import LessonRepository

SAMPLE_ICS = b"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Paydash Test//EN
BEGIN:VEVENT
UID:lesson-recurring-1
DTSTART:20261201T100000
DTEND:20261201T110000
RRULE:FREQ=WEEKLY;COUNT=2
SUMMARY:Alice - Algebra (online)
END:VEVENT
END:VCALENDAR
"""


def test_extract_student_name() -> None:
    assert extract_student_name("Alice - Algebra (online)") == "Alice"
    assert extract_student_name("Bob (physics)") == "Bob"
    assert extract_student_name("  Charlie  ") == "Charlie"


def test_parse_ical_events_expands_recurrence() -> None:
    events = parse_ical_events(
        SAMPLE_ICS,
        start_dt=datetime(2026, 12, 1),
        end_dt=datetime(2026, 12, 31),
    )
    assert len(events) == 2
    assert events[0].lesson_key == "lesson-recurring-1_2026-12-01"
    assert events[0].lesson_time == "10:00"
    assert events[0].student_name == "Alice"
    assert events[1].lesson_key == "lesson-recurring-1_2026-12-08"


def test_sync_calendar_noop_when_url_empty(tmp_path: Path) -> None:
    repo = LessonRepository(tmp_path / "tutor.db")
    repo.init_schema()
    assert sync_calendar(repo=repo, ical_url="", default_price=1500) == 0


def test_sync_calendar_with_mock_client(tmp_path: Path) -> None:
    repo = LessonRepository(tmp_path / "tutor.db")
    repo.init_schema()

    now = datetime.now()
    date_str = now.strftime("%Y%m%d")
    ics_payload = (
        b"BEGIN:VCALENDAR\r\n"
        b"VERSION:2.0\r\n"
        b"PRODID:-//Test//EN\r\n"
        b"BEGIN:VEVENT\r\n"
        b"UID:ev-1\r\n"
        + f"DTSTART:{date_str}T120000\r\n".encode()
        + f"DTEND:{date_str}T130000\r\n".encode()
        + b"SUMMARY:Dana - Math\r\n"
        b"END:VEVENT\r\n"
        b"END:VCALENDAR\r\n"
    )

    transport = httpx.MockTransport(
        lambda _request: httpx.Response(200, content=ics_payload)
    )
    with httpx.Client(transport=transport) as client:
        synced = sync_calendar(
            repo=repo,
            ical_url="https://example.com/cal.ics",
            default_price=1800,
            client=client,
        )

    assert synced == 1
    lessons = repo.list_lessons(
        now.date().isoformat(),
        now.date().isoformat(),
    )
    assert len(lessons) == 1
    assert lessons[0].student_name == "Dana"
    assert lessons[0].price == 1800
