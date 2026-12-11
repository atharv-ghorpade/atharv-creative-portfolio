import os
from functools import lru_cache
from typing import BinaryIO

from supabase import create_client

SUPABASE_MEDIA_BUCKET = "portfolio-media"
SUPABASE_FREE_MAX_FILE_BYTES = 50_000_000


class StorageConfigurationError(RuntimeError):
    pass


def _storage_values() -> dict[str, str] | None:
    url = os.getenv("SUPABASE_URL", "").strip()
    service_key = (
        os.getenv("SUPABASE_SERVICE_KEY", "").strip()
        or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    )
    if not url and not service_key:
        return None
    missing = [
        name
        for name, value in (
            ("SUPABASE_URL", url),
            ("SUPABASE_SERVICE_KEY", service_key),
        )
        if not value
    ]
    if missing:
        raise StorageConfigurationError(f"Missing storage configuration: {', '.join(missing)}")
    return {"SUPABASE_URL": url, "SUPABASE_SERVICE_KEY": service_key}


def get_storage_bucket() -> str:
    return os.getenv("SUPABASE_BUCKET", SUPABASE_MEDIA_BUCKET).strip() or SUPABASE_MEDIA_BUCKET


def supabase_is_configured() -> bool:
    return _storage_values() is not None


@lru_cache(maxsize=1)
def get_supabase_client():
    values = _storage_values()
    if values is None:
        return None
    return create_client(values["SUPABASE_URL"], values["SUPABASE_SERVICE_KEY"])


def upload_to_supabase(file_data: bytes | BinaryIO, key: str, content_type: str) -> str:
    client = get_supabase_client()
    if client is None:
        raise StorageConfigurationError("Supabase storage is not configured")
    bucket = client.storage.from_(get_storage_bucket())
    bucket.upload(
        key,
        file_data,
        file_options={
            "content-type": content_type,
            "cache-control": "31536000",
            "upsert": "false",
        },
    )
    return bucket.get_public_url(key)
