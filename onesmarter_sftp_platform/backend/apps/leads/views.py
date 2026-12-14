from django.db.models import Count
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import EnterpriseInquiry
from .serializers import EnterpriseInquiryCreateSerializer


class InquiryEndpointView(APIView):
    """
    GET  /api/v1/inquiries/ — Returns anonymized inquiry statistics only (zero PII leak).
    POST /api/v1/inquiries/ — Validates & records a trial/demo request and returns reference ticket.
    """

    def get(self, request):
        by_type = dict(EnterpriseInquiry.objects.values_list("inquiry_type").annotate(c=Count("id")))
        return Response(
            {
                "total_requests": EnterpriseInquiry.objects.count(),
                "breakdown": by_type,
            }
        )

    def post(self, request):
        ser = EnterpriseInquiryCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        obj = ser.save()
        return Response(
            {
                "reference_id": obj.reference_id,
                "inquiry_type": obj.inquiry_type,
                "deployment_mode": obj.deployment_mode,
                "created_at": obj.created_at,
                "message": "Your OneSmarter Zero-Trust SFTP onboarding request has been registered.",
            },
            status=status.HTTP_201_CREATED,
        )
