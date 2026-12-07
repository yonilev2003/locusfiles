"""Time parsing for the search filters, and Unix times back to text, in the user's own timezone.

Moved out of mcp_server.py without a change of behaviour (the clock is a parameter where a caller wants its own).
Imports no MCP, network or hosted code: the Engine (service.py), the CLI and the MCP server share it."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo


def local_now() -> datetime:
    return datetime.now().astimezone()


def tz_name(now: datetime) -> str:
    """The user's timezone as a name for the result header: $TZ, else the zoneinfo name behind
    /etc/localtime, else the abbreviation the C library reports (always followed by the UTC offset)."""
    env = os.environ.get("TZ", "").strip().lstrip(":")
    if env:
        return env
    try:
        target = os.path.realpath("/etc/localtime")
    except OSError:
        target = ""
    marker = "zoneinfo/"
    if marker in target:
        return target.split(marker, 1)[1]
    return now.tzname() or "local time"


def utc_offset(now: datetime) -> str:
    total = int((now.utcoffset() or timedelta(0)).total_seconds())
    sign = "+" if total >= 0 else "-"
    hours, rest = divmod(abs(total), 3600)
    return f"UTC{sign}{hours:02d}:{rest // 60:02d}"


def iso_local(ts: float) -> str:
    """A Unix time as ISO 8601 in the user's local timezone, with its offset. A recorded modified time
    no calendar can show (a corrupt file; datetime stops at year 9999) comes back as plain text instead
    of raising out of a search."""
    try:
        return datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")
    except (ValueError, OverflowError, OSError):
        return f"unrepresentable ({ts!r} s since 1970)"


def as_local(naive: datetime, now: datetime | None = None) -> datetime:
    """A naive time as the user's local time. With a region name for the zone (Asia/Jerusalem, from $TZ or
    /etc/localtime) the zone database decides, which gives the same answer on macOS and Linux: a time in a
    spring-forward gap is read with the offset in force before the gap (PEP 495). Otherwise the C library decides."""
    name = tz_name(now if now is not None else local_now())
    if "/" in name:
        try:
            return naive.replace(tzinfo=ZoneInfo(name))
        except (ValueError, OSError, KeyError):  # ZoneInfoNotFoundError is a KeyError
            pass
    return naive.astimezone()


def parse_when(value: str | None, name: str, *, now: datetime | None = None) -> float | None:
    """ISO 8601 text to a Unix time; no offset means the user's local timezone. None passes through."""
    if value is None:
        return None
    text = value.strip()
    if not text:
        raise ValueError(f"{name} is empty; give an ISO 8601 time such as 2026-10-22 or 2026-10-22T09:00.")
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(
            f"{name} {value!r} is not an ISO 8601 date or time. Use for example 2026-10-22 or 2026-10-22T09:00 "
            "(no offset means the user's local timezone)."
        ) from None
    try:
        if moment.tzinfo is None:
            moment = as_local(moment, now)  # a naive value is local time
        ts = moment.timestamp()
        # The same answer on every OS: the C libraries disagree about years 0001 and 9999, so refuse them here.
        year = datetime.fromtimestamp(ts, UTC).year
        if year <= 1 or year >= 9999:
            raise ValueError(year)
        datetime.fromtimestamp(ts).astimezone()  # the result header prints it in local time: refuse what it cannot
    except (ValueError, OverflowError, OSError):  # year 0001 or 9999 can fall outside the local calendar
        raise ValueError(
            f"{name} {value!r} is outside the range of dates Locus can use. Give a date such as 2026-10-22 "
            "or 2026-10-22T09:00."
        ) from None
    return ts
