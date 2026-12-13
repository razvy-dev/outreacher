"""N19 graph node: licensed generic TTS voiceover through Alex's rights gate."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

from app.core.config import settings
from app.infrastructure.ai.text_to_audio import (
    SpeechConfig,
    SpeechResult,
    TextToAudioClient,
)
from app.infrastructure.ai.text_to_audio import build_client as build_tts_client
from app.infrastructure.ai.text_to_audio.providers.openai import OPENAI_VOICES
from app.infrastructure.generate_video.probe import probe_media
from app.infrastructure.workflows.campaign_generation.media_render.common import (
    GraphNode,
    NodeResult,
    NodeUnavailable,
    run_media_node,
    store_private_asset,
)
from app.infrastructure.workflows.campaign_generation.nodes.generate_voiceover import (
    VoiceoverRequest,
    generate_voiceover,
)
from app.infrastructure.workflows.campaign_generation.render_gates import (
    audio_plan,
    voice_mode,
    voiceover_script,
    voiceover_skip_reason,
)
from app.infrastructure.workflows.campaign_generation.runtime import (
    CampaignGraphDeps,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)
from app.modules.assets.enums import AssetKind

NODE_ID = "N19"
AI_VOICE_DISCLOSURE = (
    "AI-generated synthetic voice (generic stock voice, not a recording or clone "
    "of any real person)."
)


class _RecordingSynthesizer:
    """Wraps the TTS client so the node can classify provider failures."""

    def __init__(self, client: TextToAudioClient) -> None:
        self._client = client
        self.error_kind: str | None = None

    async def synthesize(self, text: str, *, config: SpeechConfig) -> SpeechResult:
        result = await self._client.synthesize(text, config=config)
        self.error_kind = result.error.kind if result.error else None
        return result


class _VoiceoverAssetWriter:
    def __init__(self, deps: CampaignGraphDeps, organization_id: UUID) -> None:
        self._deps = deps
        self._organization_id = organization_id
        self.asset_ref: dict[str, Any] | None = None
        self.duration_ms: int | None = None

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
    ) -> UUID:
        asset = await store_private_asset(
            deps=self._deps,
            organization_id=self._organization_id,
            data=audio,
            mime=content_type,
            # No AUDIO asset kind exists yet; MUSIC is the closest audio kind.
            kind=AssetKind.MUSIC,
            origin=(
                f"Generated voiceover ({provider}/{model}, voice {voice_id}, "
                f"{language_code}) for script artifact {source_artifact_id}"
            ),
            filename="voiceover.mp3",
        )
        self.duration_ms = await self._probe_duration(audio)
        self.asset_ref = {
            "asset_id": str(asset.id),
            "checksum": asset.checksum,
            "mime": content_type,
        }
        return asset.id

    async def _probe_duration(self, audio: bytes) -> int | None:
        try:
            with tempfile.TemporaryDirectory(dir=self._deps.work_dir) as tmp:
                path = Path(tmp) / "voiceover.mp3"
                path.write_bytes(audio)
                return (await probe_media(path, timeout_s=30)).duration_ms
        except Exception:
            return None


def _script_artifact_id(state: CampaignGenerationState) -> UUID | None:
    """Artifact that carries the script: N14 (where the gate reads it), else N18."""
    artifact_ids = state.get("workflow_artifact_ids", {})
    for node_id in ("N14", "N18"):
        if node_id in artifact_ids:
            return artifact_ids[node_id]
    return None


def _skipped_payload(state: CampaignGenerationState) -> dict[str, Any]:
    """C7 payload: the source audio is kept, no TTS provider was touched."""
    reason = audio_plan(state).get("reason")
    return {
        "status": "skipped",
        "audio_action": "keep_source_audio",
        "reason": voiceover_skip_reason(state),
        "message": reason if isinstance(reason, str) and reason.strip() else None,
    }


@dataclass(frozen=True)
class _ProviderSetup:
    provider: str
    api_key: str | None
    model: str
    voice_id: str
    generic_and_licensed: bool


def _provider_setup(provider: str, language: str) -> _ProviderSetup:
    """Keys, model and a generic stock voice for one TTS provider (never a clone)."""
    if provider == "openai":
        key = settings.OPENAI_API_KEY
        voice = settings.OPENAI_TTS_VOICE
        return _ProviderSetup(
            provider,
            key.get_secret_value() if key else None,
            settings.OPENAI_TTS_MODEL,
            voice,
            voice in OPENAI_VOICES,
        )
    key = settings.ELEVENLABS_API_KEY
    return _ProviderSetup(
        provider,
        key.get_secret_value() if key else None,
        settings.ELEVENLABS_TTS_MODEL,
        settings.ELEVENLABS_VOICES.get(language) or settings.ELEVENLABS_VOICE_ID,
        # Configured ElevenLabs voices are stock/library voices, never source clones.
        True,
    )


def _provider_chain() -> list[str]:
    chain: list[str] = [settings.TTS_PROVIDER]
    fallback = settings.TTS_FALLBACK_PROVIDER
    if fallback and fallback not in chain:
        chain.append(fallback)
    return chain


def build_generate_voiceover_graph_node(deps: CampaignGraphDeps) -> GraphNode:
    async def generate_voiceover_node(
        state: CampaignGenerationState,
    ) -> dict[str, Any]:
        async def body() -> NodeResult:
            # D6: gate first, before any provider setting is read or client built.
            if voice_mode(state) == "none":
                return NodeResult(payload=_skipped_payload(state))
            chain = _provider_chain()
            unavailable_extra = {
                "audio_action": "keep_source_audio",
                "provider": chain[0],
                "model": _provider_setup(chain[0], "").model,
            }
            generation_input = state.get("generation_input")
            if generation_input is None:
                raise NodeUnavailable(
                    "generation_input_missing",
                    "No generation input.",
                    **unavailable_extra,
                )
            language = generation_input.target_language_code
            if not language:
                raise NodeUnavailable(
                    "target_language_unknown",
                    "Target language is unknown; cannot pick a voice.",
                    **unavailable_extra,
                )
            text = voiceover_script(state)
            script_artifact_id = _script_artifact_id(state)
            if text is None or script_artifact_id is None:
                raise NodeUnavailable(
                    "no_approved_script",
                    "No approved localized voiceover script is available.",
                    **unavailable_extra,
                )
            writer = _VoiceoverAssetWriter(deps, generation_input.organization_id)
            attempts: list[dict[str, Any]] = []
            result = None
            used: _ProviderSetup | None = None
            for name in chain:
                setup = _provider_setup(name, language)
                if not setup.api_key:
                    attempts.append({"provider": name, "error": "not_configured"})
                    continue
                if not setup.generic_and_licensed:
                    attempts.append({"provider": name, "error": "voice_not_generic"})
                    continue
                request = VoiceoverRequest(
                    script=text[:5000],
                    language_code=language,
                    approved_script_artifact_id=script_artifact_id,
                    voice_id=setup.voice_id,
                    voice_is_generic_and_licensed=setup.generic_and_licensed,
                    model=setup.model,
                )
                client = build_tts_client(name, setup.api_key)
                synthesizer = _RecordingSynthesizer(client)
                try:
                    result = await generate_voiceover(
                        request,
                        synthesizer=synthesizer,
                        asset_writer=writer,
                        provider=name,
                    )
                    used = setup
                    attempts.append({"provider": name, "error": None})
                    break
                except RuntimeError:
                    attempts.append(
                        {"provider": name, "error": synthesizer.error_kind or "unknown"}
                    )
                finally:
                    await client.aclose()
            if result is None or used is None:
                errors = [a["error"] for a in attempts]
                if all(e in {"not_configured", "voice_not_generic"} for e in errors):
                    reason = "tts_not_configured"
                    message = (
                        "No licensed text-to-speech provider is configured. "
                        "Direct-address speech stays in the source language; "
                        "reviewer decision needed."
                    )
                elif "auth" in errors:
                    reason = "tts_provider_unauthorized"
                    message = f"Voiceover synthesis failed (attempts: {errors})."
                else:
                    reason = "tts_provider_failed"
                    message = f"Voiceover synthesis failed (attempts: {errors})."
                raise NodeUnavailable(
                    reason, message, attempts=attempts, **unavailable_extra
                )
            assert writer.asset_ref is not None
            return NodeResult(
                payload={
                    "status": "succeeded",
                    "audio_action": "mix_approved",
                    "audio": writer.asset_ref,
                    "voiceover": result.model_dump(mode="json"),
                    "voiceover_duration_ms": writer.duration_ms,
                    "provider": used.provider,
                    "model": used.model,
                    "voice_id": used.voice_id,
                    "language_code": language,
                    "fallback_used": used.provider != chain[0],
                    "primary_provider": chain[0],
                    "attempts": attempts,
                    "generic_licensed_voice": True,
                    "ai_generated_voice": True,
                    "ai_voice_disclosure": AI_VOICE_DISCLOSURE,
                },
                assets=[writer.asset_ref],
                provider=used.provider,
                model_version=used.model,
            )

        return await run_media_node(
            deps=deps,
            state=state,
            node_id=NODE_ID,
            input_node_ids=("N03", "N14", "N18", "N15"),
            body=body,
        )

    return generate_voiceover_node
