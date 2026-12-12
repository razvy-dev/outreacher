"""Resolve the multimodal media-analysis service from per-run graph deps."""

from __future__ import annotations

from app.core.config import settings
from app.infrastructure.ai.messages.fallback import configured_fallback_models
from app.infrastructure.workflows.campaign_generation.media_analysis.gemini_media_service import (
    GeminiMediaAnalysisService,
)
from app.infrastructure.workflows.campaign_generation.runtime import (
    CampaignGraphDeps,
)

# Used when the run's text provider is not Gemini but a Gemini key exists.
DEFAULT_GEMINI_MEDIA_MODEL = "gemini-3.5-flash"


def media_model_for(deps: CampaignGraphDeps) -> str:  # noqa: ARG001 - stable signature
    return settings.GEMINI_MEDIA_MODEL or DEFAULT_GEMINI_MEDIA_MODEL


def build_media_service(deps: CampaignGraphDeps) -> GeminiMediaAnalysisService | None:
    """Return None when no Gemini key is configured (node persists ``unavailable``)."""
    if not deps.gemini_api_key:
        return None
    model = media_model_for(deps)
    return GeminiMediaAnalysisService(
        api_key=deps.gemini_api_key,
        model=model,
        fallback_models=configured_fallback_models(
            model, settings.GEMINI_MEDIA_MODEL_FALLBACKS
        )[1:],
    )
