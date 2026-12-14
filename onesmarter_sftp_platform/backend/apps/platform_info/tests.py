from rest_framework.test import APITestCase


class PlatformInfoApiTests(APITestCase):
    def test_overview_and_health_and_ask_ai(self):
        health = self.client.get("/api/v1/platform/health/")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["status"], "healthy")

        overview = self.client.get("/api/v1/platform/overview/")
        self.assertEqual(overview.status_code, 200)
        self.assertGreaterEqual(len(overview.json()["pillars"]), 4)
        self.assertGreaterEqual(len(overview.json()["pricing"]), 3)

        ai = self.client.post(
            "/api/v1/platform/ask-ai/",
            {"question": "How do I download the Windows SFTP client and verify SHA-256?"},
            format="json",
        )
        self.assertEqual(ai.status_code, 200)
        self.assertIn("OneSmarter-SFTP-Client.exe", ai.json()["answer"])

    def test_root_serves_built_react_spa_index(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"OneSmarter SFTP", resp.content)

    def test_status_summary_and_config_generator(self):
        st = self.client.get("/api/v1/platform/status-summary/")
        self.assertEqual(st.status_code, 200)
        self.assertEqual(st.json()["gateway_status"], "Operational")
        self.assertEqual(st.json()["artifacts_online"], 3)

        cfg = self.client.post(
            "/api/v1/platform/config-generator/",
            {
                "host": "sftp.onesmarter.com",
                "port": 2222,
                "username": "yash_admin",
                "auth_method": "key",
                "target": "openssh_cli",
            },
            format="json",
        )
        self.assertEqual(cfg.status_code, 200)
        self.assertIn("StrictHostKeyChecking=yes", cfg.json()["snippet"])
        self.assertIn("yash_admin@sftp.onesmarter.com", cfg.json()["snippet"])

        bad_port = self.client.post(
            "/api/v1/platform/config-generator/",
            {"host": "sftp.onesmarter.com", "port": 99999, "username": "u"},
            format="json",
        )
        self.assertEqual(bad_port.status_code, 400)
