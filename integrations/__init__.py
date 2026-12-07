"""Versioned, read-only views of a user-selected Tongxun Notes snapshot."""

import datetime as dt
import hashlib
import json
import math
from pathlib import Path
from types import MappingProxyType

from core import data as desktop

__all__ = ["SCHEMA_VERSION", "DATASETS", "read_snapshot", "read_stream", "query", "dispatch"]
SCHEMA_VERSION = "1.0"
DATASETS = MappingProxyType({
    "focus": ("date", "seconds"),
    "tasks": ("date", "total", "completed"),
    "schedules": ("date", "total", "completed"),
    "reviews": ("date", "text"),
    "agenda": ("date", "kind", "title", "completed", "uid"),
})
_MAX_BYTES = 32 * 1024 * 1024
_PUBLIC_KEYS = {
    "focus": "study_time",
    "tasks": "days",
    "schedules": "schedules",
    "reviews": "diary",
}


def read_snapshot(path):
    """Load UTF-8 JSON from the explicitly supplied file; never rewrite it."""
    with Path(path).open("rb") as stream:
        return read_stream(stream)


def read_stream(stream):
    """Load a snapshot from a binary stream, with the same size limit as a file."""
    blob = stream.read(_MAX_BYTES + 1)
    if len(blob) > _MAX_BYTES:
        raise ValueError("Snapshot exceeds the 32 MiB read limit")
    result = json.loads(blob.decode("utf-8-sig"))
    if not isinstance(result, dict):
        raise ValueError("Snapshot must be a JSON object")
    return result


def _day(value):
    if not isinstance(value, str):
        raise ValueError("Use dates in YYYY-MM-DD format")
    parsed = dt.date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("Use dates in YYYY-MM-DD format")
    return parsed


def _days(start, end):
    first, last = _day(start), _day(start if end is None else end)
    distance = (last - first).days
    if not 0 <= distance <= 365:
        raise ValueError("Choose a forward range of at most 366 days")
    return [(first + dt.timedelta(days=i)).isoformat() for i in range(distance + 1)]


def _seconds(value):
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return max(0, value)
    if isinstance(value, float) and math.isfinite(value):
        return max(0, int(value))
    return 0


def _counts(items):
    return {"total": len(items), "completed": sum(item is True for item in items)}


def _object(value):
    return value if isinstance(value, dict) else {}


def _task_rows(source, day):
    for group, tasks in _object(_object(source).get(day)).items():
        if isinstance(tasks, list):
            for index, task in enumerate(tasks):
                if isinstance(task, dict):
                    yield f"{group}:{index}", task


def _schedule_rows(source, day):
    for index, schedule in enumerate(source if isinstance(source, list) else []):
        if not isinstance(schedule, dict):
            continue
        try:
            if desktop.schedule_occurs(schedule, day):
                yield str(schedule.get("id") or index), schedule
        except (TypeError, ValueError, OverflowError):
            continue


def _schedule_completed(item, day):
    completed = item.get("done_dates")
    return isinstance(completed, list) and day in completed


def _agenda_row(day, kind, key, item):
    title = item.get("text")
    # Keep the calendar ID opaque; never emit the raw category or task key.
    uid = hashlib.sha256(f"{day}|{kind}|{key}".encode("utf-8", "replace")).hexdigest()
    return dict(date=day, kind=kind, title=title if isinstance(title, str) else "",
                completed=(item.get("done") is True if kind == "task"
                           else _schedule_completed(item, day)),
                uid=uid + "@tongxun-notes.local")



def query(snapshot, dataset, start, end=None, *, allow_private_text=False):
    """Return a v1 envelope with one allowlisted row per date, inclusive."""
    if not isinstance(snapshot, dict):
        raise ValueError("Snapshot must be a JSON object")
    if dataset not in DATASETS:
        raise ValueError("Unknown dataset")
    if dataset in ("reviews", "agenda") and allow_private_text is not True:
        raise PermissionError("This dataset requires explicit permission to export private text")
    days = _days(start, end)
    source = snapshot.get(_PUBLIC_KEYS.get(dataset))
    rows = []
    for day in days:
        row = {"date": day}
        if dataset == "focus":
            row["seconds"] = _seconds(_object(source).get(day, 0))
        elif dataset == "tasks":
            row.update(_counts([t.get("done") for _, t in _task_rows(source, day)]))
        elif dataset == "schedules":
            row.update(_counts([_schedule_completed(s, day) for _, s in _schedule_rows(source, day)]))
        elif dataset == "agenda":
            rows.extend(_agenda_row(day, "task", key, t)
                        for key, t in _task_rows(snapshot.get("days"), day))
            rows.extend(_agenda_row(day, "schedule", key, t)
                        for key, t in _schedule_rows(snapshot.get("schedules"), day))
            continue
        else:
            diary = _object(source).get(day)
            row["text"] = diary if isinstance(diary, str) else ""
        rows.append(row)
    return {"schema_version": SCHEMA_VERSION, "dataset": dataset, "rows": rows}


def dispatch(snapshot, dataset, start, end=None, *, sink, allow_private_text=False):
    """Send one allowlisted envelope to a caller-owned callback and return its result."""
    if not callable(sink):
        raise TypeError("sink must be callable")
    envelope = query(snapshot, dataset, start, end, allow_private_text=allow_private_text)
    return sink(envelope)
