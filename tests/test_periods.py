from datetime import date

from paydash.periods import resolve_date_range


def test_resolve_default_preset_is_week() -> None:
    result = resolve_date_range(today=date(2026, 12, 19))
    assert result.start_date == "2026-12-14"
    assert result.end_date == "2026-12-20"
    assert result.active_preset == "week"


def test_resolve_day_preset() -> None:
    result = resolve_date_range(preset="day", today=date(2026, 12, 19))
    assert result.start_date == "2026-12-19"
    assert result.end_date == "2026-12-19"
    assert result.active_preset == "day"


def test_resolve_week_preset() -> None:
    # 2026-12-19 is Saturday; week should be Monday 2026-12-14 .. Sunday 2026-12-20
    result = resolve_date_range(preset="week", today=date(2026, 12, 19))
    assert result.start_date == "2026-12-14"
    assert result.end_date == "2026-12-20"
    assert result.active_preset == "week"


def test_resolve_month_preset_february_leap_year() -> None:
    result = resolve_date_range(preset="month", today=date(2024, 2, 10))
    assert result.start_date == "2024-02-01"
    assert result.end_date == "2024-02-29"
    assert result.active_preset == "month"


def test_resolve_year_preset() -> None:
    result = resolve_date_range(preset="year", today=date(2026, 5, 3))
    assert result.start_date == "2026-01-01"
    assert result.end_date == "2026-12-31"
    assert result.active_preset == "year"


def test_resolve_custom_range_overrides_preset() -> None:
    result = resolve_date_range(
        preset="day",
        start="2026-01-05",
        end="2026-01-15",
        today=date(2026, 12, 19),
    )
    assert result.start_date == "2026-01-05"
    assert result.end_date == "2026-01-15"
    assert result.active_preset == "custom"
