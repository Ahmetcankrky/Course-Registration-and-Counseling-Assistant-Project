from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager


class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        user = self.model(
            email=self.normalize_email(email),
            **extra_fields
        )
        user.set_password(password)
        user.save(using=self._db)
        return user


class User(AbstractBaseUser):
    user_id = models.AutoField(primary_key=True)
    full_name = models.CharField(max_length=120)
    email = models.EmailField(max_length=255, unique=True)
    password = models.CharField(
        max_length=255, db_column="password_hash"
    )
    role = models.CharField(
        max_length=10,
        choices=[
            ("STUDENT", "Student"),
            ("ADVISOR", "Advisor")
        ]
    )
    privacy_accepted_at = models.DateTimeField(
        null=True, blank=True
    )

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name", "role"]

    class Meta:
        db_table = "Users"

    def __str__(self):
        return self.full_name


class Advisor(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.PROTECT,
        primary_key=True,
        db_column="user_id"
    )

    class Meta:
        db_table = "Advisors"


class Student(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.PROTECT,
        primary_key=True,
        db_column="user_id"
    )
    student_number = models.CharField(
        max_length=20, unique=True
    )
    advisor = models.ForeignKey(
        Advisor,
        on_delete=models.PROTECT,
        db_column="advisor_id"
    )

    class Meta:
        db_table = "Students"


class Course(models.Model):
    course_id = models.AutoField(primary_key=True)
    code = models.CharField(max_length=20, unique=True)
    title = models.CharField(max_length=150)
    akts = models.PositiveIntegerField()

    class Meta:
        db_table = "Courses"

    def __str__(self):
        return self.code


class CourseSection(models.Model):
    section_id = models.AutoField(primary_key=True)
    course = models.ForeignKey(
        Course,
        on_delete=models.PROTECT,
        db_column="course_id"
    )
    term = models.CharField(max_length=20)
    section_no = models.CharField(max_length=10)
    capacity = models.PositiveIntegerField()
    enrolled_count = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "Course_Sections"
        constraints = [
            models.UniqueConstraint(
                fields=["course", "term", "section_no"],
                name="unique_course_section"
            ),
            models.CheckConstraint(
                condition=models.Q(
                    enrolled_count__lte=models.F("capacity")
                ),
                name="valid_section_capacity"
            )
        ]
        indexes = [
            models.Index(fields=["course", "term"])
        ]


class SectionSchedule(models.Model):
    schedule_id = models.AutoField(primary_key=True)
    section = models.ForeignKey(
        CourseSection,
        on_delete=models.CASCADE,
        db_column="section_id"
    )
    weekday = models.IntegerField()
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta:
        db_table = "Section_Schedules"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    end_time__gt=models.F("start_time")
                ),
                name="valid_schedule_time"
            ),
            models.CheckConstraint(
                condition=models.Q(
                    weekday__gte=1, weekday__lte=7
                ),
                name="valid_weekday"
            )
        ]
        indexes = [
            models.Index(fields=["section", "weekday"])
        ]


class Prerequisite(models.Model):
    pk = models.CompositePrimaryKey(
        "course_id", "prerequisite_id"
    )
    course = models.ForeignKey(
        Course,
        on_delete=models.PROTECT,
        related_name="prerequisites",
        db_column="course_id"
    )
    prerequisite = models.ForeignKey(
        Course,
        on_delete=models.PROTECT,
        related_name="required_for",
        db_column="prerequisite_id"
    )
    minimum_grade = models.CharField(
        max_length=2, default="DD"
    )

    class Meta:
        db_table = "Prerequisites"
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(
                    course=models.F("prerequisite")
                ),
                name="no_self_prerequisite"
            )
        ]


class RegistrationRequest(models.Model):
    request_id = models.AutoField(primary_key=True)
    student = models.ForeignKey(
        Student,
        on_delete=models.PROTECT,
        db_column="student_id"
    )
    term = models.CharField(max_length=20)
    request_type = models.CharField(
        max_length=12,
        choices=[
            ("REGISTER", "Register"),
            ("DROP", "Drop")
        ]
    )
    status = models.CharField(
        max_length=10,
        choices=[
            ("PENDING", "Pending"),
            ("APPROVED", "Approved"),
            ("REJECTED", "Rejected")
        ],
        default="PENDING"
    )
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "Registration_Requests"
        indexes = [
            models.Index(fields=["student", "status"])
        ]


class RequestItem(models.Model):
    pk = models.CompositePrimaryKey(
        "request_id", "section_id"
    )
    request = models.ForeignKey(
        RegistrationRequest,
        on_delete=models.CASCADE,
        db_column="request_id"
    )
    section = models.ForeignKey(
        CourseSection,
        on_delete=models.PROTECT,
        db_column="section_id"
    )

    class Meta:
        db_table = "Request_Items"


class Enrollment(models.Model):
    pk = models.CompositePrimaryKey(
        "student_id", "section_id"
    )
    student = models.ForeignKey(
        Student,
        on_delete=models.PROTECT,
        db_column="student_id"
    )
    section = models.ForeignKey(
        CourseSection,
        on_delete=models.PROTECT,
        db_column="section_id"
    )
    enrolled_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "Enrollments"


class ApprovalLog(models.Model):
    log_id = models.AutoField(primary_key=True)
    request = models.OneToOneField(
        RegistrationRequest,
        on_delete=models.PROTECT,
        db_column="request_id"
    )
    advisor = models.ForeignKey(
        Advisor,
        on_delete=models.PROTECT,
        db_column="advisor_id"
    )
    decision = models.CharField(
        max_length=10,
        choices=[
            ("APPROVED", "Approved"),
            ("REJECTED", "Rejected")
        ]
    )
    note = models.TextField(null=True, blank=True)
    decided_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "Approval_Logs"
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(decision="APPROVED")
                    | (
                        models.Q(decision="REJECTED")
                        & models.Q(note__isnull=False)
                        & ~models.Q(note="")
                    )
                ),
                name="valid_approval_decision"
            )
        ]


class CurriculumRequirement(models.Model):
    category = models.CharField(
        max_length=10,
        primary_key=True,
        choices=[
            ("CORE", "Core"),
            ("ELECTIVE", "Elective")
        ]
    )
    required_akts = models.PositiveIntegerField()

    class Meta:
        db_table = "Curriculum_Requirements"


class CurriculumCourse(models.Model):
    course = models.OneToOneField(
        Course,
        on_delete=models.PROTECT,
        primary_key=True,
        db_column="course_id"
    )
    category = models.ForeignKey(
        CurriculumRequirement,
        on_delete=models.PROTECT,
        db_column="category"
    )
    semester = models.PositiveIntegerField()

    class Meta:
        db_table = "Curriculum_Courses"


class TranscriptRecord(models.Model):
    record_id = models.AutoField(primary_key=True)
    student = models.ForeignKey(
        Student,
        on_delete=models.PROTECT,
        db_column="student_id"
    )
    course = models.ForeignKey(
        Course,
        on_delete=models.PROTECT,
        db_column="course_id"
    )
    term = models.CharField(max_length=20)
    attempt_no = models.PositiveIntegerField()
    grade = models.CharField(max_length=2)

    class Meta:
        db_table = "Transcript_Records"
        constraints = [
            models.UniqueConstraint(
                fields=["student", "course", "attempt_no"],
                name="unique_transcript_attempt"
            )
        ]
        indexes = [
            models.Index(
                fields=["student", "course", "attempt_no"]
            )
        ]


