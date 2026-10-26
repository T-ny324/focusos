"""Time helpers. All timestamps are stored as aware UTC datetimes.

A "day" runs from the rollover hour (default 04:00 Europe/London) to the next rollover,
so a session at 01:30 counts towards the previous calendar date. `DayKey` is "YYYY-MM-DD".
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from backend.core.settings import get_settings

DayKey = str
WeekKey = str  # ISO "YYYY-Www"


def tz() -> ZoneInfo:
    return ZoneInfo(get_settings().timezone)


def rollover_hour() -> int:
    return get_settings().day_rollover_hour


def now_utc() -> datetime:
    return datetime.now(UTC)


def now_local() -> datetime:
    return now_utc().astimezone(tz())


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def day_key_for(
    dt: datetime, *, rollover: int | None = None, zone: ZoneInfo | None = None
) -> DayKey:
    local = ensure_utc(dt).astimezone(zone or tz())
    if local.hour < (rollover_hour() if rollover is None else rollover):
        local = local - timedelta(days=1)
    return local.date().isoformat()


def today_key() -> DayKey:
    return day_key_for(now_utc())


def parse_day_key(day_key: DayKey) -> date:
    return date.fromisoformat(day_key)


def shift_day(day_key: DayKey, days: int) -> DayKey:
    return (parse_day_key(day_key) + timedelta(days=days)).isoformat()


def day_bounds(
    day_key: DayKey, *, rollover: int | None = None, zone: ZoneInfo | None = None
) -> tuple[datetime, datetime]:
    """[start, end) of the logical day in UTC."""
    zone = zone or tz()
    hour = rollover_hour() if rollover is None else rollover
    d = parse_day_key(day_key)
    start_local = datetime(d.year, d.month, d.day, hour, 0, 0, tzinfo=zone)
    end_local = datetime.combine(d + timedelta(days=1), start_local.timetz()).replace(tzinfo=zone)
    return start_local.astimezone(UTC), end_local.astimezone(UTC)


def weekday(day_key: DayKey) -> int:
    """0 = Monday ... 6 = Sunday."""
    return parse_day_key(day_key).weekday()


def week_key_for(day_key: DayKey) -> WeekKey:
    iso = parse_day_key(day_key).isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def week_bounds(week_key: WeekKey) -> tuple[DayKey, DayKey]:
    """First (Monday) and last (Sunday) DayKey of an ISO week."""
    year_s, week_s = week_key.split("-W")
    monday = date.fromisocalendar(int(year_s), int(week_s), 1)
    return monday.isoformat(), (monday + timedelta(days=6)).isoformat()


def days_in_range(start: DayKey, end: DayKey) -> list[DayKey]:
    """Inclusive list of DayKeys."""
    out: list[DayKey] = []
    cur = parse_day_key(start)
    last = parse_day_key(end)
    while cur <= last:
        out.append(cur.isoformat())
        cur += timedelta(days=1)
    return out


def local_hour_dow(dt: datetime) -> tuple[int, int]:
    """(hour 0-23, weekday 0-6) in the configured timezone, for focus heatmaps."""
    local = ensure_utc(dt).astimezone(tz())
    return local.hour, local.weekday()
