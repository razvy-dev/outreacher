import logging
from uuid import UUID

from sqlmodel import Session

from app.core.config import settings
from app.core.database import engine
from app.infrastructure.ai import audio_to_text as stt
from app.infrastructure.storage import get_storage_service
from app.infrastructure.tasks.broker import broker
from app.modules.assets.enums import AssetProcessingStatus
from app.modules.assets.repository import AssetRepository
from app.modules.short.models import Short

logger = logging.getLogger(__name__)


class AssetNotReadyError(Exception):
    """Raised so the broker retries until the bucket upload has finished."""


@broker.task(
    task_name="shorts.transcribe",
    retry_on_error=True,
    max_retries=8,
    delay=5,
)
async def transcribe_short(short_id: str) -> None:
    api_key = settings.ELEVENLABS_API_KEY
    if api_key is None:
        logger.warning("ELEVENLABS_API_KEY is not set; skipping short transcription")
        return

    with Session(engine) as session:
        short = session.get(Short, UUID(short_id))
        if short is None:
            return  # deleted before the worker got to it
        asset = AssetRepository(session).get(short.asset_id)
        if asset is None:
            return
        if asset.processing_status == AssetProcessingStatus.FAILED:
            logger.warning("Asset upload failed; not transcribing short %s", short_id)
            return
        if asset.processing_status != AssetProcessingStatus.READY:
            raise AssetNotReadyError(short_id)
        storage_key = asset.storage_key

    audio = await get_storage_service().download_bytes(key=storage_key)
    client = stt.build_client("elevenlabs", api_key.get_secret_value())
    try:
        result = await client.transcribe(
            audio,
            config=stt.TranscriptionConfig(
                model=settings.ELEVENLABS_STT_MODEL,
                max_bytes=settings.ASSET_MAX_UPLOAD_BYTES,
            ),
        )
    finally:
        await client.aclose()

    if not result.ok:
        logger.warning("Transcription failed for short %s: %s", short_id, result.error)
        return

    with Session(engine) as session:
        short = session.get(Short, UUID(short_id))
        if short is None:
            return
        short.transcript = result.text
        session.add(short)
        session.commit()


async def enqueue_short_transcription(*, short_id: str) -> None:
    await transcribe_short.kiq(short_id)
