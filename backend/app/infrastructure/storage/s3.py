import asyncio
import logging
import mimetypes
import re
from pathlib import PurePosixPath
from typing import Any, BinaryIO, cast
from uuid import uuid4

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.infrastructure.storage.protocol import StorageError

logger = logging.getLogger(__name__)

_SAFE_EXT_RE = re.compile(r"^\.[a-z0-9]{1,10}$")


def _resolve_extension(
    filename: str | None,
    content_type: str | None,
) -> str:
    if filename:
        suffix = PurePosixPath(filename).suffix.lower()
        if _SAFE_EXT_RE.match(suffix):
            return suffix
    if content_type:
        mime = content_type.split(";", 1)[0].strip().lower()
        guessed = mimetypes.guess_extension(mime)
        if guessed and _SAFE_EXT_RE.match(guessed.lower()):
            return guessed.lower()
    return ""


def _normalize_prefix(prefix: str) -> str:
    parts = [part for part in prefix.strip("/").split("/") if part]
    if not parts or any(part in {".", ".."} for part in parts):
        raise StorageError(
            "Invalid storage key prefix.",
            status_code=400,
            code="invalid_storage_key",
        )
    return "/".join(parts)


def _normalize_key(key: str) -> str:
    cleaned = key.lstrip("/")
    if not cleaned or ".." in PurePosixPath(cleaned).parts:
        raise StorageError(
            "Invalid storage key.",
            status_code=400,
            code="invalid_storage_key",
        )
    return cleaned


def build_storage_key(
    *,
    prefix: str,
    filename: str | None = None,
    content_type: str | None = None,
) -> str:
    """Generate an opaque unique storage key (never preserving original filenames)."""
    clean_prefix = _normalize_prefix(prefix)
    ext = _resolve_extension(filename, content_type)
    return f"{clean_prefix}/{uuid4().hex}{ext}"


class S3StorageService:
    """S3-compatible object storage adapter (e.g. Railway Storage Buckets)."""

    def __init__(
        self,
        *,
        bucket: str,
        endpoint_url: str,
        access_key_id: str,
        secret_access_key: str,
        region_name: str = "auto",
        default_presign_expires_in: int = 900,
    ) -> None:
        self._bucket = bucket
        self._default_presign_expires_in = default_presign_expires_in
        self._client: Any = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name=region_name,
            config=Config(signature_version="s3v4"),
        )

    def generate_key(
        self,
        *,
        prefix: str,
        filename: str | None = None,
        content_type: str | None = None,
    ) -> str:
        return build_storage_key(
            prefix=prefix,
            filename=filename,
            content_type=content_type,
        )

    async def upload(
        self,
        *,
        key: str,
        data: bytes | BinaryIO,
        content_type: str,
    ) -> str:
        clean_key = _normalize_key(key)
        try:
            await asyncio.to_thread(
                self._client.put_object,
                Bucket=self._bucket,
                Key=clean_key,
                Body=data,
                ContentType=content_type,
            )
        except (ClientError, BotoCoreError) as exc:
            logger.exception("S3 upload failed for key=%s", clean_key)
            raise StorageError("Failed to upload object to storage.") from exc
        return clean_key

    async def delete(self, *, key: str) -> None:
        clean_key = _normalize_key(key)
        try:
            await asyncio.to_thread(
                self._client.delete_object,
                Bucket=self._bucket,
                Key=clean_key,
            )
        except (ClientError, BotoCoreError) as exc:
            logger.exception("S3 delete failed for key=%s", clean_key)
            raise StorageError("Failed to delete object from storage.") from exc

    async def replace(
        self,
        *,
        old_key: str | None,
        new_key: str,
        data: bytes | BinaryIO,
        content_type: str,
    ) -> str:
        uploaded_key = await self.upload(
            key=new_key,
            data=data,
            content_type=content_type,
        )
        if old_key and _normalize_key(old_key) != uploaded_key:
            await self.delete(key=old_key)
        return uploaded_key

    async def get_presigned_url(
        self,
        *,
        key: str,
        expires_in: int | None = None,
        download_filename: str | None = None,
    ) -> str:
        clean_key = _normalize_key(key)
        ttl = expires_in if expires_in is not None else self._default_presign_expires_in
        if ttl <= 0:
            raise StorageError(
                "Presigned URL expiration must be positive.",
                status_code=400,
                code="invalid_presign_ttl",
            )

        params: dict[str, str] = {
            "Bucket": self._bucket,
            "Key": clean_key,
        }
        if download_filename:
            safe_name = PurePosixPath(download_filename).name.replace('"', "")
            if safe_name:
                params["ResponseContentDisposition"] = (
                    f'attachment; filename="{safe_name}"'
                )

        try:
            url = self._client.generate_presigned_url(
                "get_object",
                Params=params,
                ExpiresIn=ttl,
            )
        except (ClientError, BotoCoreError) as exc:
            logger.exception("S3 presign failed for key=%s", clean_key)
            raise StorageError("Failed to generate presigned read URL.") from exc
        return cast(str, url)

    def _download_bytes_sync(self, key: str) -> bytes:
        response = self._client.get_object(Bucket=self._bucket, Key=key)
        body = response["Body"]
        return cast(bytes, body.read())

    async def download_bytes(self, *, key: str) -> bytes:
        clean_key = _normalize_key(key)
        try:
            return await asyncio.to_thread(self._download_bytes_sync, clean_key)
        except (ClientError, BotoCoreError) as exc:
            logger.exception("S3 download failed for key=%s", clean_key)
            raise StorageError("Failed to download object from storage.") from exc
