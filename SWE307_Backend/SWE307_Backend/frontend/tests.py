import json
import os
from datetime import datetime, time, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from django.test import TestCase
from rest_framework.test import APIClient

from core.models import (
    Advisor,
    Course,
    CourseSection,
    CurriculumCourse,
    CurriculumRequirement,
    Prerequisite,
    SectionSchedule,
    Student,
    TranscriptRecord,
    User,
)


class FrontendPortalTests(TestCase):
    def setUp(self):
        self.tmpdir = TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.calendar_path = Path(self.tmpdir.name) / "calendar.json"
        self.calendar_path.write_text(
            json.dumps({
                "2026-FALL": {
                    "registration": {
                        "opens_at": "2026-08-01T00:00:00+03:00",
                        "closes_at": "2026-12-20T00:00:00+03:00",
                    },
                    "add_drop": {
                        "opens_at": "2026-09-01T00:00:00+03:00",
                        "closes_at": "2026-12-31T00:00:00+03:00",
                    },
                }
            }),
            encoding="utf-8",
        )
        patcher = mock.patch.dict(os.environ, {"ACADEMIC_CALENDAR_FILE": str(self.calendar_path)})
        patcher.start()
        self.addCleanup(patcher.stop)

        self.advisor_user = User.objects.create_user(
            email="advisor.demo@istinye.edu.tr",
            password="DemoAdvisor2026!",
            full_name="Dr. Demo Advisor",
            role="ADVISOR",
        )
        self.advisor = Advisor.objects.create(user=self.advisor_user)

        self.other_advisor_user = User.objects.create_user(
            email="advisor.other@istinye.edu.tr",
            password="DemoAdvisor2026!",
            full_name="Dr. Other Advisor",
            role="ADVISOR",
        )
        self.other_advisor = Advisor.objects.create(user=self.other_advisor_user)

        self.student_user = User.objects.create_user(
            email="student.demo@istinye.edu.tr",
            password="DemoStudent2026!",
            full_name="Demo Student A",
            role="STUDENT",
        )
        self.student = Student.objects.create(
            user=self.student_user,
            student_number="2409011001",
            advisor=self.advisor,
        )

        self.other_student_user = User.objects.create_user(
            email="student.other@istinye.edu.tr",
            password="DemoStudent2026!",
            full_name="Other Student B",
            role="STUDENT",
        )
        self.other_student = Student.objects.create(
            user=self.other_student_user,
            student_number="2409011002",
            advisor=self.other_advisor,
        )

        self.course = Course.objects.create(
            code="SWE307",
            title="Software Systems Analysis and Design",
            akts=6,
        )
        self.section = CourseSection.objects.create(
            course=self.course,
            term="2026-FALL",
            section_no="01",
            capacity=30,
            enrolled_count=0,
        )
        SectionSchedule.objects.create(
            section=self.section,
            weekday=1,
            start_time=time(9, 0),
            end_time=time(10, 50),
        )

    def test_anonymous_routes_and_redirects(self):
        res_entry = self.client.get("/")
        self.assertEqual(res_entry.status_code, 200)
        self.assertContains(res_entry, "Smart Course Registration")
        self.assertContains(res_entry, "KVKK Privacy Notice")

        res_student = self.client.get("/student/")
        self.assertEqual(res_student.status_code, 302)
        self.assertEqual(res_student["Location"], "/login/")

        res_advisor = self.client.get("/advisor/")
        self.assertEqual(res_advisor.status_code, 302)
        self.assertEqual(res_advisor["Location"], "/login/")

    def test_student_role_routing_and_403_on_advisor_pages(self):
        self.client.force_login(self.student_user)

        res_entry = self.client.get("/")
        self.assertEqual(res_entry.status_code, 302)
        self.assertEqual(res_entry["Location"], "/student/")

        res_student = self.client.get("/student/")
        self.assertEqual(res_student.status_code, 200)
        self.assertContains(res_student, "Course Catalog")
        self.assertContains(res_student, "Graduation Progress Audit")

        # US-03 AC2 & NFR-03: Student opening Advisor page gets HTTP 403
        res_advisor = self.client.get("/advisor/")
        self.assertEqual(res_advisor.status_code, 403)
        self.assertContains(res_advisor, "NFR-03", status_code=403)

        # Advisor directory API also enforces 403 for students
        res_dir = self.client.get("/api/frontend/advisor/advisees/")
        self.assertEqual(res_dir.status_code, 403)

    def test_advisor_role_routing_and_403_on_student_pages(self):
        self.client.force_login(self.advisor_user)

        res_entry = self.client.get("/")
        self.assertEqual(res_entry.status_code, 302)
        self.assertEqual(res_entry["Location"], "/advisor/")

        res_advisor = self.client.get("/advisor/")
        self.assertEqual(res_advisor.status_code, 200)
        self.assertContains(res_advisor, "Pending Advisee Requests Queue")

        # D10 / NFR-03: Advisor opening Student portal gets HTTP 403
        res_student = self.client.get("/student/")
        self.assertEqual(res_student.status_code, 403)
        self.assertContains(res_student, "NFR-03", status_code=403)

    def test_advisor_advisee_directory_scoped_to_assigned_advisees(self):
        self.client.force_login(self.advisor_user)
        res = self.client.get("/api/frontend/advisor/advisees/")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["assigned_advisee_count"], 1)
        self.assertIn(str(self.student.pk), data["advisees"])
        self.assertNotIn(str(self.other_student.pk), data["advisees"])
        self.assertEqual(data["course_akts"][str(self.course.pk)], 6)

    def test_bootstrap_exposes_calendar_csrf_and_user_context(self):
        res_anon = self.client.get("/api/frontend/bootstrap/")
        self.assertEqual(res_anon.status_code, 200)
        anon_data = res_anon.json()
        self.assertFalse(anon_data["authenticated"])
        self.assertTrue(anon_data["csrf_token"])
        self.assertTrue(anon_data["calendar"]["configured"])
        self.assertEqual(anon_data["calendar"]["default_term"], "2026-FALL")

        self.client.force_login(self.student_user)
        res_auth = self.client.get("/api/frontend/bootstrap/")
        auth_data = res_auth.json()
        self.assertTrue(auth_data["authenticated"])
        self.assertEqual(auth_data["user"]["role"], "STUDENT")
        self.assertEqual(auth_data["user"]["student_number"], "2409011001")
        self.assertEqual(auth_data["user"]["advisor_name"], "Dr. Demo Advisor")

    def test_csrf_login_logout_flow_redirects_after_logout(self):
        api_client = APIClient(enforce_csrf_checks=True)
        token = api_client.get("/api/auth/csrf/").data["csrf_token"]
        login_res = api_client.post(
            "/api/auth/login/",
            {"email": "student.demo@istinye.edu.tr", "password": "DemoStudent2026!"},
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(login_res.status_code, 200)
        next_token = login_res.data["csrf_token"]

        self.assertEqual(api_client.get("/student/").status_code, 200)
        logout_res = api_client.post(
            "/api/auth/logout/",
            {},
            format="json",
            HTTP_X_CSRFTOKEN=next_token,
        )
        self.assertEqual(logout_res.status_code, 200)
        # US-03 AC1: Protected pages redirect to login after logout
        after_logout = api_client.get("/student/")
        self.assertEqual(after_logout.status_code, 302)
        self.assertEqual(after_logout["Location"], "/login/")

    def test_end_to_end_seven_feature_browser_contract(self):
        """Simulates the complete browser SPA + Django API session workflow across all 7 features."""
        core_cat = CurriculumRequirement.objects.create(category="CORE", required_akts=180)
        elec_cat = CurriculumRequirement.objects.create(category="ELECTIVE", required_akts=60)
        prereq_course = Course.objects.create(code="SWE201", title="Data Structures", akts=6)
        clash_course = Course.objects.create(code="SWE305", title="Software Engineering", akts=6)
        CurriculumCourse.objects.create(course=self.course, category=core_cat, semester=5)
        CurriculumCourse.objects.create(course=prereq_course, category=core_cat, semester=3)
        CurriculumCourse.objects.create(course=clash_course, category=elec_cat, semester=5)
        Prerequisite.objects.create(course=clash_course, prerequisite=prereq_course, minimum_grade="DD")

        clash_section = CourseSection.objects.create(
            course=clash_course, term="2026-FALL", section_no="01", capacity=25, enrolled_count=0
        )
        SectionSchedule.objects.create(
            section=clash_section, weekday=1, start_time=time(10, 0), end_time=time(11, 50)
        )
        TranscriptRecord.objects.create(
            student=self.student, course=self.course, term="2025-FALL", attempt_no=1, grade="AA"
        )

        # 1. Student session login with CSRF
        student_client = APIClient(enforce_csrf_checks=True)
        csrf = student_client.get("/api/frontend/bootstrap/").json()["csrf_token"]
        login_res = student_client.post(
            "/api/auth/login/",
            {"email": "student.demo@istinye.edu.tr", "password": "DemoStudent2026!"},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(login_res.status_code, 200)
        csrf = login_res.data["csrf_token"]

        # 2. Course catalog + prerequisite preflight (F2 / F4)
        courses = student_client.get("/api/courses/?term=2026-FALL").json()
        self.assertEqual(len(courses), 2)
        prereq_res = student_client.post(
            "/api/validation/prerequisites/",
            {"term": "2026-FALL", "section_ids": [self.section.pk, clash_section.pk]},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        ).json()
        self.assertFalse(prereq_res["valid"])
        self.assertEqual(prereq_res["errors"][0]["rule_id"], "BR-07")

        # 3. Live cart validation detects BOTH BR-07 (prereq) and BR-09 (timetable clash) (F4 / F5)
        cart_res = student_client.post(
            "/api/validation/cart/",
            {"term": "2026-FALL", "request_type": "REGISTER", "section_ids": [self.section.pk, clash_section.pk]},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        ).json()
        self.assertFalse(cart_res["valid"])
        self.assertEqual([e["rule_id"] for e in cart_res["errors"]], ["BR-07", "BR-09"])

        # 4. Valid registration submission (F3)
        submit_res = student_client.post(
            "/api/registrations/",
            {"term": "2026-FALL", "request_type": "REGISTER", "section_ids": [self.section.pk]},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(submit_res.status_code, 201)
        req_id = submit_res.data["request_id"]
        self.assertEqual(submit_res.data["status"], "PENDING")

        # 5. Graduation progress (F6 — Student Only)
        progress = student_client.get("/api/graduation/progress/").json()
        self.assertEqual(progress["total_completed_akts"], 6)
        self.assertEqual(progress["cgpa"], 4.0)

        # 6. Advisor login, queue, transcript, BR-16 reject check, and approval (F7)
        advisor_client = APIClient(enforce_csrf_checks=True)
        adv_csrf = advisor_client.get("/api/frontend/bootstrap/").json()["csrf_token"]
        adv_login = advisor_client.post(
            "/api/auth/login/",
            {"email": "advisor.demo@istinye.edu.tr", "password": "DemoAdvisor2026!"},
            format="json",
            HTTP_X_CSRFTOKEN=adv_csrf,
        )
        self.assertEqual(adv_login.status_code, 200)
        adv_csrf = adv_login.data["csrf_token"]

        queue = advisor_client.get("/api/advisor/requests/").json()
        self.assertEqual(queue["pending_count"], 1)
        self.assertEqual(queue["requests"][0]["request_id"], req_id)

        transcript = advisor_client.get(f"/api/advisor/students/{self.student.pk}/transcript/").json()
        self.assertEqual(len(transcript), 1)
        self.assertEqual(transcript[0]["grade"], "AA")

        bad_reject = advisor_client.post(
            f"/api/advisor/requests/{req_id}/reject/",
            {"note": "   "},
            format="json",
            HTTP_X_CSRFTOKEN=adv_csrf,
        )
        self.assertEqual(bad_reject.status_code, 400)
        self.assertEqual(bad_reject.data["rule_id"], "BR-16")

        approved = advisor_client.post(
            f"/api/advisor/requests/{req_id}/approve/",
            {"note": "Approved for Fall 2026."},
            format="json",
            HTTP_X_CSRFTOKEN=adv_csrf,
        )
        self.assertEqual(approved.status_code, 200)
        self.assertEqual(approved.data["status"], "APPROVED")

        # 7. Student sees approved enrollment & can submit a DROP request (FR-12 / BR-14)
        enrolled = student_client.get("/api/enrollments/?term=2026-FALL").json()
        self.assertEqual(len(enrolled), 1)
        self.assertEqual(enrolled[0]["section_id"], self.section.pk)

        drop_res = student_client.post(
            "/api/registrations/",
            {"term": "2026-FALL", "request_type": "DROP", "section_ids": [self.section.pk]},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(drop_res.status_code, 201)
        drop_id = drop_res.data["request_id"]
        approve_drop = advisor_client.post(
            f"/api/advisor/requests/{drop_id}/approve/",
            {"note": "Drop approved."},
            format="json",
            HTTP_X_CSRFTOKEN=adv_csrf,
        )
        self.assertEqual(approve_drop.status_code, 200)
        self.assertEqual(student_client.get("/api/enrollments/?term=2026-FALL").json(), [])
