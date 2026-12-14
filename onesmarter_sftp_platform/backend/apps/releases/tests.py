import hashlib
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.releases.models import DownloadAuditEvent, ReleaseDownloadStat


class ReleaseApiTests(APITestCase):
    def test_release_catalog_lists_all_three_platforms(self):
        resp = self.client.get("/api/v1/releases/")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        plats = {r["platform"]: r for r in data["releases"]}
        self.assertEqual(set(plats.keys()), {"windows", "macos", "linux"})
        for p, item in plats.items():
            self.assertTrue(item["available"], f"{p} artifact should be present")
            self.assertEqual(len(item["sha256"]), 64)

    def test_download_streams_binary_and_records_telemetry(self):
        resp = self.client.get("/api/v1/releases/download/linux/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("attachment", resp["Content-Disposition"])
        payload = b"".join(resp.streaming_content)
        self.assertGreater(len(payload), 1000)
        self.assertEqual(hashlib.sha256(payload).hexdigest(), resp["X-Checksum-SHA256"])

        stat_obj = ReleaseDownloadStat.objects.get(platform_key="linux")
        self.assertEqual(stat_obj.download_count, 1)
        self.assertEqual(DownloadAuditEvent.objects.filter(platform_key="linux").count(), 1)

    def test_path_traversal_or_unknown_platform_returns_404(self):
        for bad in ("../../etc/passwd", "bsd", "windows%2f.."):
            resp = self.client.get(f"/api/v1/releases/download/{bad}/")
            self.assertEqual(resp.status_code, 404)

    def test_verify_checksum_match_and_mismatch(self):
        cat = self.client.get("/api/v1/releases/").json()
        win = next(r for r in cat["releases"] if r["platform"] == "windows")

        ok = self.client.post(
            "/api/v1/releases/verify-checksum/",
            {"platform": "windows", "sha256": win["sha256"]},
            format="json",
        )
        self.assertEqual(ok.status_code, 200)
        self.assertTrue(ok.json()["matched"])

        bad = self.client.post(
            "/api/v1/releases/verify-checksum/",
            {"platform": "windows", "sha256": "0" * 64},
            format="json",
        )
        self.assertEqual(bad.status_code, 200)
        self.assertFalse(bad.json()["matched"])

    @override_settings(SFTP_CLIENT_RELEASES_DIR="/nonexistent_dir_xyz")
    def test_missing_releases_dir_fails_safely(self):
        resp = self.client.get("/api/v1/releases/download/windows/")
        self.assertEqual(resp.status_code, 404)
