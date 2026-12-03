import os
from functools import lru_cache
from urllib.parse import quote

import boto3
from botocore.config import Config
from supabase import create_client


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


def _r2_settings() -> dict[str, str] | None:
    return _required_values((
        "R2_ACCOUNT_ID",
        "R2_ACCESS_KEY_ID",
        "R2_SECRET_ACCESS_KEY",
        "R2_BUCKET",
        "R2_PUBLIC_BASE_URL",
    ))


def r2_is_configured() -> bool:
    return _r2_settings() is not None


def cloud_storage_is_configured() -> bool:
    supabase_configured = supabase_is_configured()
    r2_configured = r2_is_configured()
    if supabase_configured != r2_configured:
        raise StorageConfigurationError("Configure both Supabase and R2, or leave both unconfigured")
    return supabase_configured


@lru_cache(maxsize=1)
def get_r2_client():
    values = _r2_settings()
    if values is None:
        return None
    return boto3.client(
        "s3",
        endpoint_url=f"https://{values['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
        aws_access_key_id=values["R2_ACCESS_KEY_ID"],
        aws_secret_access_key=values["R2_SECRET_ACCESS_KEY"],
        region_name="auto",
        config=Config(signature_version="s3v4"),
    )


def r2_bucket_name() -> str:
    values = _r2_settings()
    if values is None:
        raise StorageConfigurationError("R2 storage is not configured")
    return values["R2_BUCKET"]


def r2_public_url(key: str) -> str:
    values = _r2_settings()
    if values is None:
        raise StorageConfigurationError("R2 storage is not configured")
    return f"{values['R2_PUBLIC_BASE_URL'].rstrip('/')}/{quote(key, safe='/')}"


def upload_to_r2(file_obj, key: str, content_type: str) -> str:
    client = get_r2_client()
    if client is None:
        raise StorageConfigurationError("R2 storage is not configured")
    client.upload_fileobj(
        file_obj,
        r2_bucket_name(),
        key,
        ExtraArgs={"ContentType": content_type},
    )
    return r2_public_url(key)
