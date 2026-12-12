"""N14 service: approved strategy -> validated target-language copy + legacy drafts.

Shared with N18, which calls :func:`generate_localized_copy` once more with the
N17 issues as ``previous_issues``.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from app.infrastructure.workflows.campaign_generation.creative.inputs import (
    ApprovedStrategy,
)
from app.infrastructure.workflows.campaign_generation.creative.llm import (
    CreativeLLM,
    CreativeProviderError,
    LocalizedCopyResponse,
    VoiceoverShorteningResponse,
)
from app.infrastructure.workflows.campaign_generation.creative.support import fit_text
from app.infrastructure.workflows.campaign_generation.creative.timing import (
    VoiceoverBudget,
    cut_to_budget,
    estimate_speech_ms,
    word_count,
)
from app.infrastructure.workflows.campaign_generation.nodes.draft_localized_copy import (
    ApprovedCopyContext,
    CopyValidationError,
    CopyValidationIssue,
    LocalizedCopyDraft,
    ValidatedLocalizedCopy,
    draft_localized_copy,
)
from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
    CountryShortInput,
    LocalizedCampaignDraft,
    LocalizedShortDraft,
)

_TASK = (
    "Follow the Task section of the system prompt. Target language: {language_name} "
    "(code {language_code})."
)
_SHORTEN_TASK = (
    "Follow the Voiceover shortening mode section of the system prompt. Target "
    "language: {language_name} (code {language_code})."
)


@dataclass(frozen=True)
class CopyGeneration:
    status: str
    validated: ValidatedLocalizedCopy
    response: LocalizedCopyResponse
    legacy_campaign_draft: LocalizedCampaignDraft
    legacy_short_draft: LocalizedShortDraft | None
    warnings: list[str]
    voiceover_check: dict[str, Any] | None = None


def build_copy_context(
    strategy: ApprovedStrategy,
    *,
    language_code: str,
    allowed_evidence_ids: list[str],
) -> ApprovedCopyContext:
    result = strategy.result
    return ApprovedCopyContext(
        strategy_artifact_id=strategy.artifact_id,
        strategy_hash=strategy.payload_hash,
        target_language_code=language_code,
        # The snapshot carries no structured approved-claim ids yet; N12 proof
        # statements are passed as context but cannot be cited as claim ids.
        approved_claim_ids=[],
        mandatory_disclaimers=[],
        prohibited_content=[],
        approved_offer=result.approved_offer_cta[:2000],
        brand_constraints=result.brand_constraints[:50],
        evidence_ids=allowed_evidence_ids[:100],
    )


class LLMCopyDrafter:
    """Implements Alex's ``CopyDraftingService``; keeps the extra video fields."""

    def __init__(
        self, llm: CreativeLLM, *, language_name: str, extra_context: dict[str, Any]
    ) -> None:
        self.llm = llm
        self.language_name = language_name
        self.extra_context = extra_context
        self.last_response: LocalizedCopyResponse | None = None
        self.dropped_references: list[str] = []

    async def draft_localized_copy(
        self,
        context: ApprovedCopyContext,
        *,
        previous_issues: list[str] | None = None,
    ) -> LocalizedCopyDraft:
        payload = {
            **self.extra_context,
            "approved_offer": context.approved_offer,
            "approved_claim_ids": context.approved_claim_ids,
            "mandatory_disclaimers": context.mandatory_disclaimers,
            "prohibited_content": context.prohibited_content,
            "brand_constraints": context.brand_constraints,
            "allowed_evidence_ids": context.evidence_ids,
        }
        task = _TASK.format(
            language_name=self.language_name, language_code=context.target_language_code
        )
        if previous_issues:
            payload["revision_issues_to_fix"] = previous_issues[:40]
        response = await self.llm.generate(
            task=task, context=payload, response_model=LocalizedCopyResponse
        )
        self.last_response = response
        allowed_evidence = set(context.evidence_ids)
        allowed_claims = set(context.approved_claim_ids)
        evidence_ids = [
            item for item in response.evidence_ids if item in allowed_evidence
        ]
        claim_ids = [item for item in response.claim_refs if item in allowed_claims]
        dropped = sorted(
            {*response.evidence_ids, *response.claim_refs} - {*evidence_ids, *claim_ids}
        )
        self.dropped_references = dropped
        warnings = list(response.warnings)
        if dropped:
            warnings.append(
                "Dropped references outside the approved context: "
                + ", ".join(dropped[:10])
            )
        return LocalizedCopyDraft(
            target_language_code=context.target_language_code,
            headline=response.headline,
            body=response.primary_text,
            call_to_action=response.call_to_action,
            rationale=response.rationale,
            approved_claim_ids=claim_ids,
            disclaimer_texts=response.disclaimer_texts,
            evidence_ids=evidence_ids,
            warnings=warnings[:100],
        )


def build_copy_extra_context(
    generation_input: CountryGenerationInput,
    strategy: ApprovedStrategy,
    *,
    source_analysis: dict[str, Any],
    short: CountryShortInput | None,
    source_speech: list[dict[str, Any]],
    source_on_screen: list[dict[str, Any]],
    previous_draft: dict[str, Any] | None = None,
    voiceover_budget: VoiceoverBudget | None = None,
) -> dict[str, Any]:
    result = strategy.result
    context: dict[str, Any] = {
        "target_country": generation_input.target_country_name,
        "target_country_code": generation_input.target_country_code,
        "source_country": generation_input.source_country_name,
        "source_language": generation_input.source_language_name,
        "objective": generation_input.objective,
        "product_context": generation_input.product_context[:30],
        "source_copy": generation_input.original_text[:6000],
        "approved_strategy": {
            "audience": result.audience,
            "positioning": result.positioning,
            "hook": result.hook,
            "problem": result.problem,
            "benefit": result.benefit,
            "proof": result.proof,
            "objections": result.objections,
            "approved_offer_cta": result.approved_offer_cta,
            "scene_instructions": result.scene_instructions,
            "material_change_rationale": result.material_change_rationale,
            "unresolved_claims_do_not_assert": result.unresolved_claims,
            "evidence_mode": "conservative" if strategy.conservative else "standard",
        },
        "source_strategy_analysis": source_analysis,
        "field_limits": {
            "headline": 350,
            "primary_text": 3000,
            "call_to_action": 350,
            "on_screen_hook": 120,
            "caption_line": 120,
            "short_title": 255,
            "voiceover_text": 4000,
        },
    }
    if short is not None:
        context["source_video"] = {
            "name": short.name,
            "transcript": [
                {"text": s["text"], "start_ms": s["start_ms"], "end_ms": s["end_ms"]}
                for s in source_speech[:80]
            ]
            or short.transcript,
            "on_screen_text_to_replace": [
                {"text": s["text"], "start_ms": s["start_ms"], "end_ms": s["end_ms"]}
                for s in source_on_screen[:40]
            ],
        }
        if voiceover_budget is not None:
            context["voiceover_budget"] = voiceover_budget.prompt_context()
            context["field_limits"]["voiceover_text"] = voiceover_budget.max_characters
    if previous_draft:
        context["previous_draft"] = previous_draft
    return context


async def fit_voiceover(
    llm: CreativeLLM,
    text: str,
    *,
    budget: VoiceoverBudget,
    language_code: str,
    language_name: str,
) -> tuple[str, dict[str, Any]]:
    """Keep the voiceover within its duration budget.

    Estimate the spoken duration; when over budget make one bounded shortening
    call, then cut at a sentence boundary if it is still too long.
    """
    initial_ms = estimate_speech_ms(text, language_code)
    report: dict[str, Any] = {
        **budget.as_dict(),
        "language_code": language_code,
        "initial_estimated_ms": initial_ms,
        "initial_word_count": word_count(text),
        "action": "within_budget",
    }
    final = text
    if initial_ms > budget.budget_ms:
        report["action"] = "llm_shortened"
        try:
            shortened = await llm.generate(
                task=_SHORTEN_TASK.format(
                    language_name=language_name, language_code=language_code
                ),
                context={
                    "shorten_voiceover": {
                        "voiceover_text": text,
                        "max_words": budget.max_words,
                        "max_characters": budget.max_characters,
                        "target_duration_ms": budget.target_duration_ms,
                    }
                },
                response_model=VoiceoverShorteningResponse,
                max_tokens=4_000,
            )
            final = " ".join(shortened.voiceover_text.split())
        except CreativeProviderError as exc:
            report["shortening_error"] = exc.code
        if estimate_speech_ms(final, language_code) > budget.budget_ms:
            final = cut_to_budget(final, budget, language_code) or cut_to_budget(
                text, budget, language_code
            )
            report["action"] = (
                "llm_shortened_then_sentence_cut"
                if "shortening_error" not in report
                else "sentence_cut"
            )
    report["estimated_ms"] = estimate_speech_ms(final, language_code)
    report["word_count"] = word_count(final)
    report["character_count"] = len(final)
    report["within_budget"] = report["estimated_ms"] <= budget.budget_ms
    return final, report


async def generate_localized_copy(
    llm: CreativeLLM,
    *,
    copy_context: ApprovedCopyContext,
    language_name: str,
    extra_context: dict[str, Any],
    short: CountryShortInput | None,
    previous_issues: list[str] | None = None,
    voiceover_budget: VoiceoverBudget | None = None,
) -> CopyGeneration:
    drafter = LLMCopyDrafter(
        llm, language_name=language_name, extra_context=extra_context
    )
    try:
        validated = await draft_localized_copy(
            copy_context, drafter=drafter, previous_issues=previous_issues
        )
    except CopyValidationError as exc:
        validated = exc.result
    response = drafter.last_response
    if response is None:  # pragma: no cover - drafter always sets it before returning
        raise RuntimeError("Copy drafter returned no response.")
    mixed = mixed_script_words(
        [validated.draft.headline, validated.draft.body, validated.draft.call_to_action]
        + [response.on_screen_hook, *response.caption_lines]
    )
    if mixed:
        validated = validated.model_copy(
            update={
                "issues": [
                    *validated.issues,
                    CopyValidationIssue(
                        code="mixed_script_word",
                        severity="warning",
                        message="Words mix alphabets (likely corrupted text): "
                        + ", ".join(mixed[:10]),
                    ),
                ],
                "status": "review_required"
                if validated.status == "valid"
                else validated.status,
            }
        )
    draft = validated.draft
    warnings = [*draft.warnings]
    legacy_campaign = LocalizedCampaignDraft(
        language_name=fit_text(language_name, 100),
        language_code=copy_context.target_language_code,
        headline=fit_text(draft.headline, 350),
        body=draft.body[:3000],
        call_to_action=fit_text(draft.call_to_action, 350),
        rationale=fit_text(draft.rationale, 2000),
    )
    legacy_short = None
    voiceover_check: dict[str, Any] | None = None
    if short is not None:
        voiceover = response.voiceover_text[:4000]
        if voiceover_budget is not None:
            voiceover, voiceover_check = await fit_voiceover(
                llm,
                voiceover,
                budget=voiceover_budget,
                language_code=copy_context.target_language_code,
                language_name=language_name,
            )
            if voiceover_check["action"] != "within_budget":
                warnings.append(
                    "Voiceover shortened to fit the video "
                    f"({voiceover_check['initial_estimated_ms']} ms -> "
                    f"{voiceover_check['estimated_ms']} ms estimated, budget "
                    f"{voiceover_budget.budget_ms} ms)."
                )
        legacy_short = LocalizedShortDraft(
            localized_name=fit_text(response.short_title, 255),
            voiceover_text=voiceover,
            rationale=fit_text(draft.rationale, 2000),
        )
    return CopyGeneration(
        status=validated.status,
        validated=validated,
        response=response,
        legacy_campaign_draft=legacy_campaign,
        legacy_short_draft=legacy_short,
        warnings=warnings,
        voiceover_check=voiceover_check,
    )


def _script(char: str) -> str:
    name = unicodedata.name(char, "")
    return name.split(" ", 1)[0] if name else ""


def mixed_script_words(texts: list[str]) -> list[str]:
    """Words whose letters come from more than one alphabet (e.g. Cyrillic + Hebrew)."""
    found: list[str] = []
    for text in texts:
        for word in re.findall(r"\w+", text):
            scripts = {_script(c) for c in word if c.isalpha()}
            if len(scripts) > 1 and word not in found:
                found.append(word)
    return found


def missing_offer_numbers(
    approved_offer: str, revised: dict[str, Any], original: dict[str, Any]
) -> list[str]:
    """Multi-digit offer numbers (price, date) the original copy kept but the revision dropped."""

    def numbers(copy: dict[str, Any]) -> set[str]:
        text = " ".join(
            str(copy.get(key) or "")
            for key in ("headline", "primary_text", "call_to_action")
        )
        return set(re.findall(r"\d{2,}", text))

    kept, revised_numbers = numbers(original), numbers(revised)
    return [
        n
        for n in dict.fromkeys(re.findall(r"\d{2,}", approved_offer))
        if n in kept and n not in revised_numbers
    ]


def copy_payload(
    generation: CopyGeneration,
    *,
    strategy: ApprovedStrategy,
    language_name: str,
    revision: int,
    previous_copy_artifact_id: UUID | None = None,
) -> dict[str, Any]:
    response = generation.response
    return {
        "status": generation.status,
        "revision": revision,
        "previous_copy_artifact_id": str(previous_copy_artifact_id)
        if previous_copy_artifact_id
        else None,
        "strategy_id": str(strategy.artifact_id),
        "strategy_hash": strategy.payload_hash,
        "strategy_mode": "conservative" if strategy.conservative else "standard",
        "target_language_code": generation.validated.draft.target_language_code,
        "target_language_name": language_name,
        "copy": generation.validated.draft.model_dump(mode="json"),
        "headline": generation.validated.draft.headline,
        "primary_text": generation.validated.draft.body,
        "call_to_action": generation.validated.draft.call_to_action,
        "on_screen_hook": response.on_screen_hook,
        "caption_lines": list(response.caption_lines),
        # Top-level script key read by the N19 voiceover node.
        "voiceover_text": (
            generation.legacy_short_draft.voiceover_text
            if generation.legacy_short_draft
            else None
        ),
        # Duration budget + estimated speech duration of voiceover_text (N19/N20).
        "voiceover_budget": generation.voiceover_check,
        "voiceover_estimated_ms": (
            generation.voiceover_check["estimated_ms"]
            if generation.voiceover_check
            else None
        ),
        "rationale": generation.validated.draft.rationale,
        "claim_refs": list(generation.validated.draft.approved_claim_ids),
        "evidence_ids": list(generation.validated.draft.evidence_ids),
        "issues": [
            issue.model_dump(mode="json") for issue in generation.validated.issues
        ],
        "strategy_change_required": response.strategy_change_required,
        "strategy_change_reason": response.strategy_change_reason,
        "legacy_campaign_draft": generation.legacy_campaign_draft.model_dump(
            mode="json"
        ),
        "legacy_short_draft": (
            generation.legacy_short_draft.model_dump(mode="json")
            if generation.legacy_short_draft
            else None
        ),
        "warnings": generation.warnings[:50],
    }
