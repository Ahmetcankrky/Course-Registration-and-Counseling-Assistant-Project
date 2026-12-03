from datetime import time
from types import SimpleNamespace as Row

import pytest

from core.services.academic import (
    AcademicDataError, calculate_progress, latest_by_course, meeting_conflicts, prerequisite_failure,
)


@pytest.fixture
def requirement():
    return Row(course_id=1, course=Row(code="SYN301"), prerequisite_id=2,
               prerequisite=Row(code="SYN201"), minimum_grade="DD")


@pytest.mark.parametrize("grade,minimum,expected", [
    (None, "DD", "BR-07"), ("FF", "DD", "BR-07"), ("DZ", "DD", "BR-07"),
    ("DD", "", None), ("DC", "DD", None), ("DD", "DC", "BR-07"),
    ("BA", "BB", None), ("ZZ", "DD", "BR-07"), ("AA", "ZZ", "BR-07"),
])
def test_prerequisite_order_and_grade_codes(requirement, grade, minimum, expected):
    requirement.minimum_grade = minimum
    error = prerequisite_failure(requirement, Row(grade=grade) if grade is not None else None)
    assert (error["rule_id"] if error else None) == expected
    if error:
        assert error["actual_grade"] == grade
        assert error["prerequisite_code"] == "SYN201"
        assert error["minimum_grade"] == minimum


def test_latest_attempt_uses_attempt_number():
    older = Row(course_id=2, attempt_no=1, grade="AA")
    latest = Row(course_id=2, attempt_no=2, grade="FF")
    assert latest_by_course([latest, older]) == {2: latest}


def fake_section(pk, meetings):
    rows = [
        Row(pk=index, weekday=day, start_time=time(*start), end_time=time(*end))
        for index, (day, start, end) in enumerate(meetings)
    ]
    return Row(pk=pk, course=Row(code=f"SYN{pk}"), sectionschedule_set=Row(all=lambda: rows))


@pytest.mark.parametrize("weekday,start,expected", [
    (1, (10, 30), True), (1, (11, 0), False), (2, (10, 30), False),
])
def test_weekly_meeting_boundaries(weekday, start, expected):
    a = fake_section(1, [(1, (10, 0), (11, 0))])
    b = fake_section(2, [(weekday, start, (12, 0))])
    errors = meeting_conflicts(a, b, "BR-09")
    assert bool(errors) is expected
    if expected:
        assert errors[0]["first"]["section_id"] == 1
        assert errors[0]["second"]["start_time"] == "10:30:00"


def test_considers_each_meeting_and_ignores_self():
    a = fake_section(1, [(1, (9, 0), (10, 0)), (3, (10, 0), (12, 0))])
    b = fake_section(2, [(3, (9, 0), (10, 30)), (3, (10, 30), (11, 0))])
    assert len(meeting_conflicts(a, b, "BR-09")) == 2
    assert meeting_conflicts(a, a, "BR-09") == []


def attempt(course_id, number, akts, grade):
    return Row(course_id=course_id, attempt_no=number, course=Row(akts=akts), grade=grade)


def test_progress_caps_and_weighted_latest_attempt():
    result = calculate_progress([
        attempt(1, 1, 250, "FF"), attempt(1, 2, 250, "BA"),
        attempt(2, 1, 20, "FF"), attempt(2, 2, 20, ""),
        attempt(3, 1, 40, "DD"),
    ], {"CORE": 240, "ELECTIVE": 20}, {1: "CORE", 2: "ELECTIVE", 3: "ELECTIVE"})
    assert result["categories"]["CORE"]["completed_akts"] == 240
    assert result["categories"]["ELECTIVE"]["completed_akts"] == 20
    assert result["total_completed_akts"] == 260
    assert result["total_remaining_akts"] == 0
    assert result["completion_percentage"] == 100
    assert result["cgpa"] == 3.16


def test_empty_transcript_and_unknown_grade():
    targets = {"CORE": 180, "ELECTIVE": 60}
    result = calculate_progress([], targets, {})
    assert result["total_remaining_akts"] == 240
    assert result["completion_percentage"] == 0
    assert result["cgpa"] is None
    with pytest.raises(AcademicDataError):
        calculate_progress([attempt(1, 1, 6, "ZZ")], targets, {})


def test_newer_blank_attempt_excludes_course_from_credits_and_cgpa(requirement):
    attempts = [attempt(2, 1, 6, "AA"), attempt(2, 2, 6, "")]
    result = calculate_progress(attempts, {"CORE": 180, "ELECTIVE": 60}, {2: "CORE"})
    assert result["total_completed_akts"] == 0
    assert result["cgpa"] is None
    failure = prerequisite_failure(requirement, latest_by_course(attempts)[2])
    assert failure["rule_id"] == "BR-07"
    assert failure["actual_grade"] == ""


@pytest.mark.parametrize("grade", ["ZZ", " "])
def test_invalid_newer_attempt_does_not_fall_back_to_old_pass(grade):
    attempts = [attempt(2, 1, 6, "AA"), attempt(2, 2, 6, grade)]
    with pytest.raises(AcademicDataError) as error:
        calculate_progress(attempts, {"CORE": 180, "ELECTIVE": 60}, {2: "CORE"})
    assert error.value.error["rule_id"] == "BR-19"
    assert error.value.error["actual_grade"] == grade
    assert error.value.error["course_id"] == 2
