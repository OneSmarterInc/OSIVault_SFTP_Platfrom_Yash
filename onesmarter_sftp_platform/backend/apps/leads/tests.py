from rest_framework.test import APITestCase
from apps.leads.models import EnterpriseInquiry


class LeadsApiTests(APITestCase):
    def test_create_inquiry_and_non_pii_summary(self):
        resp = self.client.post(
            "/api/v1/inquiries/",
            {
                "full_name": "Yash Sharma",
                "work_email": "yash@onesmarter.com",
                "company": "OneSmarter Inc",
                "team_size": "50-250",
                "deployment_mode": "hybrid",
                "inquiry_type": "trial",
                "use_case": "HIPAA EDI 834 Vault Automation",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertTrue(body["reference_id"].startswith("OS-"))
        self.assertEqual(EnterpriseInquiry.objects.count(), 1)

        summary = self.client.get("/api/v1/inquiries/").json()
        self.assertEqual(summary["total_requests"], 1)
        self.assertNotIn("yash@onesmarter.com", str(summary))

    def test_invalid_email_rejected(self):
        resp = self.client.post(
            "/api/v1/inquiries/",
            {"full_name": "A", "work_email": "not-an-email", "company": "X"},
            format="json",
        )
        self.assertEqual(resp.status_code, 400)
