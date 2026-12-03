# WBS 4.2 registration and advising backend

The Django project root is `SWE307_Backend/SWE307_Backend`. DRF views and serializers handle the HTTP contract, role checks and input validation. The services under `core/services/` enforce the academic rules and use Django ORM models. The existing database schema, initial migration, account registration, session login and course catalog are used directly.

## Module behavior

- **Registration** accepts a frontend cart as a list of section IDs. The server validates the academic window and absence of a pending request, validates the selection including one section per course per term, then checks prerequisites, timetable conflicts, and seats in that order. Submission stops at the first business-rule failure. A DROP request uses the add/drop window and requires current enrollment in every section. It does not run add-only checks. A submitted request and its items are written together.
- **Prerequisites (BR-07/08)** evaluate every direct prerequisite against the highest transcript attempt number for that course. The numeric scale is AA 4.00, BA 3.50, BB 3.00, CB 2.50, CC 2.00, DC 1.50, DD 1.00, FF/DZ 0.00. An unset minimum defaults to DD. Unknown grades or thresholds block validation with an explicit error.
- **Timetable (BR-09/10)** compares all weekly meetings across selected sections and against enrollments in the same term. Meetings clash if both inequalities hold on the same weekday. Touching intervals are valid. The API retains the catalog's weekday integers (1–7) and local wall-clock meeting times.
- **Graduation progress (BR-18/19/20)** uses the highest attempt number per course for both earned credits and CGPA. Passed credits are capped by category. The overall target is 240 AKTS, remaining AKTS is floored at zero, and percentage is capped at 100. The transcript schema stores a two-character grade with no status or grade choices. The supported coefficients are the nine values in BR-19. A stored empty grade has no defined coefficient. This prototype omits that course from both CGPA sums and earns zero completed credits for it, without substituting an earlier attempt. An invalid nonempty grade returns a BR-19 data error. The BA requirements leave ungraded-attempt treatment and alternate missing-grade codes unspecified. CGPA is null when there are no weighted grades; display a dash for null and numeric CGPA to two decimals.
- **Advisor workflow (BR-11/13–17)** uses the student's current advisor assignment. The queue contains pending requests oldest first. A decision can change PENDING to APPROVED or REJECTED. The frontend cart is the DRAFT state. The decision service locks the student, request, and affected sections in that order, with sections sorted by primary key. It rechecks current academic eligibility, enrollment and capacity before an approval. The submission windows govern submission, so advisors can review properly submitted requests after the window closes. A stale or full request remains PENDING. Rejection requires trimmed feedback and does not alter enrollments. A rejected request can be resubmitted as a new record. Decision logs are written in the same transaction and are read-only through the API.

## Occupancy and concurrency

The seed command sets newly created sections' `enrolled_count` to zero and creates no enrollment rows. It provides no evidence of a preloaded simulated occupancy for newly seeded sections. It also does not reset counters on existing sections. The service treats the stored count as occupied seats, allowing it to include capacity already occupied outside this workflow. Approving a REGISTER adds one enrollment and one seat per section. Approving a DROP removes the student's enrollment and subtracts one seat. Under the section lock, writes refuse a counter smaller than the number of actual enrollment rows. This preserves any existing nonnegative occupancy difference. The meaning of a nonzero difference in an existing database remains unverified. All future enrollment writers must use the same locking and counting convention, and any historical reconciliation needs a separate data decision.

The one-pending-request invariant is enforced under the student row lock. Every submission must go through the service. Direct database writes can bypass this application-level invariant. Use InnoDB with the Django MySQL backend's default READ COMMITTED isolation. The validation summary is advisory since the actual decision rechecks state within a transaction.

## API

Use the existing session cookie and send the CSRF token as `X-CSRFToken` on POSTs. Fetch it from `GET /api/auth/csrf/` and use the token returned by login after session establishment. Use `Content-Type: application/json`. All paths below are under `/api/`. A student or advisor identity comes from the session. Advisor transcript path IDs refer to the student's profile primary key (`student_id` in request responses).

| Method and path | Access | Payload and result |
| --- | --- | --- |
| POST `registrations/` | Student | `term`, `request_type` (REGISTER or DROP), `section_ids`. Returns the pending request with section details and feedback on 201. |
| GET `registrations/` | Student | Own request history newest first. |
| POST `validation/prerequisites/` | Student | `term`, `section_ids`. Returns `valid` and unmet prerequisite errors. |
| POST `validation/conflicts/` | Student | `term`, `section_ids`. Returns `valid` and every conflicting meeting pair. |
| GET `graduation/progress/` | Student | CORE/ELECTIVE and overall AKTS totals, percentage, and CGPA. |
| GET `advisor/requests/` | Advisor | `pending_count` and `requests`; each includes a validation summary. |
| POST `advisor/requests/{id}/approve/` | Assigned advisor | Optional `note`; returns the approved request with its feedback log. |
| POST `advisor/requests/{id}/reject/` | Assigned advisor | Required nonblank `note`; returns the rejected request with its feedback log. |
| GET `advisor/students/{id}/transcript/` | Assigned advisor | All transcript attempts with course IDs/codes, AKTS, grades, and terms. |
| POST `validation/cart/` | Student | **Supporting endpoint.** Same fields as submission, accepts empty selections while clearing a draft. Returns calendar, pending, and applicable selection, eligibility, and seat issues. |
| GET `registrations/{id}/` | Student owner | **Supporting endpoint.** One request with feedback when decided. |
| GET `advisor/requests/{id}/` | Assigned advisor | **Supporting endpoint.** One request with a validation summary while pending and feedback after the decision. |
| GET `enrollments/?term=2026-FALL` | Student | **Supporting endpoint.** Own enrolled sections and weekly schedules. Omit the term for all enrollments, including historical ones. |

Send section IDs as JSON integers, term labels as exact strings, and notes as strings. Extra fields conveying identity or status have no effect. Malformed input or invalid section/term returns 400. Submission and decision failures caused by current workflow state return 409. Live business-rule results return 200 with `valid: false`; malformed selections and infrastructure/configuration failures retain their HTTP error statuses. Authenticated users outside the allowed role or ownership scope receive 403. Missing requests return 404. Missing calendar configuration and unusable degree-audit data return 503.

### Example payloads

```json
{"term":"2026-FALL","request_type":"REGISTER","section_ids":[12,18]}
```

The request response includes `request_id`, `student_id`, `term`, `request_type`, `status`, `submitted_at`, `items` and `feedback`. Each item has a nested `section` with the existing section fields, course identification, and `schedules`. Pending feedback is null. After a decision the feedback object contains `advisor_id`, `decision`, `note`, and `decided_at`.

```json
{
  "valid": false,
  "errors": [{
    "rule_id": "BR-07",
    "message": "The latest prerequisite grade does not meet the minimum.",
    "corrective_action": "Meet the prerequisite grade requirement before registering.",
    "course_id": 12,
    "course_code": "SYN305",
    "prerequisite_id": 7,
    "prerequisite_code": "SYN201",
    "actual_grade": "FF",
    "minimum_grade": "DD"
  }]
}
```

Submission returns the first error at the top level. The `rule_id` uses Zeynep’s authoritative BR IDs for academic violations, including BR-07 for prerequisite failures and BR-16 for a missing rejection note. Where present, `code` further specifies the cause, such as `SECTION_FULL`, `PENDING_REQUEST`, or `WINDOW_CLOSED`. Conflict errors provide `first` and `second` meeting objects, each with `section_id`, `course_code`, `weekday`, `start_time`, and `end_time`. A rejection payload can be `{"note":"Choose a section that does not overlap your existing timetable."}`.

```json
{
  "categories": {
    "CORE": {"required_akts": 180, "completed_akts": 6, "remaining_akts": 174},
    "ELECTIVE": {"required_akts": 60, "completed_akts": 6, "remaining_akts": 54}
  },
  "total_required_akts": 240,
  "total_completed_akts": 12,
  "total_remaining_akts": 228,
  "completion_percentage": 5.0,
  "cgpa": 1.8
}
```

## Setup and verification

From the repository root, use `cd SWE307_Backend/SWE307_Backend`. Create and activate a virtual environment, then run `python -m pip install -r requirements.txt pytest`. The pinned `mysqlclient` requires a compiler, `pkg-config`, and MySQL or MariaDB client headers and libraries. For macOS with Homebrew, the optional host setup is:

```sh
brew install pkg-config mysql-client
export PKG_CONFIG_PATH="$(brew --prefix mysql-client)/lib/pkgconfig:${PKG_CONFIG_PATH:-}"
python -m pip install -r requirements.txt pytest
```

A disposable full Python container can provide the compiler and headers without installing host packages.

Set environment variables through the shell or an ignored local `.env`.

| Variable | Purpose |
| --- | --- |
| `SECRET_KEY` | Required local Django signing key. Generate a unique value. |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Required isolated MySQL schema and account settings. Provide values locally. |
| `DB_HOST`, `DB_PORT` | Isolated MySQL host and port. |
| `ACADEMIC_CALENDAR_FILE` | Path to the read-only JSON calendar. Use an absolute path for predictable startup. |
| `DEBUG` | Existing optional local debug setting. |

Duplicate calendar keys fail validation. The JSON calendar maps exact, case-sensitive term labels to `registration` and `add_drop` objects, each with timezone-aware ISO timestamps named `opens_at` and `closes_at`. Closing timestamps are exclusive. Set `ACADEMIC_CALENDAR_FILE` explicitly to `core/academic_calendar.demo.json` (resolved from the project root) to opt in to fixed, synthetic demo dates. Neither a missing file nor an invalid configuration enables registration. Use the demo seed command and account data only with a disposable local database.

For a brand-new disposable development database, use `python manage.py migrate`, optionally `python manage.py seed_data`, then `DEBUG=true python manage.py runserver`. For verification, use a separate isolated MySQL instance and an account allowed to create and drop Django's test schema. The Django runner creates and removes that schema. Point the environment to that instance before running these commands.

```sh
python -m pytest -p no:cacheprovider tests
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test core --noinput
```

### Clean-checkout Docker runbook

Run from the repository root with Docker Desktop running and port 8000 available. The MySQL container publishes the app port on loopback and keeps the database port internal. Its isolated synthetic database uses an empty root password inside the container network namespace. The read-only source mount keeps caches, secrets, and generated calendars out of the checkout. Use a different container name or local app port if either is occupied.

```sh
docker run -d --rm --name swe307-demo-mysql -p 127.0.0.1:8000:8000 \
  -e MYSQL_ALLOW_EMPTY_PASSWORD=yes -e MYSQL_DATABASE=swe307_demo mysql:8.4
for attempt in $(seq 1 60); do
  docker exec swe307-demo-mysql mysqladmin ping -h 127.0.0.1 --silent && break
  sleep 1
done
docker exec swe307-demo-mysql mysqladmin ping -h 127.0.0.1 --silent

docker run --rm -it --network container:swe307-demo-mysql \
  --mount "type=bind,source=$PWD,target=/repo,readonly" \
  -w /repo/SWE307_Backend/SWE307_Backend \
  -e PYTHONDONTWRITEBYTECODE=1 -e DB_HOST=127.0.0.1 -e DB_PORT=3306 \
  -e DB_NAME=swe307_demo -e DB_USER=root -e DB_PASSWORD= python:3.13 bash
```

Run these commands inside the Python container. The generated local demo calendar gives the synthetic seeded term a current demonstration window. The checked-in demo calendar remains available for demonstrations during its fixed dates.

```sh
set -e
python -m venv /tmp/swe307-venv
. /tmp/swe307-venv/bin/activate
python -m pip install -r requirements.txt pytest
export SECRET_KEY="$(python -c 'from secrets import token_urlsafe; print(token_urlsafe(48))')"
export ACADEMIC_CALENDAR_FILE=/tmp/swe307-calendar.json
python - <<'PYCODE'
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

now = datetime.now(timezone.utc)
window = {
    "opens_at": (now - timedelta(days=1)).isoformat(),
    "closes_at": (now + timedelta(days=1)).isoformat(),
}
Path(os.environ["ACADEMIC_CALENDAR_FILE"]).write_text(
    json.dumps({"2026-FALL": {"registration": window, "add_drop": window}}),
    encoding="utf-8",
)
PYCODE
python -m pytest -p no:cacheprovider tests
python manage.py check
python manage.py makemigrations --check --dry-run
SWE307_REPORT_TIMINGS=1 python manage.py test core --noinput
python manage.py migrate --noinput
python manage.py seed_data
python manage.py changepassword selim.arslan@istinye.edu.tr
python manage.py changepassword student1@istinye.edu.tr
DEBUG=true python manage.py runserver 0.0.0.0:8000
```

Enter fresh synthetic passwords at the prompts. Open `http://localhost:8000` from the host or target the auth and catalog paths directly. For a quick approval demo choose a section without a prerequisite and log in as the assigned demo advisor in a separate session. Stop the server and exit the Python shell, then run `docker stop swe307-demo-mysql` on the host.

### Verified results

The final compliance run in disposable containers passed 25 focused pytest cases and 49 Django/DRF cases against MySQL 8.4, including 20 baseline regressions and three races with verified separate MySQL connections. Django reported zero system-check issues and no migration changes. With five in-process calls per endpoint on a ten-section cart, prerequisites took 4–5 ms, conflicts 5–6 ms, and combined cart validation about 7 ms. The earlier audit also verified two seed runs and a real HTTP smoke test using session cookies and CSRF. The final compliance rerun used automated API tests. Frontend application integration remains untested.

## Requirement traceability

Source: Zeynep’s Business Analyst Deliverables, sections 5.4.3–5.4.5, pages 10–13, as supplied for this review. **Verified** refers to backend tests and inspection. **Backend verified** indicates a tested API with frontend behavior pending. **Partial** identifies a remaining limitation or owner action.

Implementation path shorthand is relative to the Django project root. `academic`, `calendar`, and `registration` are the corresponding modules under `core/services/`. `views` and `serializers` are `core/workflow_views.py` and `core/workflow_serializers.py`. Test names resolve to `core/test_workflow.py`, `tests/test_academic.py`, `tests/test_calendar.py`, or the original `core/tests.py`.

| ID | Requirement | Implementation file and function | Relevant tests | Verification status | Remaining limitations |
| --- | --- | --- | --- | --- | --- |
| BR-05 | Calendar windows govern adds and drops | `calendar.load_calendar`, `calendar.window_error`, `registration.submit_request` | `test_closed_windows_and_valid_drop`, `test_term_and_half_open_timezone_windows` | Verified | Operator provides the calendar and timestamp offsets. |
| BR-06 | One section per course per term across cart and enrollments | `registration.selection_errors`, `serializers.validate_section_ids` | `test_duplicate_ids_courses_and_enrolled_course`, `test_other_terms_including_case_variants_do_not_conflict` | Verified | Term labels are exact strings. |
| BR-07 | Latest passing attempt must meet threshold; DD default | `academic.latest_by_course`, `academic.prerequisite_failure` | `test_prerequisite_order_and_grade_codes`, `test_latest_attempt_fails_then_dd_passes` | Verified | Unrecognized grades and thresholds produce explicit failures. |
| BR-08 | Evaluate direct prerequisites only | `academic.validate_prerequisites` | `test_multiple_direct_prerequisites_and_no_transitive_check` | Verified | Direct edges come from the catalog data. |
| BR-09 | Strict same-weekday interval overlap; touching allowed | `academic.meeting_conflicts`, `registration.academic_errors` | `test_weekly_meeting_boundaries`, `test_registration_returns_first_failing_stage` | Verified | Weekly meetings only. |
| BR-10 | Compare cart pairs and cart against enrollments | `academic.validate_conflicts`, `academic.enrolled_in_term` | `test_conflict_against_enrollment_includes_every_meeting`, `test_missing_prerequisite_precedes_conflict_and_full_section` | Verified | Other terms are excluded. |
| BR-11 | Seat check on add and approval; pending requests reserve nothing | `registration.availability_errors`, `registration.decide_request` | `test_full_section`, `test_submit_history_detail_and_pending_does_not_reserve`, `test_two_students_compete_for_last_seat` | Verified | Existing occupancy invariant applies. |
| BR-12 | Ordered submission validation and first business error | `registration.submit_request`, `registration.calendar_and_pending_errors`, `registration.academic_errors` | `test_registration_returns_first_failing_stage`, `test_missing_prerequisite_precedes_conflict_and_full_section` | Verified | Payload shape is validated at the API boundary; section and course selection integrity precedes academic checks. |
| BR-13 | Draft, pending, terminal states and one pending across actions | `registration.submit_request`, `registration.decide_request`, `views.CartValidationView.post` | `test_concurrent_requests_from_same_student`, `test_registration_returns_first_failing_stage`, `test_rejection_feedback_immutable_and_resubmit` | Backend verified | DRAFT is frontend state. The service enforces the pending invariant. |
| BR-14 | Enrolled-only drop in window; release seat after decision | `calendar.window_error`, `registration.selection_errors`, `registration.apply_enrollment_changes` | `test_closed_windows_and_valid_drop`, `test_drop_approval_preserves_occupancy_from_outside_workflow` | Verified | Approval can follow the submission window. |
| BR-15 | Advisor can decide only for assigned advisee | `views.AdvisorDecisionView.post`, `registration.decide_request` | `test_role_and_object_scope`, `test_malformed_payloads_and_client_supplied_identity` | Verified | Current assignment governs access. |
| BR-16 | Rejection note required, approval note optional | `serializers.DecisionSerializer`, `registration.decide_request` | `test_rejection_feedback_immutable_and_resubmit`, `test_approval_queue_transcript_history_and_repeated_decision`, `test_concurrent_decisions_on_same_request` | Verified | Notes are trimmed and limited to 4,000 characters. |
| BR-17 | Decision actor, timestamp and note saved atomically | `registration.decide_request`, `core/models.py ApprovalLog` | `test_approval_rolls_back_after_mutations_if_log_fails`, `test_approval_queue_transcript_history_and_repeated_decision` | Verified | One log per terminal decision. |
| BR-18 | Cap earned AKTS by category; calculate percent against 240 | `academic.graduation_progress`, `academic.calculate_progress` | `test_progress_caps_and_weighted_latest_attempt`, `test_progress_categories_weighting_latest_and_empty` | Verified | Curriculum is global; targets come from the database. |
| BR-19 | Weighted CGPA from latest attempts; dash for empty transcript | `academic.latest_by_course`, `academic.calculate_progress` | `test_progress_caps_and_weighted_latest_attempt`, `test_newer_blank_attempt_excludes_course_from_credits_and_cgpa`, `test_invalid_newer_attempt_does_not_fall_back_to_old_pass` | Backend verified; blank policy documented | UI displays null as a dash. BA source leaves blank-grade handling undefined. |
| BR-20 | Remaining AKTS floored at zero | `academic.calculate_progress` | `test_progress_caps_and_weighted_latest_attempt`, `test_empty_transcript_and_unknown_grade` | Verified | Overall requirement is 240 AKTS. |
| FR-10 | Add and remove cart sections, one per course | `views.CartValidationView.post`, `registration.selection_errors`, `serializers.CartValidationSerializer` | `test_duplicate_ids_courses_and_enrolled_course`, `test_registration_returns_first_failing_stage` | Backend verified | Cart storage and add/remove interaction are frontend work. |
| FR-11 | Submit only in registration window and without pending request | `views.RegistrationListView.post`, `registration.submit_request` | `test_registration_returns_first_failing_stage`, `test_concurrent_requests_from_same_student` | Verified | Calendar configuration required. |
| FR-12 | Request an enrolled drop in the drop window; approve to apply | `registration.submit_request`, `registration.decide_request` | `test_closed_windows_and_valid_drop`, `test_drop_approval_preserves_occupancy_from_outside_workflow` | Verified | Student UI remains untested. |
| FR-13 | Show status, advisor note, weekly timetable | `views.RegistrationDetailView.get`, `views.EnrollmentListView.get`, `serializers.RegistrationSerializer` | `test_submit_history_detail_and_pending_does_not_reserve`, `test_rejection_feedback_immutable_and_resubmit`, `test_approval_queue_transcript_history_and_repeated_decision` | Backend verified | UI display pending. |
| FR-14 | Block full sections and update seats on approval | `registration.availability_errors`, `registration.apply_enrollment_changes` | `test_full_section`, `test_approval_refuses_full_section_without_partial_updates`, `test_two_students_compete_for_last_seat` | Verified | Live counts are advisory until approval. |
| FR-16 | Verify all direct prerequisites on add-to-cart and submit | `views.PrerequisiteValidationView`, `views.CartValidationView.post`, `registration.submit_request`, `academic.validate_prerequisites` | `test_multiple_direct_prerequisites_and_no_transitive_check`, `test_latest_attempt_fails_then_dd_passes` | Backend verified | UI must call validation on cart changes. |
| FR-17 | List each missing prerequisite with rule ID | `academic.prerequisite_failure`, `academic.validate_prerequisites` | `test_multiple_direct_prerequisites_and_no_transitive_check`, `test_prerequisite_order_and_grade_codes` | Verified | Live responses list all; submission returns the first failure. |
| FR-19 | Detect cart/cart and cart/enrolled overlaps | `academic.validate_conflicts` | `test_conflict_against_enrollment_includes_every_meeting`, `test_missing_prerequisite_precedes_conflict_and_full_section` | Verified | Uses weekly schedules. |
| FR-20 | Describe each conflict pair, weekday and times | `academic.meeting_details`, `academic.meeting_conflicts` | `test_considers_each_meeting_and_ignores_self`, `test_weekly_meeting_boundaries`, `test_conflict_against_enrollment_includes_every_meeting` | Backend verified | Grid highlighting is frontend work. |
| FR-21 | CORE and ELECTIVE completed and required AKTS | `academic.graduation_progress`, `academic.calculate_progress` | `test_progress_categories_weighting_latest_and_empty`, `test_progress_caps_and_weighted_latest_attempt` | Verified | Both category targets must exist. |
| FR-22 | AKTS-weighted CGPA from latest course attempts | `academic.calculate_progress` | `test_progress_caps_and_weighted_latest_attempt`, `test_newer_blank_attempt_excludes_course_from_credits_and_cgpa` | Verified for defined grades | Prototype omission of blanks documented under BR-19. |
| FR-23 | Student-only capped percent and nonnegative remainder | `views.GraduationProgressView.get`, `academic.calculate_progress` | `test_role_and_object_scope`, `test_progress_caps_and_weighted_latest_attempt` | Backend verified | UI display pending. |
| FR-25 | Scoped pending queue, oldest first, count and validation | `views.AdvisorRequestListView.get`, `views.request_summary`, `registration.request_validation_summary` | `test_approval_queue_transcript_history_and_repeated_decision`, `test_role_and_object_scope` | Backend verified | Queue contains both action types; validation is a snapshot. |
| FR-26 | Advisor request detail and transcript | `views.AdvisorRequestDetailView.get`, `views.AdvisorTranscriptView.get` | `test_approval_queue_transcript_history_and_repeated_decision`, `test_role_and_object_scope` | Backend verified | UI display pending. |
| FR-27 | Advisor approves or rejects with required rejection note | `views.AdvisorDecisionView.post`, `registration.decide_request` | `test_rejection_feedback_immutable_and_resubmit`, `test_approval_queue_transcript_history_and_repeated_decision` | Backend verified | Decision buttons and feedback form are frontend work. |
| FR-28 | Atomic updates, leave full requests pending and rejection unchanged | `registration.decide_request`, `registration.apply_enrollment_changes` | `test_approval_refuses_full_section_without_partial_updates`, `test_approval_rolls_back_after_mutations_if_log_fails`, `test_drop_approval_preserves_occupancy_from_outside_workflow`, `test_rejection_feedback_immutable_and_resubmit` | Verified | MySQL locking and occupancy conventions apply to all writers. |
| FR-29 | Persist actor, timestamp, decision and note | `registration.decide_request`, `serializers.ApprovalLogSerializer`, `core/models.py ApprovalLog` | `test_approval_queue_transcript_history_and_repeated_decision`, `test_rejection_feedback_immutable_and_resubmit` | Verified | Retention beyond the application is an operational policy. |
| NFR-01 | Prerequisite and conflict response within two seconds for ten sections | `academic.validate_prerequisites`, `academic.validate_conflicts`, `views.SelectionValidationView.post` | `test_ten_section_performance_sample` | Verified in isolated MySQL demo measurement | Browser and deployed network timing pending. |
| NFR-02 | Salted password hashes and no repository secrets | `core/models.py UserManager.create_user`, `config/settings.py` environment settings | Original `test_register_success` and `test_login_success`; changed-file inspection | Partial at repo level | Backend 1’s seed contains fixed synthetic login credentials and original tests use fixture passwords. No deployment secrets introduced or found in the WBS changes. Keep seed credentials confined to disposable demo data. |
| NFR-03 | Own data only; authenticated unauthorized requests return 403 | `views.WorkflowView.profile`, `views.RegistrationDetailView.get`, `views.AdvisorTranscriptView.get`, `registration.decide_request` | `test_role_and_object_scope`, `test_malformed_payloads_and_client_supplied_identity`, `test_all_workflow_routes_require_authentication` | Verified | Identity provisioning for real data is outside this work package. |
| NFR-04 | ORM queries, validation, and framework CSRF | `serializers.SelectionSerializer`, `views.WorkflowView.handle_exception`, `config/settings.py REST_FRAMEWORK`, `registration.submit_request` | `test_malformed_payloads_and_client_supplied_identity`, `test_session_write_requires_csrf` | Verified | Frontend must send cookie and current token. |
| NFR-05 | Synthetic data and minimized responses | `serializers.RegistrationSerializer`, `serializers.TranscriptSerializer`, `core/management/commands/seed_data.py Command.handle` | `test_approval_queue_transcript_history_and_repeated_decision`, `test_role_and_object_scope`; fixture and serializer review | Verified for synthetic demo | Request payloads expose scoped IDs, academic details and decision text. Operators must keep real data out of demo environments. |
| NFR-06 | English reason, rule ID and corrective action for validation | `academic.issue`, `views.WorkflowView.handle_exception`, `registration.academic_errors` | `test_registration_returns_first_failing_stage`, `test_malformed_payloads_and_client_supplied_identity`, `test_prerequisite_order_and_grade_codes` | Verified for WBS APIs | Original auth/catalog responses retain Backend 1’s contract. |
| NFR-08 | Atomic submission and approval | `registration.submit_request`, `registration.decide_request` | `test_submission_rolls_back_if_items_cannot_be_saved`, `test_approval_rolls_back_after_mutations_if_log_fails`, `test_two_students_compete_for_last_seat` | Verified | Direct database writes bypass application invariants. |
| NFR-09 | Configurable academic data and pytest academic-rule coverage | `core/models.py CurriculumRequirement, CurriculumCourse, CourseSection, Prerequisite`, `academic.graduation_progress` | `test_prerequisite_order_and_grade_codes`, `test_weekly_meeting_boundaries`, `test_progress_caps_and_weighted_latest_attempt` | Verified | The prototype uses one global curriculum. |
| NFR-10 | Reproducible virtual environment setup | `WBS-4.2.md` setup and Docker runbook, `requirements.txt` | Full pytest and Django suites in a fresh container venv; existing seeded HTTP smoke | Verified for container runbook | Native setup requires MySQL client headers and pkg-config. |
| NFR-11 | Application cannot edit or delete approval logs | `core/workflow_urls.py urlpatterns`, `serializers.ApprovalLogSerializer`, `registration.decide_request` | `test_rejection_feedback_immutable_and_resubmit`, `test_concurrent_decisions_on_same_request` | Verified | Database administrator actions are outside the API. |
| NFR-12 | English messages, 24-hour times, DD.MM.YYYY display and AKTS | `academic.issue`, `academic.meeting_details`, `serializers.RegistrationSerializer`, `academic.calculate_progress` | `test_weekly_meeting_boundaries`, `test_submit_history_detail_and_pending_does_not_reserve`, `test_progress_categories_weighting_latest_and_empty` | Backend verified | UI formats ISO dates to DD.MM.YYYY and displays times and AKTS units. |
| NFR-13 | Read-only calendar with explicit demo opt-in | `calendar.load_calendar`, `core/academic_calendar.demo.json` | `test_requires_explicit_calendar`, `test_calendar_rejects_ambiguous_or_malformed_windows`, `test_unconfigured_calendar_refuses_writes` | Verified | Fixed demo dates expire. The runbook generates a current synthetic example separately. |

## AI usage

OpenAI Codex assisted with repository analysis, WBS 4.2 design and implementation, the API and concurrency test suites, documentation, and the compliance revisions against Zeynep’s definitions. The source requirements were supplied by the user. Automated checks were executed in the environments reported above. Student review, academic-office approval, and frontend acceptance have not been confirmed.

## Frontend integration and limitations

Keep section selection in the UI. Call cart validation after changes and show actionable errors. Disable submit for an empty cart and use a matching academic term from the calendar for preflight. The existing catalog supplies section IDs and weekly meeting times, while the frontend configuration must supply the selectable academic terms. Serve the frontend and API on a shared origin or coordinate session-cookie and CSRF proxy configuration with Backend Developer 1. Submit when ready and display PENDING until the advisor decides. The actual weekly timetable comes from `GET /api/enrollments/`; a draft can be previewed with the catalog's schedules. Refresh request and enrollment data after decisions. Use the returned validation summary to give the advisor context, then handle stale-state errors from the decision endpoint. Render ISO timestamps in the agreed local timezone as DD.MM.YYYY, and weekly wall-clock times as 24-hour HH:mm. Show credits with the AKTS unit and use a dash for null CGPA. Frontend rendering, cart behavior, and real browser session integration remain unverified.

Each request is single-term and single-action. Approvals act on the entire request. Missing meeting rows create no clash, and there is no exam schedule or multi-week recurrence scope. The curriculum model is global, with CORE and ELECTIVE targets, and the result represents progress only. The API stores the submitted and trimmed rejection reason in the decision log and does not provide log edits, cancellation, advisor assignment, or real-student onboarding. Existing public signup and demo provisioning need an institutional identity check before real academic records are introduced.
