"""Domain data models for lessons, subscriptions, and analytics."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Lesson:
    """Represents a single scheduled or completed tutoring lesson.

    Attributes:
        event_uid: Unique identifier combining calendar UID and lesson date.
        title: Event summary/title from the calendar.
        student_name: Extracted student name.
        lesson_date: ISO-8601 date string (YYYY-MM-DD).
        lesson_time: Start time in HH:MM format, or empty string for all-day.
        price: Lesson price in the configured currency.
        is_paid: Whether the lesson has been marked as paid.
        paid_via_sub: Whether payment was automatically applied via subscription.
    """

    event_uid: str
    title: str
    student_name: str
    lesson_date: str
    lesson_time: str
    price: int
    is_paid: bool
    paid_via_sub: bool


@dataclass(frozen=True)
class Subscription:
    """Represents a prepaid student subscription covering a date range.

    Attributes:
        id: Auto-incremented database identifier.
        student_name: Student name matched case-insensitively against lessons.
        valid_from: Inclusive start date in ISO-8601 format.
        valid_until: Inclusive end date in ISO-8601 format.
    """

    id: int
    student_name: str
    valid_from: str
    valid_until: str


@dataclass(frozen=True)
class PeriodTotals:
    """Aggregated payment statistics for a selected date range.

    Attributes:
        earned: Sum of prices for paid lessons.
        pending: Sum of prices for unpaid lessons.
        total_lessons: Total number of lessons in the period.
    """

    earned: int
    pending: int
    total_lessons: int


@dataclass(frozen=True)
class DateRange:
    """Resolved inclusive date window and its active UI preset name.

    Attributes:
        start_date: Inclusive start date in ISO-8601 format.
        end_date: Inclusive end date in ISO-8601 format.
        active_preset: Active preset key (day, week, month, year, or custom).
    """

    start_date: str
    end_date: str
    active_preset: str


@dataclass(frozen=True)
class ParsedEvent:
    """Normalized calendar event ready to be persisted as a lesson.

    Attributes:
        lesson_key: Unique key combining calendar UID and lesson date.
        title: Event summary/title.
        student_name: Extracted student name.
        lesson_date: ISO-8601 date string (YYYY-MM-DD).
        lesson_time: Start time in HH:MM format, or empty string for all-day.
    """

    lesson_key: str
    title: str
    student_name: str
    lesson_date: str
    lesson_time: str = ""


@dataclass(frozen=True)
class StudentRate:
    """Represents a student's bound lesson price.

    Attributes:
        name: Student name.
        price: Bound lesson price for this student.
    """

    name: str
    price: int
