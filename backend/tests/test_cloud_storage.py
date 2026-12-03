import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

import main
import migrate_cloud_storage
from storage import (
    StorageConfigurationError,
    SUPABASE_MEDIA_BUCKET,
    supabase_is_configured,
    upload_to_supabase,
)


class CloudStorageTests(unittest.TestCase):
    def test_supabase_storage_configuration(self):
        empty_config = {"SUPABASE_URL": "", "SUPABASE_SERVICE_ROLE_KEY": ""}
        with patch.dict(os.environ, empty_config, clear=True):
            self.assertFalse(supabase_is_configured())

        partial_config = {**empty_config, "SUPABASE_URL": "https://example.supabase.co"}
        with patch.dict(os.environ, partial_config, clear=True):
            with self.assertRaises(StorageConfigurationError):
                supabase_is_configured()

        complete_config = {
            "SUPABASE_URL": "https://example.supabase.co",
            "SUPABASE_SERVICE_ROLE_KEY": "test-key",
        }
        with patch.dict(os.environ, complete_config, clear=True):
            self.assertTrue(supabase_is_configured())

    def test_upload_uses_public_supabase_bucket(self):
        bucket = Mock()
        bucket.get_public_url.return_value = "https://example.supabase.co/media/photo.jpg"
        client = Mock()
        client.storage.from_.return_value = bucket
        with patch("storage.get_supabase_client", return_value=client):
            result = upload_to_supabase(io.BytesIO(b"image"), "photo.jpg", "image/jpeg")

        self.assertEqual(result, "https://example.supabase.co/media/photo.jpg")
        client.storage.from_.assert_called_once_with(SUPABASE_MEDIA_BUCKET)
        bucket.upload.assert_called_once_with(
            "photo.jpg",
            unittest.mock.ANY,
            {"content-type": "image/jpeg", "upsert": "true"},
        )

    def test_migration_uploads_referenced_media_once(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "photo.jpg"
            path.write_bytes(b"image")
            values = {"hero": ["/uploads/photo.jpg"], "about": "/uploads/photo.jpg"}
            with patch.object(migrate_cloud_storage, "UPLOADS", Path(directory)), patch.object(
                migrate_cloud_storage,
                "upload_to_supabase",
                return_value="https://example.supabase.co/storage/photo.jpg",
            ) as upload:
                migrated = migrate_cloud_storage.migrate_value(values, {})

        expected_url = "https://example.supabase.co/storage/photo.jpg"
        self.assertEqual(migrated["hero"][0], expected_url)
        self.assertEqual(migrated["about"], expected_url)
        upload.assert_called_once()

    def test_migration_rejects_unexpected_media_paths(self):
        with self.assertRaises(ValueError):
            migrate_cloud_storage.migrate_value({"image": "/uploads/subdir/photo.jpg"}, {})

    def test_supabase_upload_respects_free_file_limit(self):
        client = TestClient(main.app)
        with patch.object(main, "need_admin"), patch.object(
            main, "supabase_is_configured", return_value=True
        ), patch.object(main, "MAX_BYTES", 1024), patch.object(
            main, "SUPABASE_FREE_MAX_FILE_BYTES", 5
        ), patch.object(main, "upload_to_supabase") as upload:
            response = client.post(
                "/api/admin/upload",
                files={"file": ("sample.jpg", b"123456", "image/jpeg")},
            )

        self.assertEqual(response.status_code, 413)
        upload.assert_not_called()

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
