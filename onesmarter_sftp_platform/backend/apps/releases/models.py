from django.db import models


class ReleaseDownloadStat(models.Model):
    platform_key = models.CharField(max_length=24, unique=True)
    download_count = models.PositiveIntegerField(default=0)
    last_downloaded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["platform_key"]

    def __str__(self) -> str:
        return f"{self.platform_key}: {self.download_count}"


class DownloadAuditEvent(models.Model):
    platform_key = models.CharField(max_length=24)
    filename = models.CharField(max_length=255)
    sha256 = models.CharField(max_length=64)
    user_agent = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
