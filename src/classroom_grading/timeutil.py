"""Timezone-aware helpers. Nothing here calls the system clock except ``now_in``."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo


def now_in(tz_name: str) -> datetime:
    """Current time as an aware datetime in the given IANA timezone."""
    return datetime.now(ZoneInfo(tz_name))


def parse_instant(value: str) -> datetime:
    """Parse an RFC 3339 timestamp such as ``2026-09-20T08:15:00.123Z`` into an aware datetime."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def parse_cli_instant(value: str, tz_name: str) -> datetime:
    """Parse a user supplied instant; naive values are read in ``tz_name``."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=ZoneInfo(tz_name))


def start_of_day(day: date, tz_name: str) -> datetime:
    return datetime.combine(day, time.min, tzinfo=ZoneInfo(tz_name))


def end_of_day(day: date, tz_name: str) -> datetime:
    """Last instant of ``day`` (exclusive upper bound is the next midnight)."""
    return start_of_day(day + timedelta(days=1), tz_name) - timedelta(microseconds=1)


def days_between(earlier: datetime, later: datetime) -> int:
    """Whole days from ``earlier`` to ``later`` (floor)."""
    return (later - earlier).days
