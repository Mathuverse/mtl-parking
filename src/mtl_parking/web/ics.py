"""A move-by reminder as an iCalendar event (RFC 5545). Built on request, never stored."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

EVENT_MINUTES = 15
ALARM_BEFORE_MINUTES = 30
LINE_OCTETS = 75
SPACE = 0x20  # control characters below it (except tab and newline) are not allowed in text


def _escape(text: str) -> str:
    text = text.replace("\r\n", "\n")
    text = "".join(ch for ch in text if ch in "\n\t" or (ord(ch) >= SPACE and ch != "\x7f"))
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    """Lines longer than 75 octets continue on the next line after a space (RFC 5545, 3.1)."""
    out: list[str] = []
    chunk = ""
    for ch in line:
        limit = LINE_OCTETS if not out else LINE_OCTETS - 1
        if len((chunk + ch).encode()) > limit:
            out.append(chunk)
            chunk = ch
        else:
            chunk += ch
    out.append(chunk)
    return "\r\n ".join(out)


def _utc(t: datetime) -> str:
    return t.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def move_by_event(  # noqa: PLR0913 - the event's fields
    move_by: datetime,
    summary: str,
    description: str,
    location: str,
    *,
    now: datetime,
    uid: str | None = None,
) -> str:
    """An event at the move-by time with an alarm half an hour before."""
    if move_by.tzinfo is None or now.tzinfo is None:
        raise ValueError("times must be timezone-aware")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//mtl-parking//Can I Park Here MTL//FR",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:{uid or uuid.uuid4()}@mtl-parking",
        f"DTSTAMP:{_utc(now)}",
        f"DTSTART:{_utc(move_by)}",
        f"DTEND:{_utc(move_by + timedelta(minutes=EVENT_MINUTES))}",
        f"SUMMARY:{_escape(summary)}",
        f"DESCRIPTION:{_escape(description)}",
        f"LOCATION:{_escape(location)}",
        "BEGIN:VALARM",
        "ACTION:DISPLAY",
        f"DESCRIPTION:{_escape(summary)}",
        f"TRIGGER:-PT{ALARM_BEFORE_MINUTES}M",
        "END:VALARM",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(_fold(x) for x in lines) + "\r\n"
