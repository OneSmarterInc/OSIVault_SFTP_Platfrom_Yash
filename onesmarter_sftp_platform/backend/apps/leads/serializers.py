from rest_framework import serializers
from .models import EnterpriseInquiry


class EnterpriseInquiryCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = EnterpriseInquiry
        fields = [
            "reference_id",
            "full_name",
            "work_email",
            "company",
            "team_size",
            "deployment_mode",
            "inquiry_type",
            "use_case",
            "created_at",
        ]
        read_only_fields = ["reference_id", "created_at"]

    def validate_full_name(self, value: str) -> str:
        clean = value.strip()
        if len(clean) < 2:
            raise serializers.ValidationError("Please enter your full name.")
        return clean

    def validate_company(self, value: str) -> str:
        clean = value.strip()
        if len(clean) < 2:
            raise serializers.ValidationError("Please enter your organization name.")
        return clean

    def validate_use_case(self, value: str) -> str:
        return value.strip()[:2000]
