"""RFC 5545 all-day events for the local, opt-in agenda export."""

import datetime as dt
import re


def _escape(text):
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    return (text.replace("\\", "\\\\").replace("\r\n", "\n").replace("\r", "\n")
            .replace("\n", r"\n").replace(",", r"\,").replace(";", r"\;"))


def _fold(line):
    segment, size, pieces = [], 0, []
    for char in line:
        width = len(char.encode("utf-8"))
        if size + width > 75:
            pieces.append("".join(segment))
            segment, size = [" "], 1
        segment.append(char)
        size += width
    pieces.append("".join(segment))
    return "\r\n".join(pieces)


def render_agenda(rows, *, now=None):
    """Render the allowlisted agenda rows as all-day VEVENTs; no network or account needed."""
    now = now or dt.datetime.now(dt.timezone.utc)
    stamp = now.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    parts = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Tongxun Notes//Agenda v1//ZH",
             "CALSCALE:GREGORIAN"]
    for row in rows:
        date = dt.date.fromisoformat(row["date"])
        if date == dt.date.max:
            raise ValueError("Selected date exceeds the supported calendar range")
        suffix = "已完成" if row["completed"] else "待办"
        parts.extend(["BEGIN:VEVENT", f"UID:{_escape(row['uid'])}", f"DTSTAMP:{stamp}",
                      f"DTSTART;VALUE=DATE:{date.isoformat().replace('-', '')}",
                      f"DTEND;VALUE=DATE:{(date + dt.timedelta(days=1)).isoformat().replace('-', '')}",
                      f"SUMMARY:{_escape(row['title'] or ('日程' if row['kind'] == 'schedule' else '任务'))}",
                      f"DESCRIPTION:{suffix}", "END:VEVENT"])
    parts.append("END:VCALENDAR")
    return "\r\n".join(_fold(x) for x in parts) + "\r\n"
