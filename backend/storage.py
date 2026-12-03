import os
from functools import lru_cache

from supabase import create_client

SUPABASE_MEDIA_BUCKET = "portfolio-media"
SUPABASE_FREE_MAX_FILE_BYTES = 49_000_000


class StorageConfigurationError(RuntimeError):
    pass


def _required_values(names: tuple[str, ...]) -> dict[str, str] | None:
    values = {name: os.getenv(name, "").strip() for name in names}
    if not any(values.values()):
        return None
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise StorageConfigurationError(f"Missing storage configuration: {', '.join(missing)}")
    return values


def supabase_is_configured() -> bool:
    return _required_values(("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY")) is not None


@lru_cache(maxsize=1)
def get_supabase_client():
    values = _required_values(("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY"))
    if values is None:
        return None
    return create_client(values["SUPABASE_URL"], values["SUPABASE_SERVICE_ROLE_KEY"])


def upload_to_supabase(file_obj, key: str, content_type: str) -> str:
    client = get_supabase_client()
    if client is None:
        raise StorageConfigurationError("Supabase storage is not configured")
    bucket = client.storage.from_(SUPABASE_MEDIA_BUCKET)
    bucket.upload(
        key,
        file_obj,
        {"content-type": content_type, "upsert": "true"},
    )
    return bucket.get_public_url(key)
