from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from backend.core import clock

LONDON = ZoneInfo("Europe/London")


def test_before_rollover_counts_as_previous_day() -> None:
    dt = datetime(2026, 10, 26, 3, 59, tzinfo=LONDON)
    assert clock.day_key_for(dt, rollover=4, zone=LONDON) == "2026-10-25"


def test_at_rollover_is_new_day() -> None:
    dt = datetime(2026, 10, 26, 4, 0, tzinfo=LONDON)
    assert clock.day_key_for(dt, rollover=4, zone=LONDON) == "2026-10-26"


def test_day_key_uses_configured_timezone() -> None:
    # 00:30 UTC in summer = 01:30 BST → still previous logical day
    dt = datetime(2026, 7, 10, 0, 30, tzinfo=UTC)
    assert clock.day_key_for(dt, rollover=4, zone=LONDON) == "2026-07-09"
    assert clock.day_key_for(dt) == "2026-07-09"  # settings: Europe/London, 4


def test_day_bounds_are_24h_normally_and_23h_on_spring_forward() -> None:
    start, end = clock.day_bounds("2026-10-26", rollover=4, zone=LONDON)
    assert end - start == timedelta(hours=24)
    assert start == datetime(2026, 10, 26, 4, 0, tzinfo=UTC)  # GMT after 25 Oct
    # BST starts 29 Mar 2026 01:00 UTC; logical day 28 Mar runs 04:00 GMT → 04:00 BST = 23h
    start, end = clock.day_bounds("2026-03-28", rollover=4, zone=LONDON)
    assert end - start == timedelta(hours=23)


def test_week_helpers() -> None:
    assert clock.week_key_for("2026-10-26") == "2026-W44"
    assert clock.week_bounds("2026-W44") == ("2026-10-26", "2026-11-01")
    assert clock.weekday("2026-10-26") == 0
    assert clock.shift_day("2026-10-31", 1) == "2026-11-01"
    assert clock.days_in_range("2026-10-30", "2026-11-01") == [
        "2026-10-30",
        "2026-10-31",
        "2026-11-01",
    ]


def test_local_hour_dow() -> None:
    dt = datetime(2026, 7, 10, 8, 15, tzinfo=UTC)  # 09:15 BST, Friday
    assert clock.local_hour_dow(dt) == (9, 4)
