from django.db import transaction
from django.db.models import Count

from core.models import ApprovalLog, CourseSection, Enrollment, RegistrationRequest, RequestItem, Student
from core.services.academic import enrolled_in_term, issue, validate_conflicts, validate_prerequisites
from core.services.calendar import CalendarConfigurationError, window_error


class WorkflowError(Exception):
    def __init__(self, error, status_code):
        self.error = error
        self.status_code = status_code


def request_scope_error(rule_id="ACCESS_DENIED"):
    return WorkflowError(issue(
        rule_id, "You cannot access this record.",
        "Use a record assigned to your account.",
    ), 403)


def request_not_found():
    return WorkflowError(issue(
        "REQUEST_NOT_FOUND", "Request not found.", "Check the request ID.",
    ), 404)


def availability_errors(sections):
    return [
        issue("BR-11", "The section has no seats available.",
              "Choose another section or try again if a seat opens.", code="SECTION_FULL", section_id=section.pk)
        for section in sections if section.enrolled_count >= section.capacity
    ]


def load_selection(term, section_ids):
    sections = list(CourseSection.objects.filter(pk__in=section_ids, term=term)
                    .select_related("course").prefetch_related("sectionschedule_set")
                    .order_by("pk"))
    sections = [section for section in sections if section.term == term]
    missing = sorted(set(section_ids) - {section.pk for section in sections})
    if missing:
        raise WorkflowError(issue(
            "INVALID_SECTION", "Some sections do not exist in the requested term.",
            "Select sections offered in this term.", section_ids=missing,
        ), 400)
    return sections


def selection_errors(sections, enrolled, request_type):
    enrolled_ids = {row.section_id for row in enrolled}
    if request_type == "DROP":
        return [
            issue("BR-14", "You are not enrolled in this section.",
                  "Select a section from your current enrollments.", code="NOT_ENROLLED", section_id=section.pk)
            for section in sections if section.pk not in enrolled_ids
        ]
    course_ids = {row.section.course_id for row in enrolled}
    errors = []
    for section in sections:
        if section.course_id in course_ids:
            errors.append(issue(
                "BR-06", "A student can take only one section of a course per term.",
                "Keep only one section of this course, including existing enrollments.",
                code="DUPLICATE_COURSE", course_id=section.course_id, section_id=section.pk,
            ))
        course_ids.add(section.course_id)
    return errors


def calendar_and_pending_errors(student, term, request_type):
    try:
        calendar_error = window_error(term, request_type)
    except CalendarConfigurationError as exc:
        raise WorkflowError(issue(
            "CALENDAR_UNAVAILABLE", str(exc), "Contact the academic office.",
        ), 503) from exc
    if calendar_error:
        yield calendar_error
    if RegistrationRequest.objects.filter(student=student, status="PENDING").exists():
        yield issue("BR-13", "You already have a pending request.",
                    "Wait for your advisor to decide the pending request.", code="PENDING_REQUEST")


def academic_errors(student, term, sections, request_type):
    enrolled = enrolled_in_term(student, term)
    yield from selection_errors(sections, enrolled, request_type)
    if request_type == "REGISTER":
        yield from validate_prerequisites(student, sections)
        yield from validate_conflicts(student, sections, term, enrollments=enrolled)
        yield from availability_errors(sections)


def validate_cart(student, term, section_ids, request_type):
    errors = list(calendar_and_pending_errors(student, term, request_type))
    if errors and errors[0]["rule_id"] == "UNKNOWN_TERM":
        refuse(errors[0])
    sections = load_selection(term, section_ids)
    errors.extend(academic_errors(student, term, sections, request_type))
    return errors


def refuse(error):
    if error:
        status_code = 400 if error["rule_id"] == "UNKNOWN_TERM" else 409
        raise WorkflowError(error, status_code)


@transaction.atomic
def submit_request(student, term, section_ids, request_type):
    # Every submit and approval locks the student before reading mutable workflow state.
    student = Student.objects.select_for_update().get(pk=student.pk)
    refuse(next(calendar_and_pending_errors(student, term, request_type), None))
    if not section_ids or len(set(section_ids)) != len(section_ids):
        raise WorkflowError(issue(
            "INVALID_SELECTION", "Select at least one section and use each ID once.",
            "Review the selected sections.",
        ), 400)
    sections = load_selection(term, section_ids)
    refuse(next(academic_errors(student, term, sections, request_type), None))
    request = RegistrationRequest.objects.create(student=student, term=term, request_type=request_type)
    RequestItem.objects.bulk_create([RequestItem(request=request, section=section) for section in sections])
    return request


def request_validation_summary(request):
    sections = [item.section for item in request.requestitem_set.all()]
    if not sections:
        return [issue("EMPTY_REQUEST", "This request has no sections.", "Submit a new request with sections.")]
    if any(section.term != request.term for section in sections):
        return [issue("INVALID_SECTION", "A section is outside the request term.",
                      "Submit a new request with sections in the correct term.")]
    if request.request_type not in {"REGISTER", "DROP"}:
        return [issue("INVALID_REQUEST_TYPE", "This request has an invalid action.", "Submit a new request.")]
    return list(academic_errors(request.student, request.term, sections, request.request_type))


def apply_enrollment_changes(request, sections, locked_sections):
    section_ids = [section.pk for section in sections]
    counts = dict(Enrollment.objects.filter(section_id__in=section_ids)
                  .order_by().values("section_id").annotate(total=Count("student_id"))
                  .values_list("section_id", "total"))
    for section in locked_sections:
        if section.enrolled_count < counts.get(section.pk, 0):
            refuse(issue("SEAT_COUNT_INCONSISTENT", "Seat occupancy is inconsistent.",
                         "Ask the academic office to reconcile this section.", section_id=section.pk))
    if request.request_type == "REGISTER":
        Enrollment.objects.bulk_create([
            Enrollment(student_id=request.student_id, section_id=pk) for pk in section_ids
        ])
        delta = 1
    else:
        Enrollment.objects.filter(student_id=request.student_id, section_id__in=section_ids).delete()
        delta = -1
    for section in locked_sections:
        section.enrolled_count += delta
    CourseSection.objects.bulk_update(locked_sections, ["enrolled_count"])


@transaction.atomic
def decide_request(advisor, request_id, decision, note=""):
    if decision not in {"APPROVED", "REJECTED"}:
        raise ValueError("Invalid terminal decision")
    owner_id = RegistrationRequest.objects.filter(pk=request_id).values_list("student_id", flat=True).first()
    if owner_id is None:
        raise request_not_found()
    student = Student.objects.select_for_update().get(pk=owner_id)
    if student.advisor_id != advisor.pk:
        raise request_scope_error("BR-15")
    request = RegistrationRequest.objects.select_for_update().get(pk=request_id, student=student)
    if request.status != "PENDING" or ApprovalLog.objects.filter(request=request).exists():
        refuse(issue("BR-13", "Only pending requests can be decided.", "Refresh the request status."))
    note = note.strip()
    if decision == "REJECTED" and not note:
        raise WorkflowError(issue("BR-16", "Rejection requires a feedback note.",
                                  "Explain why the request was rejected."), 400)
    if decision == "APPROVED":
        ids = list(RequestItem.objects.filter(request=request).values_list("section_id", flat=True))
        # Lock only section rows, in primary-key order, before loading current validation data.
        locked_sections = list(CourseSection.objects.select_for_update().filter(pk__in=ids).order_by("pk"))
        sections = load_selection(request.term, ids)
        if not sections:
            refuse(issue("EMPTY_REQUEST", "This request has no sections.", "Reject the invalid request."))
        if request.request_type not in {"REGISTER", "DROP"}:
            refuse(issue("INVALID_REQUEST_TYPE", "This request has an invalid action.", "Reject the invalid request."))
        refuse(next(academic_errors(student, request.term, sections, request.request_type), None))
        apply_enrollment_changes(request, sections, locked_sections)
    request.status = decision
    request.save(update_fields=["status"])
    ApprovalLog.objects.create(request=request, advisor=advisor, decision=decision, note=note or None)
    return request
