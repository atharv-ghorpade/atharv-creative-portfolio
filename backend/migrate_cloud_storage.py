import hashlib
import json
import mimetypes
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from storage import (
    SUPABASE_FREE_MAX_FILE_BYTES,
    StorageConfigurationError,
    get_supabase_client,
    upload_to_supabase,
    supabase_is_configured,
)

BASE = Path(__file__).parent
CONTENT = BASE / "data" / "content.json"
UPLOADS = BASE / "uploads"
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm"}
VIDEO_CRFS = (24, 28, 32, 36)
MAX_VIDEO_DIMENSION = 1920


@contextmanager
def prepare_media(path: Path):
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    if path.suffix.lower() not in VIDEO_EXTENSIONS:
        yield path, path.name, content_type
        return

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise RuntimeError("ffmpeg is required to optimize videos for Supabase Free Storage")

    object_name = f"{path.stem}-{hashlib.sha256(path.name.encode()).hexdigest()[:8]}.mp4"
    with tempfile.TemporaryDirectory(prefix="portfolio-media-") as directory:
        output = Path(directory) / object_name
        optimized = False
        for max_dimension in (MAX_VIDEO_DIMENSION, 1280):
            for crf in VIDEO_CRFS:
                command = [
                    ffmpeg,
                    "-y",
                    "-i",
                    str(path),
                    "-map",
                    "0:v:0",
                    "-map",
                    "0:a?",
                    "-vf",
                    (
                        f"scale='min({max_dimension},iw)':"
                        f"'min({max_dimension},ih)':force_original_aspect_ratio=decrease:"
                        "force_divisible_by=2"
                    ),
                    "-c:v",
                    "libx264",
                    "-preset",
                    "medium",
                    "-crf",
                    str(crf),
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "128k",
                    "-movflags",
                    "+faststart",
                    str(output),
                ]
                subprocess.run(command, check=True, capture_output=True, text=True)
                if output.stat().st_size <= SUPABASE_FREE_MAX_FILE_BYTES:
                    optimized = True
                    break
            if optimized:
                break
        if not optimized:
            raise ValueError(
                f"Could not reduce {path.name} below the Supabase Free per-file limit"
            )
        yield output, object_name, "video/mp4"


def migrate_value(value, uploaded):
    if isinstance(value, dict):
        return {key: migrate_value(item, uploaded) for key, item in value.items()}
    if isinstance(value, list):
        return [migrate_value(item, uploaded) for item in value]
    if not isinstance(value, str) or not value.startswith("/uploads/"):
        return value

    key = value[len("/uploads/"):]
    if not key or Path(key).name != key:
        raise ValueError(f"Unexpected media path in content: {value}")
    if key not in uploaded:
        path = UPLOADS / key
        if not path.is_file():
            raise FileNotFoundError(f"Referenced media file is missing: {path}")
        with prepare_media(path) as (media_path, object_name, content_type):
            with media_path.open("rb") as media_file:
                uploaded[key] = upload_to_supabase(media_file, object_name, content_type)
    return uploaded[key]


def main():
    load_dotenv(BASE / ".env")
    if not supabase_is_configured():
        raise StorageConfigurationError("Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY first")
    if not CONTENT.is_file():
        raise FileNotFoundError(f"Portfolio content file not found: {CONTENT}")

    content = json.loads(CONTENT.read_text(encoding="utf-8"))
    uploaded = {}
    content = migrate_value(content, uploaded)
    payload = {
        "id": "main",
        "payload": content,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    get_supabase_client().table("portfolio_content").upsert(payload).execute()
    print(f"Migrated portfolio content and {len(uploaded)} referenced media objects.")


if __name__ == "__main__":
    main()
