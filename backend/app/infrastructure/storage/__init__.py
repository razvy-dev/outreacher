from functools import lru_cache

from app.core.config import settings
from app.infrastructure.storage.protocol import IStorageService, StorageError
from app.infrastructure.storage.s3 import S3StorageService, build_storage_key


@lru_cache(maxsize=1)
def get_storage_service() -> IStorageService:
    """Return the configured S3 storage service for FastAPI dependencies and workers."""
    if not settings.storage_enabled:
        raise StorageError(
            "Object storage is not configured.",
            status_code=503,
            code="storage_not_configured",
        )
    assert settings.BUCKET is not None
    assert settings.ENDPOINT is not None
    assert settings.ACCESS_KEY_ID is not None
    assert settings.SECRET_ACCESS_KEY is not None

    return S3StorageService(
        bucket=settings.BUCKET,
        endpoint_url=settings.ENDPOINT,
        access_key_id=settings.ACCESS_KEY_ID,
        secret_access_key=settings.SECRET_ACCESS_KEY,
        region_name=settings.REGION or "auto",
        default_presign_expires_in=settings.STORAGE_PRESIGNED_URL_EXPIRE_SECONDS,
    )


__all__ = [
    "IStorageService",
    "S3StorageService",
    "StorageError",
    "build_storage_key",
    "get_storage_service",
]
