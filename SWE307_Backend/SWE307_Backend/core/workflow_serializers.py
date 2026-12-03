from rest_framework import serializers

from core.models import ApprovalLog, CourseSection, RegistrationRequest, RequestItem, TranscriptRecord
from core.serializers import CourseSectionSerializer
from core.services.academic import issue


class TextField(serializers.CharField):
    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class SectionIDField(serializers.IntegerField):
    def to_internal_value(self, data):
        if type(data) is not int:
            self.fail("invalid")
        return super().to_internal_value(data)


def validate_section_ids(section_ids):
    if len(set(section_ids)) != len(section_ids):
        raise serializers.ValidationError(issue(
            "BR-06", "The same section was selected more than once.",
            "Remove duplicate section IDs.", code="DUPLICATE_SECTION",
        ))
    return section_ids


class SelectionSerializer(serializers.Serializer):
    term = TextField(max_length=20, trim_whitespace=False)
    section_ids = serializers.ListField(
        child=SectionIDField(min_value=1, max_value=2147483647),
        allow_empty=False, validators=[validate_section_ids],
    )


class RequestSubmissionSerializer(SelectionSerializer):
    request_type = serializers.ChoiceField(choices=("REGISTER", "DROP"))


class CartValidationSerializer(RequestSubmissionSerializer):
    section_ids = serializers.ListField(
        child=SectionIDField(min_value=1, max_value=2147483647),
        allow_empty=True, validators=[validate_section_ids],
    )


class DecisionSerializer(serializers.Serializer):
    note = TextField(required=False, allow_blank=True, max_length=4000, default="")


class WorkflowSectionSerializer(CourseSectionSerializer):
    course_id = serializers.IntegerField(read_only=True)
    course_code = serializers.CharField(source="course.code", read_only=True)
    course_title = serializers.CharField(source="course.title", read_only=True)

    class Meta(CourseSectionSerializer.Meta):
        model = CourseSection
        fields = CourseSectionSerializer.Meta.fields + ["course_id", "course_code", "course_title"]


class RequestItemSerializer(serializers.ModelSerializer):
    section = WorkflowSectionSerializer(read_only=True)

    class Meta:
        model = RequestItem
        fields = ["section"]


class ApprovalLogSerializer(serializers.ModelSerializer):
    advisor_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = ApprovalLog
        fields = ["advisor_id", "decision", "note", "decided_at"]


class RegistrationSerializer(serializers.ModelSerializer):
    student_id = serializers.IntegerField(read_only=True)
    items = RequestItemSerializer(source="requestitem_set", many=True, read_only=True)
    feedback = ApprovalLogSerializer(source="approvallog", read_only=True, default=None)

    class Meta:
        model = RegistrationRequest
        fields = ["request_id", "student_id", "term", "request_type", "status",
                  "submitted_at", "items", "feedback"]


class TranscriptSerializer(serializers.ModelSerializer):
    course_id = serializers.IntegerField(read_only=True)
    course_code = serializers.CharField(source="course.code", read_only=True)
    course_title = serializers.CharField(source="course.title", read_only=True)
    akts = serializers.IntegerField(source="course.akts", read_only=True)

    class Meta:
        model = TranscriptRecord
        fields = ["course_id", "course_code", "course_title", "akts", "term", "attempt_no", "grade"]
