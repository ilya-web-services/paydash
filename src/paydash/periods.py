"""Date range preset resolution for dashboard filtering."""

from __future__ import annotations

from datetime import date, timedelta

from paydash.models import DateRange


def resolve_date_range(
    preset: str | None = "week",
    start: str | None = None,
    end: str | None = None,
    today: date | None = None,
) -> DateRange:
    """Resolve an inclusive ISO date range from a preset or explicit bounds.

    Explicit ``start`` and ``end`` parameters take precedence over ``preset``.

    Args:
        preset: Named preset (``"day"``, ``"week"``, ``"month"``, or ``"year"``).
        start: Optional explicit start date (YYYY-MM-DD).
        end: Optional explicit end date (YYYY-MM-DD).
        today: Reference date, defaulting to ``date.today()``.

    Returns:
        A DateRange with ISO-formatted bounds and the active preset label.
    """
    if start and end:
        return DateRange(start_date=start, end_date=end, active_preset="custom")

    ref = today or date.today()

    if preset == "day":
        iso = ref.isoformat()
        return DateRange(start_date=iso, end_date=iso, active_preset="day")

    if preset == "month":
        first_of_month = ref.replace(day=1)
        next_month = (ref.replace(day=28) + timedelta(days=4)).replace(day=1)
        last_of_month = next_month - timedelta(days=1)
        return DateRange(
            start_date=first_of_month.isoformat(),
            end_date=last_of_month.isoformat(),
            active_preset="month",
        )

    if preset == "year":
        return DateRange(
            start_date=f"{ref.year}-01-01",
            end_date=f"{ref.year}-12-31",
            active_preset="year",
        )

    monday = ref - timedelta(days=ref.weekday())
    sunday = monday + timedelta(days=6)
    return DateRange(
        start_date=monday.isoformat(),
        end_date=sunday.isoformat(),
        active_preset="week",
    )
