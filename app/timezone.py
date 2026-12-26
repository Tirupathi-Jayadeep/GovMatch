"""Timezone utilities for GovMatch — Indian Standard Time (Asia/Kolkata / UTC+5:30) (Finding E6)."""

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def now_ist() -> datetime:
    """Return the current datetime in Asia/Kolkata timezone."""
    return datetime.now(IST)


def today_ist() -> date:
    """Return current date in Asia/Kolkata timezone."""
    return now_ist().date()


def to_ist(dt: datetime) -> datetime:
    """Convert an existing datetime (naive or UTC) to Asia/Kolkata."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST)


def is_deadline_passed(deadline: date) -> bool:
    """Check if an application deadline date has expired as of Asia/Kolkata today."""
    return deadline < today_ist()


def format_ist(dt: datetime, fmt: str = "%d %b %Y, %I:%M %p IST") -> str:
    """Format a datetime in Asia/Kolkata timezone."""
    return to_ist(dt).strftime(fmt)

