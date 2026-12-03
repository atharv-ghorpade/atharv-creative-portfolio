import json
import mimetypes
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from storage import (
    StorageConfigurationError,
    get_r2_client,
    get_supabase_client,
    r2_bucket_name,
    r2_is_configured,
    r2_public_url,
    supabase_is_configured,
)

BASE = Path(__file__).parent
CONTENT = BASE / "data" / "content.json"
UPLOADS = BASE / "uploads"


def migrate_value(value, client, bucket, uploaded):
    if isinstance(value, dict):
        return {key: migrate_value(item, client, bucket, uploaded) for key, item in value.items()}
    if isinstance(value, list):
        return [migrate_value(item, client, bucket, uploaded) for item in value]
    if not isinstance(value, str) or not value.startswith("/uploads/"):
        return value

    key = value[len("/uploads/"):]
    if not key or Path(key).name != key:
        raise ValueError(f"Unexpected media path in content: {value}")
    if key not in uploaded:
        path = UPLOADS / key
        if not path.is_file():
            raise FileNotFoundError(f"Referenced media file is missing: {path}")
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        client.upload_file(str(path), bucket, key, ExtraArgs={"ContentType": content_type})
        uploaded[key] = r2_public_url(key)
    return uploaded[key]


def main():
    load_dotenv(BASE / ".env")
    if not supabase_is_configured():
        raise StorageConfigurationError("Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY first")
    if not r2_is_configured():
        raise StorageConfigurationError("Set all R2_* settings first")
    if not CONTENT.is_file():
        raise FileNotFoundError(f"Portfolio content file not found: {CONTENT}")

    content = json.loads(CONTENT.read_text(encoding="utf-8"))
    uploaded = {}
    content = migrate_value(content, get_r2_client(), r2_bucket_name(), uploaded)
    payload = {
        "id": "main",
        "payload": content,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    get_supabase_client().table("portfolio_content").upsert(payload).execute()
    print(f"Migrated portfolio content and {len(uploaded)} referenced media objects.")


if __name__ == "__main__":
    main()
