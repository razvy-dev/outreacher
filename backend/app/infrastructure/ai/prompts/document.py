"""Shared, typed contract for an immutable versioned prompt."""

from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field


class PromptDocument(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    prompt_id: str = Field(min_length=1, max_length=128)
    version: str = Field(min_length=1, max_length=16)
    content: str = Field(min_length=1, max_length=100_000)
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class CampaignGenerationPromptService(Protocol):
    def load(self, prompt_id: str, version: str) -> PromptDocument: ...
