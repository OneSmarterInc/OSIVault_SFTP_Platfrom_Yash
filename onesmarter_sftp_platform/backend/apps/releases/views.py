from django.db.models import F
from django.http import FileResponse, Http404
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import DownloadAuditEvent, ReleaseDownloadStat
from .serializers import ChecksumVerifySerializer
from .services import get_release_catalog, resolve_release_file, verify_checksum_against_manifest


class ReleaseCatalogView(APIView):
    """GET /api/v1/releases/ — Returns multi-OS client packages, SHA-256 checksums, and telemetry."""

    def get(self, request):
        counts = dict(ReleaseDownloadStat.objects.values_list("platform_key", "download_count"))
        return Response(get_release_catalog(download_counts=counts))


class ReleaseDownloadView(APIView):
    """GET /api/v1/releases/download/<platform_key>/ — Streams verified binary/archive safely."""

    def get(self, request, platform_key: str):
        resolved = resolve_release_file(platform_key)
        if not resolved:
            raise Http404("Requested release package was not found.")
        target_path, filename, sha256 = resolved

        stat_obj, _ = ReleaseDownloadStat.objects.get_or_create(platform_key=platform_key.lower())
        ReleaseDownloadStat.objects.filter(pk=stat_obj.pk).update(
            download_count=F("download_count") + 1,
            last_downloaded_at=timezone.now(),
        )
        DownloadAuditEvent.objects.create(
            platform_key=platform_key.lower(),
            filename=filename,
            sha256=sha256,
            user_agent=(request.META.get("HTTP_USER_AGENT") or "")[:250],
        )

        response = FileResponse(open(target_path, "rb"), as_attachment=True, filename=filename)
        response["X-Checksum-SHA256"] = sha256
        response["Cache-Control"] = "no-store"
        return response


class ReleaseChecksumVerifyView(APIView):
    """POST /api/v1/releases/verify-checksum/ — Constant-time SHA-256 verification."""

    def post(self, request):
        ser = ChecksumVerifySerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        res = verify_checksum_against_manifest(ser.validated_data["platform"], ser.validated_data["sha256"])
        code = status.HTTP_200_OK if res.get("valid") else status.HTTP_400_BAD_REQUEST
        return Response(res, status=code)
