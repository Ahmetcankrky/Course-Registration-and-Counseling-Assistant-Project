import json
from datetime import datetime

import pytest

from core.services.calendar import CalendarConfigurationError, window_error


def test_requires_explicit_calendar(monkeypatch):
    monkeypatch.delenv("ACADEMIC_CALENDAR_FILE", raising=False)
    with pytest.raises(CalendarConfigurationError):
        window_error("2026-FALL", "REGISTER")


def test_invalid_calendar_fails_closed(tmp_path, monkeypatch):
    path = tmp_path / "academic.json"
    path.write_text('{"2026-FALL": {}}')
    monkeypatch.setenv("ACADEMIC_CALENDAR_FILE", str(path))
    with pytest.raises(CalendarConfigurationError):
        window_error("2026-FALL", "REGISTER")


def test_term_and_half_open_timezone_windows(tmp_path, monkeypatch):
    bounds = {"opens_at": "2026-01-01T09:00:00+03:00", "closes_at": "2026-01-01T10:00:00+03:00"}
    path = tmp_path / "academic.json"
    path.write_text(json.dumps({"2026-FALL": {"registration": bounds, "add_drop": bounds}}))
    monkeypatch.setenv("ACADEMIC_CALENDAR_FILE", str(path))
    assert window_error("2026-FALL", "REGISTER", datetime.fromisoformat("2026-01-01T06:00:00+00:00")) is None
    assert window_error("2026-FALL", "DROP", datetime.fromisoformat("2026-01-01T07:00:00+00:00"))["rule_id"] == "BR-05"
    assert window_error("2027-FALL", "REGISTER")["rule_id"] == "UNKNOWN_TERM"


@pytest.mark.parametrize("kind", ["duplicate", "naive", "reversed"])
def test_calendar_rejects_ambiguous_or_malformed_windows(tmp_path, monkeypatch, kind):
    path = tmp_path / "academic.json"
    bounds = {"opens_at": "2026-01-01T09:00:00+03:00", "closes_at": "2026-01-01T10:00:00+03:00"}
    windows = {"registration": dict(bounds), "add_drop": bounds}
    if kind == "naive":
        windows["registration"]["opens_at"] = "2026-01-01T09:00:00"
    if kind == "reversed":
        windows["registration"]["opens_at"] = "2026-01-01T12:00:00+03:00"
    if kind == "duplicate":
        entry = json.dumps(windows)
        path.write_text('{"2026-FALL": ' + entry + ', "2026-FALL": ' + entry + '}')
    else:
        path.write_text(json.dumps({"2026-FALL": windows}))
    monkeypatch.setenv("ACADEMIC_CALENDAR_FILE", str(path))
    with pytest.raises(CalendarConfigurationError):
        window_error("2026-FALL", "REGISTER")
