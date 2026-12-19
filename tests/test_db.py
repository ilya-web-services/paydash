from pathlib import Path

from paydash.db import LessonRepository
from paydash.models import ParsedEvent


def test_repository_lesson_lifecycle(tmp_path: Path) -> None:
    repo = LessonRepository(tmp_path / "nested" / "tutor.db")
    repo.init_schema()

    events = [
        ParsedEvent(
            lesson_key="uid1_2026-12-10",
            title="Алиса - математика",
            student_name="Алиса",
            lesson_date="2026-12-10",
        ),
        ParsedEvent(
            lesson_key="uid2_2026-12-12",
            title="Боб (физика)",
            student_name="Боб",
            lesson_date="2026-12-12",
        ),
    ]
    count = repo.upsert_synced_lessons(events, default_price=1500)
    assert count == 2

    lessons = repo.list_lessons("2026-12-01", "2026-12-31")
    assert [lesson.event_uid for lesson in lessons] == [
        "uid2_2026-12-12",
        "uid1_2026-12-10",
    ]

    totals = repo.get_period_totals("2026-12-01", "2026-12-31")
    assert totals.earned == 0
    assert totals.pending == 3000
    assert totals.total_lessons == 2

    repo.update_lesson_price("uid1_2026-12-10", 2000)
    repo.toggle_lesson_payment("uid1_2026-12-10")

    totals_after = repo.get_period_totals("2026-12-01", "2026-12-31")
    assert totals_after.earned == 2000
    assert totals_after.pending == 1500


def test_subscription_marks_matching_lessons_paid(tmp_path: Path) -> None:
    repo = LessonRepository(tmp_path / "tutor.db")
    repo.init_schema()

    repo.upsert_synced_lessons(
        [
            ParsedEvent(
                lesson_key="u1_2026-12-05",
                title="Алиса",
                student_name="Алиса",
                lesson_date="2026-12-05",
            ),
            ParsedEvent(
                lesson_key="u1_2026-12-25",
                title="Алиса",
                student_name="Алиса",
                lesson_date="2026-12-25",
            ),
        ],
        default_price=1500,
    )

    repo.add_subscription("  алиса ", "2026-12-01", "2026-12-15")

    lessons = {
        lesson.event_uid: lesson
        for lesson in repo.list_lessons("2026-12-01", "2026-12-31")
    }
    assert lessons["u1_2026-12-05"].is_paid is True
    assert lessons["u1_2026-12-05"].paid_via_sub is True
    assert lessons["u1_2026-12-25"].is_paid is False
    assert lessons["u1_2026-12-25"].paid_via_sub is False

    subs = repo.list_subscriptions()
    assert len(subs) == 1
    assert subs[0].student_name == "алиса"


def test_student_rate_propagates_to_unpaid_and_future_lessons(tmp_path: Path) -> None:
    repo = LessonRepository(tmp_path / "tutor.db")
    repo.init_schema()

    repo.upsert_synced_lessons(
        [
            ParsedEvent(
                lesson_key="r1_2026-12-01",
                title="Рита - английский",
                student_name="Рита",
                lesson_date="2026-12-01",
                lesson_time="14:00",
            ),
            ParsedEvent(
                lesson_key="r2_2026-12-08",
                title="Рита - английский",
                student_name="Рита",
                lesson_date="2026-12-08",
                lesson_time="14:00",
            ),
        ],
        default_price=1500,
    )
    # Mark first lesson paid at 1500; second remains unpaid
    repo.toggle_lesson_payment("r1_2026-12-01")

    # Update unpaid lesson price to 1200 -> binds 1200 to Рита
    repo.update_lesson_price("r2_2026-12-08", 1200)

    # New future lesson for Рита should automatically use 1200
    repo.upsert_synced_lessons(
        [
            ParsedEvent(
                lesson_key="r3_2026-12-15",
                title="Рита - английский",
                student_name="Рита",
                lesson_date="2026-12-15",
                lesson_time="14:00",
            )
        ],
        default_price=1500,
    )

    lessons = {lesson.event_uid: lesson for lesson in repo.list_all_lessons()}
    assert lessons["r1_2026-12-01"].price == 1500
    assert lessons["r2_2026-12-08"].price == 1200
    assert lessons["r3_2026-12-15"].price == 1200

    # Raising Рита's rate to 1700 updates all unpaid lessons to 1700
    repo.set_student_rate("рита", 1700)
    lessons_after = {lesson.event_uid: lesson for lesson in repo.list_all_lessons()}
    assert lessons_after["r1_2026-12-01"].price == 1500
    assert lessons_after["r2_2026-12-08"].price == 1700
    assert lessons_after["r3_2026-12-15"].price == 1700
