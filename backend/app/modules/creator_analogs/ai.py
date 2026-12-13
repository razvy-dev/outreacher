"""Versioned-prompt LLM calls for the creator analogs feature.

Inputs are always passed as JSON and labelled untrusted in the prompts. Outputs
are lenient models; every claim is verified in ``verification.py`` afterwards.
"""

import json
from typing import Any

from pydantic import BaseModel

from app.core.config import settings
from app.core.exceptions import AppError
from app.infrastructure.ai.messages import ChatConfig, Message, build_client
from app.infrastructure.ai.prompts.document import PromptDocument
from app.infrastructure.ai.prompts.loader import FileCampaignGenerationPromptService
from app.modules.creator_analogs.constants import (
    PROMPT_DRAFT_OUTREACH,
    PROMPT_EXTRACT_CANDIDATES,
    PROMPT_PROPOSE_ROLE,
)
from app.modules.creator_analogs.llm_contracts import (
    CandidateExtractionOut,
    OutreachDraftsOut,
    SourceRoleProposalOut,
)
from app.modules.creator_analogs.materials import Material
from app.modules.creator_analogs.schemas import (
    EvidenceItem,
    SourceCreatorRolePayload,
)
from app.modules.creator_analogs.verification import PublicCitation

Usage = dict[str, int]


class CreatorAnalogsAI:
    def __init__(self) -> None:
        self._prompts = FileCampaignGenerationPromptService()

    async def _run[T: BaseModel](
        self,
        prompt_ref: tuple[str, str],
        payload: dict[str, Any],
        response_model: type[T],
    ) -> tuple[T, PromptDocument, Usage]:
        prompt = self._prompts.load(*prompt_ref)
        api_key = {
            "openai": settings.OPENAI_API_KEY,
            "anthropic": settings.ANTHROPIC_API_KEY,
            "gemini": settings.GEMINI_API_KEY,
        }.get(settings.AI_PROVIDER)
        if api_key is None or not api_key.get_secret_value():
            raise AppError(
                503,
                "chat_provider_not_configured",
                "The analysis model is not configured.",
            )
        client = build_client(settings.AI_PROVIDER, api_key.get_secret_value())
        try:
            response = await client.chat(
                [Message(role="user", content=json.dumps(payload, ensure_ascii=False))],
                system=prompt.content,
                config=ChatConfig(
                    model=settings.AI_MODEL,
                    temperature=0.1,
                    max_tokens=8000,
                    timeout_s=120,
                    max_retries=0,
                    max_json_retries=1,
                ),
                response_model=response_model,
            )
        finally:
            await client.aclose()
        if response.error is not None or not isinstance(response.parsed, dict):
            raise AppError(
                502,
                "creator_analysis_failed",
                "The analysis model did not return a valid result.",
            )
        try:
            parsed = response_model.model_validate(response.parsed)
        except ValueError:
            raise AppError(
                502,
                "creator_analysis_failed",
                "The analysis model did not return a valid result.",
            ) from None
        usage = {
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
        }
        return parsed, prompt, usage

    async def propose_source_role(
        self,
        materials: list[Material],
        public_evidence: list[PublicCitation],
        source_country: str,
    ) -> tuple[SourceRoleProposalOut, PromptDocument, Usage]:
        payload = {
            "materials": [
                {
                    "material_id": m.material_id,
                    "kind": m.kind,
                    "label": m.label,
                    "text": m.text,
                    "citable_for_identity": m.citable_for_identity,
                }
                for m in materials
            ],
            "public_evidence": [
                {
                    "citation_id": c.citation_id,
                    "url": c.url,
                    "title": c.title,
                    "excerpt": c.excerpt,
                }
                for c in public_evidence
            ],
            "source_country": source_country,
        }
        return await self._run(PROMPT_PROPOSE_ROLE, payload, SourceRoleProposalOut)

    async def extract_candidates(
        self,
        role: SourceCreatorRolePayload,
        country_code: str,
        country_name: str,
        evidence: list[tuple[EvidenceItem, str]],
    ) -> tuple[CandidateExtractionOut, PromptDocument, Usage]:
        payload = {
            "source_role": role.model_dump(
                mode="json",
                include={
                    "creator_name",
                    "category",
                    "campaign_role",
                    "public_role",
                    "genre_or_topic",
                    "audience",
                    "style",
                },
            ),
            "target_country": {"code": country_code, "name": country_name},
            "evidence": [
                {
                    "evidence_id": item.evidence_id,
                    "url": item.url,
                    "title": item.title,
                    "excerpt": item.excerpt,
                    "searched_category": category,
                }
                for item, category in evidence
            ],
        }
        return await self._run(
            PROMPT_EXTRACT_CANDIDATES, payload, CandidateExtractionOut
        )

    async def draft_outreach(
        self,
        source_role: dict[str, Any],
        candidates: list[dict[str, Any]],
        language: str,
        deliverables: str | None,
        usage_terms: str | None,
    ) -> tuple[OutreachDraftsOut, PromptDocument, Usage]:
        payload = {
            "language": language,
            "source_role": source_role,
            "candidates": candidates,
            "requested_deliverables": deliverables,
            "usage_rights_terms": usage_terms,
        }
        return await self._run(PROMPT_DRAFT_OUTREACH, payload, OutreachDraftsOut)
