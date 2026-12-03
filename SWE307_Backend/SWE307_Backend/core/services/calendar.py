import json
import os
from datetime import datetime
from pathlib import Path

from django.utils import timezone


class CalendarConfigurationError(Exception):
    pass


WINDOWS = {"REGISTER": "registration", "DROP": "add_drop"}


def unique_calendar_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate calendar key")
        result[key] = value
    return result


def load_calendar():
    path = os.environ.get("ACADEMIC_CALENDAR_FILE")
    if not path:
        raise CalendarConfigurationError("Academic calendar is not configured.")
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique_calendar_keys)
        if not isinstance(raw, dict) or not raw:
            raise ValueError
        calendar = {}
        for term, windows in raw.items():
            if not term or len(term) > 20 or term.strip() != term:
                raise ValueError
            calendar[term] = {}
            for window in WINDOWS.values():
                bounds = windows[window]
                start = datetime.fromisoformat(bounds["opens_at"])
                end = datetime.fromisoformat(bounds["closes_at"])
                if not (timezone.is_aware(start) and timezone.is_aware(end) and start < end):
                    raise ValueError
                calendar[term][window] = (start, end)
        return calendar
    except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
        raise CalendarConfigurationError("Academic calendar is invalid or unavailable.") from exc


def window_error(term, request_type, now=None):
    calendar = load_calendar()
    if term not in calendar:
        return {
            "rule_id": "UNKNOWN_TERM",
            "message": "The academic term is not configured.",
            "corrective_action": "Select a configured academic term.",
        }
    name = WINDOWS[request_type]
    opens_at, closes_at = calendar[term][name]
    if not opens_at <= (now if now is not None else timezone.now()) < closes_at:
        return {
            "rule_id": "BR-05",
            "code": "WINDOW_CLOSED",
            "message": f"The {name.replace('_', '/')} window is closed.",
            "corrective_action": "Submit during the applicable academic window.",
        }
    return None
