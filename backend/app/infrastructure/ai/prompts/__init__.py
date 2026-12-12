"""Versioned, immutable prompts used by AI workflow services."""

from app.infrastructure.ai.prompts.document import (
    CampaignGenerationPromptService,
    PromptDocument,
)
from app.infrastructure.ai.prompts.loader import FileCampaignGenerationPromptService

__all__ = [
    "CampaignGenerationPromptService",
    "FileCampaignGenerationPromptService",
    "PromptDocument",
]
