import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from time import perf_counter
from unittest import mock, skipUnless

from django.db import close_old_connections, connection, connections
from django.test import TransactionTestCase
from rest_framework.test import APIClient, APITestCase

from core.models import (
    Advisor, ApprovalLog, Course, CourseSection, CurriculumCourse, CurriculumRequirement,
    Enrollment, Prerequisite, RegistrationRequest, RequestItem, SectionSchedule, Student,
    TranscriptRecord, User,
)
from core.services.registration import WorkflowError, decide_request, submit_request


TERM = "2026-FALL"
NOW = datetime(2026, 10, 1, tzinfo=timezone.utc)


class WorkflowFixtures:
    def setUp(self):
        super().setUp()
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.calendar = Path(self.directory.name) / "calendar.json"
        self.write_calendar()
        for patcher in (
            mock.patch.dict(os.environ, {"ACADEMIC_CALENDAR_FILE": str(self.calendar)}),
            mock.patch("core.services.calendar.timezone.now", return_value=NOW),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.advisor = self.make_advisor("advisor")
        self.student = self.make_student("101", self.advisor)
        self.first = self.make_section("SYN101")
        self.second = self.make_section("SYN102")

    def write_calendar(self, closed=None):
        windows = {}
        for window in ("registration", "add_drop"):
            windows[window] = {
                "opens_at": "2026-09-01T00:00:00+00:00",
                "closes_at": "2026-10-01T00:00:00+00:00" if closed == window else "2026-11-01T00:00:00+00:00",
            }
        self.calendar.write_text(json.dumps({TERM: windows}))

    @staticmethod
    def make_advisor(name):
        user = User.objects.create_user(email=f"{name}@example.test", full_name=name, role="ADVISOR")
        return Advisor.objects.create(user=user)

    @staticmethod
    def make_student(number, advisor):
        user = User.objects.create_user(email=f"student{number}@example.test", full_name="Synthetic Student",
                                        role="STUDENT")
        return Student.objects.create(user=user, student_number=number, advisor=advisor)

    @staticmethod
    def make_section(code, capacity=10, akts=6, term=TERM):
        course = Course.objects.create(code=code, title=code, akts=akts)
        return CourseSection.objects.create(course=course, term=term, section_no="01", capacity=capacity)

    @staticmethod
    def meeting(section, start=(10, 0), end=(11, 0), day=1):
        return SectionSchedule.objects.create(section=section, weekday=day,
                                              start_time=time(*start), end_time=time(*end))

    @staticmethod
    def payload(*sections, request_type="REGISTER"):
        return {"term": TERM, "request_type": request_type, "section_ids": [row.pk for row in sections]}

    def enroll(self, section, external_seats=0):
        Enrollment.objects.create(student=self.student, section=section)
        section.enrolled_count = 1 + external_seats
        section.save(update_fields=["enrolled_count"])


class RegistrationWorkflowTests(WorkflowFixtures, APITestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.student.user)

    def submit(self, *sections, request_type="REGISTER"):
        return self.client.post("/api/registrations/", self.payload(*sections, request_type=request_type), format="json")

    def decide(self, pk, action="approve", **body):
        self.client.force_login(self.advisor.user)
        return self.client.post(f"/api/advisor/requests/{pk}/{action}/", body, format="json")

    def assert_rule(self, response, rule, status=409):
        self.assertEqual(response.status_code, status, response.data)
        self.assertEqual(response.data["rule_id"], rule)
        self.assertTrue(response.data["message"])
        self.assertTrue(response.data["corrective_action"])

    def test_submit_history_detail_and_pending_does_not_reserve(self):
        self.meeting(self.first)
        result = self.submit(self.first, self.second)
        self.assertEqual(result.status_code, 201, result.data)
        record_id = result.data["request_id"]
        self.assertEqual(result.data["status"], "PENDING")
        self.assertIsNone(result.data["feedback"])
        self.assertEqual(RequestItem.objects.filter(request_id=record_id).count(), 2)
        self.assertEqual(Enrollment.objects.count(), 0)
        self.first.refresh_from_db()
        self.assertEqual(self.first.enrolled_count, 0)
        self.assertEqual(self.client.get("/api/registrations/").data[0]["request_id"], record_id)
        detail = self.client.get(f"/api/registrations/{record_id}/")
        self.assertEqual(detail.data["items"][0]["section"]["schedules"][0]["weekday"], 1)
        self.assert_rule(self.submit(self.second), "BR-13")

    def test_missing_prerequisite_precedes_conflict_and_full_section(self):
        Prerequisite.objects.create(course=self.first.course, prerequisite=self.second.course)
        third = self.make_section("SYN103", capacity=0)
        self.meeting(self.first)
        self.meeting(third)
        self.assert_rule(self.submit(self.first, third), "BR-07")
        response = self.client.post("/api/validation/cart/", self.payload(self.first, third), format="json")
        self.assertEqual([row["rule_id"] for row in response.data["errors"]],
                         ["BR-07", "BR-09", "BR-11"])

    def test_registration_returns_first_failing_stage(self):
        third = self.make_section("SYN103", capacity=0)
        Prerequisite.objects.create(course=self.first.course, prerequisite=self.second.course)
        self.meeting(self.first)
        self.meeting(third)
        self.enroll(self.second)
        pending = self.submit(self.second, request_type="DROP")
        self.assertEqual(pending.status_code, 201)
        self.write_calendar(closed="registration")
        self.assert_rule(self.submit(self.first, third), "BR-05")
        self.write_calendar()
        response = self.submit(self.first, third)
        self.assert_rule(response, "BR-13")
        self.assertEqual(response.data["code"], "PENDING_REQUEST")

        self.decide(pending.data["request_id"], "reject", note="Keep enrolled.")
        self.client.force_login(self.student.user)
        self.assert_rule(self.submit(self.first, third), "BR-07")
        TranscriptRecord.objects.create(student=self.student, course=self.second.course,
                                        term=TERM, attempt_no=1, grade="DD")
        self.assert_rule(self.submit(self.first, third), "BR-09")
        SectionSchedule.objects.filter(section=third).update(weekday=2)
        self.assert_rule(self.submit(self.first, third), "BR-11")

    def test_latest_attempt_fails_then_dd_passes(self):
        Prerequisite.objects.create(course=self.first.course, prerequisite=self.second.course, minimum_grade="DD")
        for index, grade in enumerate(("AA", "FF", "DD"), start=1):
            TranscriptRecord.objects.create(student=self.student, course=self.second.course,
                                            term=TERM, attempt_no=index, grade=grade)
            response = self.client.post("/api/validation/prerequisites/",
                                        {"term": TERM, "section_ids": [self.first.pk]}, format="json")
            self.assertEqual(response.data["valid"], grade != "FF")
            if grade == "FF":
                self.assert_rule(self.submit(self.first), "BR-07")
        self.assertEqual(self.submit(self.first).status_code, 201)

    def test_duplicate_ids_courses_and_enrolled_course(self):
        self.assert_rule(self.submit(self.first, self.first), "BR-06", 400)
        alternate = CourseSection.objects.create(course=self.first.course, term=TERM,
                                                 section_no="02", capacity=10)
        self.assert_rule(self.submit(self.first, alternate), "BR-06")
        self.enroll(self.first)
        self.assert_rule(self.submit(alternate), "BR-06")

    def test_empty_invalid_ids_and_unknown_term(self):
        empty_cart = self.client.post("/api/validation/cart/", self.payload(), format="json")
        self.assertEqual(empty_cart.status_code, 200)
        self.assertEqual(empty_cart.data, {"valid": True, "errors": []})
        self.assert_rule(self.submit(), "INVALID_INPUT", 400)
        invalid = self.client.post("/api/registrations/", dict(self.payload(), section_ids=[99999]), format="json")
        self.assert_rule(invalid, "INVALID_SECTION", 400)
        other_term = self.make_section("SYN103", term="2027-FALL")
        self.assert_rule(self.submit(other_term), "INVALID_SECTION", 400)
        invalid = self.client.post("/api/registrations/", dict(self.payload(self.first), term="unknown"), format="json")
        self.assert_rule(invalid, "UNKNOWN_TERM", 400)

    def test_conflict_against_enrollment_includes_every_meeting(self):
        self.enroll(self.first)
        self.meeting(self.first, day=1)
        self.meeting(self.first, day=3)
        self.meeting(self.second, start=(11, 0), end=(12, 0), day=1)
        self.meeting(self.second, start=(10, 30), end=(11, 30), day=3)
        response = self.client.post("/api/validation/conflicts/",
                                    {"term": TERM, "section_ids": [self.second.pk]}, format="json")
        self.assertEqual(len(response.data["errors"]), 1)
        self.assertEqual(response.data["errors"][0]["rule_id"], "BR-10")
        self.assertEqual(response.data["errors"][0]["first"]["weekday"], 3)
        self.assert_rule(self.submit(self.second), "BR-10")

    def test_unconfigured_calendar_refuses_writes(self):
        with mock.patch.dict(os.environ, {"ACADEMIC_CALENDAR_FILE": ""}):
            self.assert_rule(self.submit(self.first), "CALENDAR_UNAVAILABLE", 503)
        self.assertFalse(RegistrationRequest.objects.exists())

    def test_approval_rechecks_prerequisites(self):
        Prerequisite.objects.create(course=self.first.course, prerequisite=self.second.course)
        TranscriptRecord.objects.create(student=self.student, course=self.second.course,
                                        term=TERM, attempt_no=1, grade="DD")
        pk = self.submit(self.first).data["request_id"]
        TranscriptRecord.objects.create(student=self.student, course=self.second.course,
                                        term=TERM, attempt_no=2, grade="DZ")
        self.assert_rule(self.decide(pk), "BR-07")
        self.assertEqual(RegistrationRequest.objects.get(pk=pk).status, "PENDING")
        self.assertFalse(Enrollment.objects.exists())
        self.assertFalse(ApprovalLog.objects.exists())

    def test_submission_rolls_back_if_items_cannot_be_saved(self):
        with mock.patch("core.services.registration.RequestItem.objects.bulk_create",
                        side_effect=RuntimeError("forced item failure")):
            with self.assertRaisesRegex(RuntimeError, "forced item failure"):
                self.submit(self.first)
        self.assertFalse(RegistrationRequest.objects.exists())
        self.assertFalse(RequestItem.objects.exists())
        self.assertEqual(self.submit(self.first).status_code, 201)

    def test_multiple_direct_prerequisites_and_no_transitive_check(self):
        direct = self.make_section("SYN103")
        transitive = self.make_section("SYN104")
        for required, minimum in ((self.second, "DD"), (direct, "BB")):
            Prerequisite.objects.create(course=self.first.course, prerequisite=required.course,
                                        minimum_grade=minimum)
        Prerequisite.objects.create(course=self.second.course, prerequisite=transitive.course)
        payload = {"term": TERM, "section_ids": [self.first.pk]}
        response = self.client.post("/api/validation/prerequisites/", payload, format="json")
        self.assertEqual({row["prerequisite_code"] for row in response.data["errors"]},
                         {self.second.course.code, direct.course.code})
        for required, grade in ((self.second, "DD"), (direct, "BB")):
            TranscriptRecord.objects.create(student=self.student, course=required.course,
                                            term=TERM, attempt_no=1, grade=grade)
        self.assertEqual(self.submit(self.first).status_code, 201)

    def test_other_terms_including_case_variants_do_not_conflict(self):
        other = self.make_section("SYN103", term=TERM.lower())
        self.meeting(other)
        self.meeting(self.first)
        self.enroll(other)
        self.assert_rule(self.submit(other), "INVALID_SECTION", 400)
        self.assertEqual(self.client.get(f"/api/enrollments/?term={TERM}").data, [])
        self.assertEqual(self.submit(self.first).status_code, 201)

    def test_malformed_payloads_and_client_supplied_identity(self):
        invalid = self.client.post("/api/registrations/", '{"term":', content_type="application/json")
        self.assert_rule(invalid, "INVALID_INPUT", 400)
        for body in ([], None, dict(self.payload(self.first), term=2026),
                     dict(self.payload(self.first), request_type="APPROVED"),
                     dict(self.payload(self.first), section_ids=[str(self.first.pk)]),
                     dict(self.payload(self.first), section_ids=[True]),
                     dict(self.payload(self.first), section_ids=[float(self.first.pk)]),
                     dict(self.payload(self.first), section_ids=[2147483648])):
            with self.subTest(body=body):
                response = self.client.post("/api/registrations/", json.dumps(body),
                                            content_type="application/json")
                self.assert_rule(response, "INVALID_INPUT", 400)
        other = self.make_student("102", self.advisor)
        response = self.client.post("/api/registrations/", {
            **self.payload(self.first), "student_id": other.pk, "status": "APPROVED",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        record = RegistrationRequest.objects.get()
        self.assertEqual(record.student_id, self.student.pk)
        self.assertEqual(record.status, "PENDING")
        outsider = self.make_advisor("outsider")
        self.client.force_login(outsider.user)
        url = f"/api/advisor/requests/{record.pk}/reject/"
        self.assertEqual(self.client.post(url, '{"note":', content_type="application/json").status_code, 403)
        self.client.force_login(self.advisor.user)
        self.assert_rule(self.client.post(url, {"note": 123}, format="json"), "INVALID_INPUT", 400)
        accepted = self.client.post(url, {"note": "Revise", "advisor_id": outsider.pk}, format="json")
        self.assertEqual(accepted.status_code, 200, accepted.data)
        self.assertEqual(ApprovalLog.objects.get().advisor_id, self.advisor.pk)

    def test_all_workflow_routes_require_authentication(self):
        record = self.submit(self.first).data["request_id"]
        client = APIClient()
        for route in ("registrations/", f"registrations/{record}/", "enrollments/",
                      "graduation/progress/", "advisor/requests/", f"advisor/requests/{record}/",
                      f"advisor/students/{self.student.pk}/transcript/"):
            with self.subTest(route=route):
                self.assertEqual(client.get(f"/api/{route}").status_code, 403)
        for route in ("registrations/", "validation/cart/", "validation/prerequisites/",
                      "validation/conflicts/", f"advisor/requests/{record}/approve/",
                      f"advisor/requests/{record}/reject/"):
            with self.subTest(route=route):
                self.assertEqual(client.post(f"/api/{route}", {}, format="json").status_code, 403)
        self.assertEqual(RegistrationRequest.objects.get(pk=record).status, "PENDING")

    def test_inconsistent_existing_count_blocks_drop_approval(self):
        # A legacy enrollment with no recorded seat must be reconciled by its data owner.
        Enrollment.objects.create(student=self.student, section=self.first)
        pk = self.submit(self.first, request_type="DROP").data["request_id"]
        self.assert_rule(self.decide(pk), "SEAT_COUNT_INCONSISTENT")
        self.assertTrue(Enrollment.objects.filter(student=self.student, section=self.first).exists())
        self.assertEqual(RegistrationRequest.objects.get(pk=pk).status, "PENDING")
        self.assertFalse(ApprovalLog.objects.exists())
        self.first.refresh_from_db()
        self.assertEqual(self.first.enrolled_count, 0)

    def test_full_section(self):
        self.first.enrolled_count = self.first.capacity
        self.first.save(update_fields=["enrolled_count"])
        self.assert_rule(self.submit(self.first), "BR-11")

    def test_closed_windows_and_valid_drop(self):
        self.write_calendar(closed="registration")
        self.assert_rule(self.submit(self.first), "BR-05")
        self.write_calendar(closed="add_drop")
        self.enroll(self.first)
        self.assert_rule(self.submit(self.first, request_type="DROP"), "BR-05")
        self.write_calendar()
        self.assert_rule(self.submit(self.second, request_type="DROP"), "BR-14")
        self.assertEqual(self.submit(self.first, request_type="DROP").status_code, 201)
        self.assertTrue(Enrollment.objects.filter(student=self.student, section=self.first).exists())

    def test_approval_queue_transcript_history_and_repeated_decision(self):
        record = self.submit(self.first).data
        pk = record["request_id"]
        other_student = self.make_student("102", self.advisor)
        Enrollment.objects.create(student=other_student, section=self.second)
        self.second.enrolled_count = 1
        self.second.save(update_fields=["enrolled_count"])
        earlier = submit_request(other_student, TERM, [self.second.pk], "DROP")
        RegistrationRequest.objects.filter(pk=earlier.pk).update(
            submitted_at=datetime(2026, 9, 1, tzinfo=timezone.utc),
        )
        TranscriptRecord.objects.create(student=self.student, course=self.second.course,
                                        term=TERM, attempt_no=1, grade="DD")
        self.client.force_login(self.advisor.user)
        queue = self.client.get("/api/advisor/requests/").data
        self.assertEqual(queue["pending_count"], 2)
        self.assertEqual([row["request_id"] for row in queue["requests"]], [earlier.pk, pk])
        self.assertEqual([row["request_type"] for row in queue["requests"]], ["DROP", "REGISTER"])
        self.assertTrue(all(row["validation"]["valid"] for row in queue["requests"]))
        self.assertEqual(self.client.get(f"/api/advisor/students/{self.student.pk}/transcript/").data[0]["grade"], "DD")
        approved = self.decide(pk, note="Approved by synthetic advisor")
        self.assertEqual(approved.status_code, 200, approved.data)
        self.assertEqual(approved.data["feedback"]["advisor_id"], self.advisor.pk)
        self.assertEqual(approved.data["feedback"]["decision"], "APPROVED")
        self.assertEqual(approved.data["feedback"]["note"], "Approved by synthetic advisor")
        self.assertEqual(datetime.fromisoformat(approved.data["feedback"]["decided_at"]), NOW)
        self.assert_rule(self.decide(pk), "BR-13")
        self.assertEqual(ApprovalLog.objects.filter(request_id=pk).count(), 1)
        self.first.refresh_from_db()
        self.assertEqual(self.first.enrolled_count, 1)
        self.client.force_login(self.student.user)
        response = self.client.get(f"/api/enrollments/?term={TERM}")
        self.assertEqual(response.data[0]["section_id"], self.first.pk)
        self.assertEqual(self.client.get("/api/enrollments/").data[0]["section_id"], self.first.pk)

    def test_rejection_feedback_immutable_and_resubmit(self):
        self.enroll(self.second)
        pk = self.submit(self.first).data["request_id"]
        self.assert_rule(self.decide(pk, "reject"), "BR-16", 400)
        self.assert_rule(self.decide(pk, "reject", note="   "), "BR-16", 400)
        response = self.decide(pk, "reject", note="  Revise selection.  ")
        self.assertEqual(response.data["status"], "REJECTED")
        self.assertEqual(response.data["feedback"]["note"], "Revise selection.")
        self.assertEqual(self.client.patch(f"/api/advisor/requests/{pk}/", {}, format="json").status_code, 405)
        self.assertTrue(Enrollment.objects.filter(student=self.student, section=self.second).exists())
        self.second.refresh_from_db()
        self.assertEqual(self.second.enrolled_count, 1)
        self.client.force_login(self.student.user)
        self.assertEqual(self.submit(self.first).status_code, 201)
        self.assertEqual(ApprovalLog.objects.get(request_id=pk).decision, "REJECTED")

    def test_role_and_object_scope(self):
        pk = self.submit(self.first).data["request_id"]
        self.assertEqual(self.client.get("/api/advisor/requests/").status_code, 403)
        self.assertEqual(self.client.post(f"/api/advisor/requests/{pk}/approve/", {}).status_code, 403)
        outsider = self.make_advisor("other")
        other_student = self.make_student("103", outsider)
        self.client.force_login(other_student.user)
        self.assertEqual(self.client.get(f"/api/registrations/{pk}/").status_code, 403)
        self.assertEqual(self.client.get("/api/registrations/").data, [])
        self.client.force_login(outsider.user)
        self.assertEqual(self.client.get("/api/advisor/requests/").data["pending_count"], 0)
        self.assertEqual(self.client.get(f"/api/advisor/requests/{pk}/").status_code, 403)
        self.assertEqual(self.client.get(f"/api/advisor/students/{self.student.pk}/transcript/").status_code, 403)
        self.assertEqual(self.client.post(f"/api/advisor/requests/{pk}/approve/", {}).status_code, 403)
        self.assertEqual(self.client.get("/api/graduation/progress/").status_code, 403)
        self.assertEqual(self.submit(self.first).status_code, 403)

    def test_approval_refuses_full_section_without_partial_updates(self):
        pk = self.submit(self.first, self.second).data["request_id"]
        self.second.enrolled_count = self.second.capacity
        self.second.save(update_fields=["enrolled_count"])
        response = self.decide(pk)
        self.assert_rule(response, "BR-11")
        self.assertEqual(RegistrationRequest.objects.get(pk=pk).status, "PENDING")
        self.assertFalse(Enrollment.objects.exists())
        self.assertFalse(ApprovalLog.objects.exists())
        self.first.refresh_from_db()
        self.assertEqual(self.first.enrolled_count, 0)

    def test_approval_rolls_back_after_mutations_if_log_fails(self):
        pk = self.submit(self.first, self.second).data["request_id"]
        with mock.patch("core.services.registration.ApprovalLog.objects.create", side_effect=RuntimeError("forced failure")):
            with self.assertRaisesRegex(RuntimeError, "forced failure"):
                decide_request(self.advisor, pk, "APPROVED")
        self.first.refresh_from_db()
        self.second.refresh_from_db()
        self.assertEqual((self.first.enrolled_count, self.second.enrolled_count), (0, 0))
        self.assertFalse(Enrollment.objects.exists())
        self.assertFalse(ApprovalLog.objects.exists())
        self.assertEqual(RegistrationRequest.objects.get(pk=pk).status, "PENDING")

    def test_drop_approval_preserves_occupancy_from_outside_workflow(self):
        self.enroll(self.first, external_seats=3)
        pk = self.submit(self.first, request_type="DROP").data["request_id"]
        approved = self.decide(pk)
        self.assertEqual(approved.status_code, 200)
        self.assertIsNone(approved.data["feedback"]["note"])
        self.assertFalse(Enrollment.objects.filter(section=self.first).exists())
        self.first.refresh_from_db()
        self.assertEqual(self.first.enrolled_count, 3)

    def test_progress_categories_weighting_latest_and_empty(self):
        core = CurriculumRequirement.objects.create(category="CORE", required_akts=180)
        elective = CurriculumRequirement.objects.create(category="ELECTIVE", required_akts=60)
        CurriculumCourse.objects.create(course=self.first.course, category=core, semester=1)
        CurriculumCourse.objects.create(course=self.second.course, category=elective, semester=1)
        empty = self.client.get("/api/graduation/progress/").data
        self.assertIsNone(empty["cgpa"])
        self.assertEqual(empty["total_completed_akts"], 0)
        third = self.make_section("SYN103", akts=3)
        for section, number, grade in ((self.first, 1, "FF"), (self.first, 2, "BA"),
                                       (self.second, 1, "DD"), (third, 1, "DZ")):
            TranscriptRecord.objects.create(student=self.student, course=section.course,
                                            term=TERM, attempt_no=number, grade=grade)
        result = self.client.get("/api/graduation/progress/").data
        self.assertEqual(result["categories"]["CORE"], {
            "required_akts": 180, "completed_akts": 6, "remaining_akts": 174,
        })
        self.assertEqual(result["categories"]["ELECTIVE"]["completed_akts"], 6)
        self.assertEqual(result["completion_percentage"], 5)
        self.assertEqual(result["cgpa"], 1.8)

    def test_session_write_requires_csrf(self):
        csrf_client = APIClient(enforce_csrf_checks=True)
        csrf_client.force_login(self.student.user)
        response = csrf_client.post("/api/registrations/", self.payload(self.first), format="json")
        self.assertEqual(response.status_code, 403)
        token = csrf_client.get("/api/auth/csrf/").data["csrf_token"]
        response = csrf_client.post("/api/registrations/", self.payload(self.first), format="json",
                                    HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 201, response.data)

    def test_ten_section_performance_sample(self):
        sections = [self.first, self.second]
        for index in range(8):
            sections.append(self.make_section(f"PERF{index:02}"))
        for section in sections:
            self.meeting(section)
            self.meeting(section, day=2)
        prerequisite = self.make_section("PERFPREREQ")
        for section in sections:
            Prerequisite.objects.create(course=section.course, prerequisite=prerequisite.course)
        selections = {"term": TERM, "section_ids": [section.pk for section in sections]}
        for endpoint, body, expected_errors in (
            ("prerequisites", selections, 10),
            ("conflicts", selections, 90),
            ("cart", self.payload(*sections), 100),
        ):
            timings = []
            for _ in range(5):
                start = perf_counter()
                response = self.client.post(f"/api/validation/{endpoint}/", body, format="json")
                timings.append(perf_counter() - start)
                self.assertEqual(response.status_code, 200, response.data)
                self.assertEqual(len(response.data["errors"]), expected_errors)
            if os.environ.get("SWE307_REPORT_TIMINGS") == "1":
                print(f"\nTen-section {endpoint} validation ({connection.vendor}), 5 in-process API calls: "
                      f"min={min(timings):.3f}s max={max(timings):.3f}s", flush=True)


@skipUnless(connection.vendor == "mysql", "Row-locking tests require MySQL.")
class MySQLWorkflowConcurrencyTests(WorkflowFixtures, TransactionTestCase):
    def race(self, actions):
        barrier = Barrier(len(actions))

        def execute(action):
            close_old_connections()
            try:
                with connections["default"].cursor() as cursor:
                    cursor.execute("SELECT CONNECTION_ID()")
                    connection_id = cursor.fetchone()[0]
                barrier.wait(timeout=10)
                try:
                    outcome = action().status
                except WorkflowError as exc:
                    outcome = exc.error["rule_id"]
                return connection_id, outcome
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(actions)) as executor:
            results = list(executor.map(execute, actions, timeout=25))
        self.assertEqual(len({connection_id for connection_id, _ in results}), len(actions))
        return [outcome for _, outcome in results]

    def test_two_students_compete_for_last_seat(self):
        self.first.capacity = 1
        self.first.save(update_fields=["capacity"])
        other = self.make_student("102", self.advisor)
        requests = [submit_request(student, TERM, [self.first.pk], "REGISTER")
                    for student in (self.student, other)]
        result = self.race([
            lambda: decide_request(self.advisor, requests[0].pk, "APPROVED"),
            lambda: decide_request(self.advisor, requests[1].pk, "APPROVED"),
        ])
        self.assertCountEqual(result, ["APPROVED", "BR-11"])
        self.first.refresh_from_db()
        self.assertEqual(self.first.enrolled_count, 1)
        self.assertEqual(Enrollment.objects.filter(section=self.first).count(), 1)
        self.assertEqual(ApprovalLog.objects.count(), 1)
        self.assertEqual(RegistrationRequest.objects.filter(status="PENDING").count(), 1)

    def test_concurrent_requests_from_same_student(self):
        result = self.race([
            lambda: submit_request(self.student, TERM, [self.first.pk], "REGISTER"),
            lambda: submit_request(self.student, TERM, [self.second.pk], "REGISTER"),
        ])
        self.assertCountEqual(result, ["PENDING", "BR-13"])
        self.assertEqual(RegistrationRequest.objects.filter(student=self.student, status="PENDING").count(), 1)

    def test_concurrent_decisions_on_same_request(self):
        request = submit_request(self.student, TERM, [self.first.pk], "REGISTER")
        result = self.race([lambda: decide_request(self.advisor, request.pk, "APPROVED")] * 2)
        self.assertCountEqual(result, ["APPROVED", "BR-13"])
        self.assertEqual(ApprovalLog.objects.count(), 1)
        self.assertEqual(Enrollment.objects.count(), 1)
