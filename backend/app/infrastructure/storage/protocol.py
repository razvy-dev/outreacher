from typing import BinaryIO, Protocol

from app.core.exceptions import AppError


class StorageError(AppError):
    """Raised when an object storage operation fails or storage is unconfigured."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 502,
        code: str = "storage_error",
    ) -> None:
        super().__init__(status_code=status_code, code=code, message=message)


class IStorageService(Protocol):
    """Technical contract for private object storage operations."""

    def generate_key(
        self,
        *,
        prefix: str,
        filename: str | None = None,
        content_type: str | None = None,
    ) -> str:
        """Build a unique, opaque storage key under the given prefix."""
        ...

    async def upload(
        self,
        *,
        key: str,
        data: bytes | BinaryIO,
        content_type: str,
    ) -> str:
        """Upload object bytes or stream to storage and return the stored key."""
        ...

    async def delete(self, *, key: str) -> None:
        """Delete an object by key. Must be idempotent when the key is absent."""
        ...

    async def replace(
        self,
        *,
        old_key: str | None,
        new_key: str,
        data: bytes | BinaryIO,
        content_type: str,
    ) -> str:
        """Upload a new object first, then delete the old object if different."""
        ...

    async def get_presigned_url(
        self,
        *,
        key: str,
        expires_in: int | None = None,
        download_filename: str | None = None,
    ) -> str:
        """Generate a temporary signed read URL for a private object."""
        ...

    async def download_bytes(self, *, key: str) -> bytes:
        """Download object contents as bytes for internal processing."""
        ...
