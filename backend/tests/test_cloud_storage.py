import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

import main
import migrate_cloud_storage
from storage import StorageConfigurationError, cloud_storage_is_configured


class CloudStorageTests(unittest.TestCase):
    def test_cloud_storage_requires_both_providers(self):
        empty_config = {
            "SUPABASE_URL": "",
            "SUPABASE_SERVICE_ROLE_KEY": "",
            "R2_ACCOUNT_ID": "",
            "R2_ACCESS_KEY_ID": "",
            "R2_SECRET_ACCESS_KEY": "",
            "R2_BUCKET": "",
            "R2_PUBLIC_BASE_URL": "",
        }
        with patch.dict(os.environ, empty_config, clear=True):
            self.assertFalse(cloud_storage_is_configured())

        partial_config = {**empty_config, "SUPABASE_URL": "https://example.supabase.co"}
        with patch.dict(os.environ, partial_config, clear=True):
            with self.assertRaises(StorageConfigurationError):
                cloud_storage_is_configured()

    def test_migration_uploads_referenced_media_once(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "photo.jpg"
            path.write_bytes(b"image")
            env = {
                "R2_ACCOUNT_ID": "account",
                "R2_ACCESS_KEY_ID": "access",
                "R2_SECRET_ACCESS_KEY": "secret",
                "R2_BUCKET": "portfolio",
                "R2_PUBLIC_BASE_URL": "https://media.example",
            }
            client = Mock()
            values = {"hero": ["/uploads/photo.jpg"], "about": "/uploads/photo.jpg"}
            with patch.dict(os.environ, env, clear=True), patch.object(
                migrate_cloud_storage, "UPLOADS", Path(directory)
            ):
                migrated = migrate_cloud_storage.migrate_value(values, client, "portfolio", {})

            expected_url = "https://media.example/photo.jpg"
            self.assertEqual(migrated["hero"][0], expected_url)
            self.assertEqual(migrated["about"], expected_url)
            client.upload_file.assert_called_once()

    def test_brevo_email_uses_transactional_api_and_client_reply_to(self):
        inquiry = main.Contact(
            name="Tester",
            email="tester@example.com",
            phone="",
            reference_url=None,
            service="Photo",
            message="A test inquiry",
        )
        with patch.object(main.urllib.request, "urlopen") as urlopen:
            urlopen.return_value.__enter__.return_value.status = 201
            main.send_brevo_email(
                inquiry,
                "owner@example.com",
                "test-api-key",
                "sender@example.com",
                "Portfolio enquiries",
            )

        request = urlopen.call_args.args[0]
        body = json.loads(request.data)
        self.assertEqual(request.full_url, "https://api.brevo.com/v3/smtp/email")
        self.assertEqual(request.get_header("Api-key"), "test-api-key")
        self.assertEqual(body["to"], [{"email": "owner@example.com"}])
        self.assertEqual(body["replyTo"], {"name": "Tester", "email": "tester@example.com"})
        self.assertIn("A test inquiry", body["textContent"])

    def test_inquiry_is_reported_saved_when_brevo_notification_fails(self):
        client = TestClient(main.app)
        payload = {
            "name": "Tester",
            "email": "tester@example.com",
            "phone": "",
            "reference_url": None,
            "service": "Photo",
            "message": "A test inquiry",
        }
        with patch.object(main, "save_inquiry", return_value="supabase"), patch.dict(
            os.environ,
            {
                "BREVO_API_KEY": "test-api-key",
                "BREVO_SENDER_EMAIL": "sender@example.com",
                "MAIL_TO": "owner@example.com",
            },
        ), patch.object(main, "send_brevo_email", side_effect=OSError("offline")), patch.object(
            main.logger, "exception"
        ):
            response = client.post("/api/contact", json=payload)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["delivery"], "saved")
        self.assertEqual(response.json()["email_notification"], "failed")


if __name__ == "__main__":
    unittest.main()
