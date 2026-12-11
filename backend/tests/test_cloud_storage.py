import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image
from fastapi.testclient import TestClient

import main
import migrate_cloud_storage
from media_optimizer import (
    VIDEO_OPTIMIZED_MARKER,
    compress_image,
    compress_video,
    is_optimized_video,
)
from storage import (
    StorageConfigurationError,
    supabase_is_configured,
    upload_to_supabase,
)


class CloudStorageTests(unittest.TestCase):
    def test_content_endpoint_keeps_its_local_fallback(self):
        client = TestClient(main.app)
        with patch.object(main, "supabase_is_configured", return_value=False), patch.object(
            main, "load", return_value={"name": "Local portfolio"}
        ):
            response = client.get("/api/content")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"name": "Local portfolio"})

    def test_supabase_storage_configuration(self):
        empty_config = {"SUPABASE_URL": "", "SUPABASE_SERVICE_KEY": ""}
        with patch.dict(os.environ, empty_config, clear=True):
            self.assertFalse(supabase_is_configured())

        partial_config = {**empty_config, "SUPABASE_URL": "https://example.supabase.co"}
        with patch.dict(os.environ, partial_config, clear=True):
            with self.assertRaises(StorageConfigurationError):
                supabase_is_configured()

        complete_config = {
            "SUPABASE_URL": "https://example.supabase.co",
            "SUPABASE_SERVICE_KEY": "test-key",
        }
        with patch.dict(os.environ, complete_config, clear=True):
            self.assertTrue(supabase_is_configured())

    def test_upload_uses_public_supabase_bucket(self):
        bucket = Mock()
        bucket.get_public_url.return_value = "https://example.supabase.co/media/photo.jpg"
        client = Mock()
        client.storage.from_.return_value = bucket
        with patch("storage.get_supabase_client", return_value=client), patch.dict(
            os.environ, {"SUPABASE_BUCKET": "custom-media"}
        ):
            result = upload_to_supabase(io.BytesIO(b"image"), "photo.jpg", "image/jpeg")

        self.assertEqual(result, "https://example.supabase.co/media/photo.jpg")
        client.storage.from_.assert_called_once_with("custom-media")
        bucket.upload.assert_called_once_with(
            "photo.jpg",
            unittest.mock.ANY,
            file_options={
                "content-type": "image/jpeg",
                "cache-control": "31536000",
                "upsert": "false",
            },
        )

    def test_compress_image_resizes_and_preserves_alpha(self):
        original = Image.new("RGBA", (2000, 1000), (200, 30, 20, 128))
        source = io.BytesIO()
        original.save(source, format="PNG")

        compressed, content_type, extension = compress_image(source.getvalue())

        with Image.open(io.BytesIO(compressed)) as result:
            self.assertEqual(result.format, "WEBP")
            self.assertEqual(result.mode, "RGBA")
            self.assertEqual(result.size, (1920, 960))
        self.assertEqual((content_type, extension), ("image/webp", ".webp"))

    def test_compress_image_applies_exif_orientation(self):
        original = Image.new("RGB", (300, 100), (20, 40, 60))
        exif = original.getexif()
        exif[274] = 6
        source = io.BytesIO()
        original.save(source, format="JPEG", exif=exif)

        compressed, _, _ = compress_image(source.getvalue())

        with Image.open(io.BytesIO(compressed)) as result:
            self.assertEqual(result.size, (100, 300))

    def test_compress_video_falls_back_when_ffmpeg_is_unavailable(self):
        original = b"small video payload"
        with patch("media_optimizer.shutil.which", return_value=None):
            result = compress_video(original)

        self.assertIs(result[0], original)
        self.assertEqual(result[1:], ("video/mp4", ".mp4"))

    def test_compress_video_marks_encoded_output(self):
        def fake_ffmpeg(command, **_kwargs):
            Path(command[-1]).write_bytes(b"mp4-data" + VIDEO_OPTIMIZED_MARKER)

        with patch("media_optimizer.shutil.which", return_value="ffmpeg"), patch(
            "media_optimizer.subprocess.run", side_effect=fake_ffmpeg
        ) as run:
            result = compress_video(b"source-video")

        self.assertTrue(is_optimized_video(result[0]))
        self.assertEqual(result[1:], ("video/mp4", ".mp4"))
        self.assertIn("comment=atharv-portfolio-optimized-v1", run.call_args.args[0])

    def test_admin_upload_compresses_to_supabase_with_generated_key(self):
        client = TestClient(main.app)
        with patch.object(main, "need_admin"), patch.object(
            main, "get_supabase_client", return_value=object()
        ), patch.object(
            main, "compress_image", return_value=(b"optimized-webp", "image/webp", ".webp")
        ), patch.object(
            main.uuid, "uuid4", return_value=Mock(hex="generated-key")
        ), patch.object(
            main, "upload_to_supabase", return_value="https://project.supabase.co/storage/object"
        ) as upload:
            response = client.post(
                "/api/admin/upload",
                files={"file": ("sample.jpg", b"original-image", "image/jpeg")},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"url": "https://project.supabase.co/storage/object"})
        upload.assert_called_once_with(
            b"optimized-webp", "uploads/generated-key.webp", "image/webp"
        )

    def test_admin_upload_compresses_video_to_mp4(self):
        client = TestClient(main.app)
        with patch.object(main, "need_admin"), patch.object(
            main, "get_supabase_client", return_value=object()
        ), patch.object(
            main, "compress_video", return_value=(b"optimized-mp4", "video/mp4", ".mp4")
        ), patch.object(
            main.uuid, "uuid4", return_value=Mock(hex="generated-video-key")
        ), patch.object(
            main, "upload_to_supabase", return_value="https://project.supabase.co/video"
        ) as upload:
            response = client.post(
                "/api/admin/upload",
                files={"file": ("sample.mov", b"original-video", "video/quicktime")},
            )

        self.assertEqual(response.status_code, 200)
        upload.assert_called_once_with(
            b"optimized-mp4", "uploads/generated-video-key.mp4", "video/mp4"
        )

    def test_admin_upload_skips_reencoding_preoptimized_video(self):
        optimized_video = b"mp4-data" + VIDEO_OPTIMIZED_MARKER
        client = TestClient(main.app)
        with patch.object(main, "need_admin"), patch.object(
            main, "get_supabase_client", return_value=object()
        ), patch.object(main, "compress_video") as compressor, patch.object(
            main.uuid, "uuid4", return_value=Mock(hex="already-optimized")
        ), patch.object(
            main, "upload_to_supabase", return_value="https://project.supabase.co/video"
        ) as upload:
            response = client.post(
                "/api/admin/upload",
                files={"file": ("sample.mp4", optimized_video, "video/mp4")},
            )

        self.assertEqual(response.status_code, 200)
        compressor.assert_not_called()
        upload.assert_called_once_with(
            optimized_video, "uploads/already-optimized.mp4", "video/mp4"
        )

    def test_admin_upload_preserves_original_video_type_when_compression_falls_back(self):
        client = TestClient(main.app)
        with patch.object(main, "need_admin"), patch.object(
            main, "get_supabase_client", return_value=object()
        ), patch.object(
            main, "compress_video", side_effect=lambda data: (data, "video/mp4", ".mp4")
        ), patch.object(
            main.uuid, "uuid4", return_value=Mock(hex="original-video-key")
        ), patch.object(
            main, "upload_to_supabase", return_value="https://project.supabase.co/video"
        ) as upload:
            response = client.post(
                "/api/admin/upload",
                files={"file": ("sample.webm", b"original-webm", "video/webm")},
            )

        self.assertEqual(response.status_code, 200)
        upload.assert_called_once_with(
            b"original-webm", "uploads/original-video-key.webm", "video/webm"
        )

    def test_admin_upload_rejects_missing_supabase_configuration(self):
        client = TestClient(main.app)
        with patch.object(main, "need_admin"), patch.object(
            main, "get_supabase_client", return_value=None
        ), patch.object(main, "compress_image") as compressor:
            response = client.post(
                "/api/admin/upload",
                files={"file": ("sample.jpg", b"original-image", "image/jpeg")},
            )

        self.assertEqual(response.status_code, 503)
        compressor.assert_not_called()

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
            main, "MAX_BYTES", 1024
        ), patch.object(main, "SUPABASE_FREE_MAX_FILE_BYTES", 5), patch.object(
            main, "upload_to_supabase"
        ) as upload:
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
