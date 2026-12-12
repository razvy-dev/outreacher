"""N19: synthesize approved localized narration with a rights-cleared voice."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.infrastructure.ai.text_to_audio.types import SpeechConfig, SpeechResult


class VoiceoverRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    script: str = Field(min_length=1, max_length=5000)
    language_code: str = Field(min_length=2, max_length=8)
    approved_script_artifact_id: UUID
    voice_id: str = Field(min_length=1, max_length=128)
    voice_is_generic_and_licensed: bool
    pronunciation_lexicon: dict[str, str] = Field(default_factory=dict, max_length=100)
    model: str = Field(min_length=1, max_length=128)
    stability: float | None = Field(default=None, ge=0, le=1)
    similarity_boost: float | None = Field(default=None, ge=0, le=1)
    style: float | None = Field(default=None, ge=0, le=1)
    speed: float | None = Field(default=None, ge=0.7, le=1.2)


class VoiceoverSynthesisService(Protocol):
    async def synthesize(self, text: str, *, config: SpeechConfig) -> SpeechResult: ...


class VoiceoverAssetWriter(Protocol):
    async def save_voiceover(
        self,
        *,
        audio: bytes,
        content_type: str,
        source_artifact_id: UUID,
        language_code: str,
        provider: str,
        model: str,
        voice_id: str,
        pronunciation_lexicon: dict[str, str],
    ) -> UUID: ...


class VoiceoverResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: str = "succeeded"
    audio_asset_id: UUID
    source_script_artifact_id: UUID
    provider: str
    model: str
    voice_id: str
    language_code: str
    audio_format: str = "mp3"
    characters: int = Field(ge=0)
    pronunciation_lexicon: dict[str, str] = Field(default_factory=dict)
    disclosure_required: bool = True


async def generate_voiceover(
    request: VoiceoverRequest,
    *,
    synthesizer: VoiceoverSynthesisService,
    asset_writer: VoiceoverAssetWriter,
    provider: str = "elevenlabs",
) -> VoiceoverResult:
    """Synthesize narration and persist the bytes as a private media asset.

    The boolean rights attestation must come from an authorized voice
    configuration, not model output. This node never accepts a source speaker
    sample or offers voice cloning.
    """
    if not request.voice_is_generic_and_licensed:
        raise ValueError("Voiceover requires an explicitly licensed generic voice.")

    language_code = (
        request.language_code.strip().lower().replace("_", "-").split("-")[0]
    )
    speech_config = SpeechConfig(
        model=request.model,
        voice=request.voice_id,
        language_code=language_code,
        stability=request.stability,
        similarity_boost=request.similarity_boost,
        style=request.style,
        speed=request.speed,
    )
    spoken_text = request.script
    for source, pronunciation in request.pronunciation_lexicon.items():
        if source:
            spoken_text = spoken_text.replace(source, pronunciation)

    speech = await synthesizer.synthesize(spoken_text, config=speech_config)
    if not speech.ok or not speech.audio:
        detail = (
            speech.error.message if speech.error else "Provider returned empty audio."
        )
        raise RuntimeError(f"Voiceover synthesis failed: {detail}")

    asset_id = await asset_writer.save_voiceover(
        audio=speech.audio,
        content_type="audio/mpeg",
        source_artifact_id=request.approved_script_artifact_id,
        language_code=language_code,
        provider=provider,
        model=request.model,
        voice_id=request.voice_id,
        pronunciation_lexicon=request.pronunciation_lexicon,
    )
    return VoiceoverResult(
        audio_asset_id=asset_id,
        source_script_artifact_id=request.approved_script_artifact_id,
        provider=provider,
        model=request.model,
        voice_id=request.voice_id,
        language_code=language_code,
        characters=speech.characters,
        pronunciation_lexicon=request.pronunciation_lexicon,
    )
