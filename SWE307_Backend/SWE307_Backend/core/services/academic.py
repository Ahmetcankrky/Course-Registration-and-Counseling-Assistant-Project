from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from itertools import combinations

from core.models import (
    CurriculumCourse, CurriculumRequirement, Enrollment, Prerequisite, TranscriptRecord,
)


GRADE_POINTS = {
    grade: Decimal(points)
    for grade, points in (
        ("AA", "4.00"), ("BA", "3.50"), ("BB", "3.00"),
        ("CB", "2.50"), ("CC", "2.00"), ("DC", "1.50"),
        ("DD", "1.00"), ("FF", "0.00"), ("DZ", "0.00"),
    )
}
PASSING = {grade for grade, points in GRADE_POINTS.items() if points > 0}
PROGRAMME_AKTS = 240


def issue(rule_id, message, corrective_action, **details):
    return {
        "rule_id": rule_id,
        "message": message,
        "corrective_action": corrective_action,
        **details,
    }


def latest_by_course(attempts):
    latest = {}
    for attempt in attempts:
        current = latest.get(attempt.course_id)
        if current is None or attempt.attempt_no > current.attempt_no:
            latest[attempt.course_id] = attempt
    return latest


def prerequisite_failure(requirement, attempt):
    minimum = requirement.minimum_grade or "DD"
    actual = attempt.grade if attempt else None
    if minimum not in GRADE_POINTS:
        rule, message, action = (
            "BR-07", "The prerequisite has an unknown minimum grade.",
            "Ask the academic office to correct the prerequisite configuration.",
        )
    elif not actual:
        rule, message, action = (
            "BR-07", "A required prerequisite grade is missing.",
            "Complete the prerequisite or ask the academic office to update your transcript.",
        )
    elif actual not in GRADE_POINTS:
        rule, message, action = (
            "BR-07", "The prerequisite grade is unrecognized.",
            "Ask the academic office to correct your transcript.",
        )
    elif actual not in PASSING or GRADE_POINTS[actual] < GRADE_POINTS[minimum]:
        rule, message, action = (
            "BR-07", "The latest prerequisite grade does not meet the minimum.",
            "Meet the prerequisite grade requirement before registering.",
        )
    else:
        return None
    return issue(
        rule, message, action,
        course_id=requirement.course_id, course_code=requirement.course.code,
        prerequisite_id=requirement.prerequisite_id,
        prerequisite_code=requirement.prerequisite.code,
        actual_grade=actual, minimum_grade=minimum,
    )


def validate_prerequisites(student, sections):
    requirements = list(Prerequisite.objects.filter(
        course_id__in={section.course_id for section in sections},
    ).select_related("course", "prerequisite").order_by("course_id", "prerequisite_id"))
    attempts = latest_by_course(TranscriptRecord.objects.filter(
        student=student, course_id__in={row.prerequisite_id for row in requirements},
    ))
    errors = []
    for requirement in requirements:
        failure = prerequisite_failure(requirement, attempts.get(requirement.prerequisite_id))
        if failure:
            errors.append(failure)
    return errors


def enrolled_in_term(student, term):
    enrollments = Enrollment.objects.filter(student=student, section__term=term).select_related(
        "section__course",
    ).prefetch_related("section__sectionschedule_set").order_by("section_id")
    return [row for row in enrollments if row.section.term == term]


def meeting_details(section, meeting):
    return {
        "section_id": section.pk, "course_code": section.course.code,
        "weekday": meeting.weekday, "start_time": meeting.start_time.isoformat(),
        "end_time": meeting.end_time.isoformat(),
    }


def meeting_conflicts(first, second, rule):
    if first.pk == second.pk:
        return []
    errors = []
    for a in sorted(first.sectionschedule_set.all(), key=lambda row: row.pk):
        for b in sorted(second.sectionschedule_set.all(), key=lambda row: row.pk):
            if a.weekday == b.weekday and a.start_time < b.end_time and b.start_time < a.end_time:
                errors.append(issue(
                    rule, "Two weekly meetings overlap.", "Choose a section with a different meeting time.",
                    first=meeting_details(first, a), second=meeting_details(second, b),
                ))
    return errors


def validate_conflicts(student, sections, term, enrollments=None):
    if enrollments is None:
        enrollments = enrolled_in_term(student, term)
    errors = []
    for first, second in combinations(sections, 2):
        errors.extend(meeting_conflicts(first, second, "BR-09"))
    for section in sections:
        for enrollment in enrollments:
            errors.extend(meeting_conflicts(section, enrollment.section, "BR-10"))
    return errors


class AcademicDataError(Exception):
    def __init__(self, error):
        self.error = error


def calculate_progress(attempts, targets, category_by_course):
    earned = defaultdict(int)
    weighted = Decimal(0)
    graded_akts = 0
    for attempt in latest_by_course(attempts).values():
        grade = attempt.grade
        if not grade:
            # The prototype omits attempts without a coefficient from both CGPA terms.
            continue
        if grade not in GRADE_POINTS:
            raise AcademicDataError(issue(
                "BR-19", "The transcript contains an unrecognized grade.",
                "Ask the academic office to correct your transcript.",
                course_id=attempt.course_id, actual_grade=grade,
            ))
        akts = attempt.course.akts
        weighted += akts * GRADE_POINTS[grade]
        graded_akts += akts
        if grade in PASSING and attempt.course_id in category_by_course:
            earned[category_by_course[attempt.course_id]] += akts

    categories = {}
    for category in ("CORE", "ELECTIVE"):
        required = targets[category]
        completed = min(required, earned[category])
        categories[category] = {
            "required_akts": required,
            "completed_akts": completed,
            "remaining_akts": max(0, required - completed),
        }
    completed = sum(row["completed_akts"] for row in categories.values())
    percentage = min(Decimal(100), Decimal(completed) * 100 / PROGRAMME_AKTS)
    return {
        "categories": categories,
        "total_required_akts": PROGRAMME_AKTS,
        "total_completed_akts": completed,
        "total_remaining_akts": max(0, PROGRAMME_AKTS - completed),
        "completion_percentage": float(percentage.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        "cgpa": float((weighted / graded_akts).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP,
        )) if graded_akts else None,
    }


def graduation_progress(student):
    targets = dict(CurriculumRequirement.objects.values_list("category", "required_akts"))
    if not {"CORE", "ELECTIVE"} <= targets.keys():
        raise AcademicDataError(issue(
            "BR-18", "Curriculum credit targets are incomplete.",
            "Ask the academic office to configure both categories.",
        ))
    attempts = list(TranscriptRecord.objects.filter(student=student).select_related("course"))
    categories = dict(CurriculumCourse.objects.filter(
        course_id__in={attempt.course_id for attempt in attempts},
    ).values_list("course_id", "category_id"))
    return calculate_progress(attempts, targets, categories)
