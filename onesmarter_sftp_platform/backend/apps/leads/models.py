import uuid
from django.db import models


class EnterpriseInquiry(models.Model):
    INQUIRY_CHOICES = [
        ("trial", "Start Free Trial"),
        ("sales", "Contact Sales"),
        ("security_brief", "Security Architecture Review"),
    ]
    DEPLOYMENT_CHOICES = [
        ("cloud", "OneSmarter Managed Cloud"),
        ("on_prem", "On-Premises / Dedicated VPC"),
        ("hybrid", "Hybrid Multi-Tenant Gateway"),
    ]

    reference_id = models.CharField(max_length=16, unique=True, editable=False)
    full_name = models.CharField(max_length=120)
    work_email = models.EmailField(max_length=160)
    company = models.CharField(max_length=140)
    team_size = models.CharField(max_length=40, default="10-50")
    deployment_mode = models.CharField(max_length=24, choices=DEPLOYMENT_CHOICES, default="cloud")
    inquiry_type = models.CharField(max_length=24, choices=INQUIRY_CHOICES, default="trial")
    use_case = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.reference_id:
            self.reference_id = f"OS-{uuid.uuid4().hex[:8].upper()}"
        super().save(*args, **kwargs)
