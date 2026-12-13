"""N14 service: approved strategy -> validated target-language copy + legacy drafts.

Shared with N18, which calls :func:`generate_localized_copy` once more with the
N17 issues as ``previous_issues``.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from app.infrastructure.workflows.campaign_generation.creative.inputs import (
    ApprovedStrategy,
    CampaignCreativeContext,
    offer_text,
)
from app.infrastructure.workflows.campaign_generation.creative.llm import (
    CreativeLLM,
    CreativeProviderError,
    LocalizedCopyResponse,
    VoiceoverShorteningResponse,
)
from app.infrastructure.workflows.campaign_generation.creative.support import fit_text
from app.infrastructure.workflows.campaign_generation.creative.timing import (
    SENTENCE_PAUSE_MS,
    VOICEOVER_FILL,
    VoiceoverBudget,
    active_tts_provider,
    cut_to_budget,
    estimate_speech_ms,
    sentences,
    voiceover_budget,
    word_count,
)
from app.infrastructure.workflows.campaign_generation.nodes.draft_localized_copy import (
    ApprovedCopyContext,
    CopyValidationError,
    CopyValidationIssue,
    LocalizedCopyDraft,
    ValidatedLocalizedCopy,
    draft_localized_copy,
    meaning_preserved,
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
    audio_plan: dict[str, Any] | None = None


def build_copy_context(
    strategy: ApprovedStrategy,
    *,
    language_code: str,
    allowed_evidence_ids: list[str],
    campaign_context: CampaignCreativeContext | None = None,
) -> ApprovedCopyContext:
    result = strategy.result
    immutable_offer = (
        offer_text(campaign_context.offer)
        if campaign_context is not None and campaign_context.offer is not None
        else ""
    )
    approved_offer = (immutable_offer or result.approved_offer_cta)[:2000]
    offer_boundaries = (
        [approved_offer]
        if approved_offer and not approved_offer.casefold().startswith("unknown")
        else []
    )
    return ApprovedCopyContext(
        strategy_artifact_id=strategy.artifact_id,
        strategy_hash=strategy.payload_hash,
        target_language_code=language_code,
        # Only explicit approval-backed claim records become citable ids. N12
        # proof prose remains context, not an implicit approval system.
        approved_claim_ids=(
            campaign_context.claim_ids if campaign_context is not None else []
        )[:100],
        claim_qualifiers=(
            campaign_context.claim_qualifiers if campaign_context is not None else {}
        ),
        offer_boundaries=offer_boundaries[:100],
        mandatory_disclaimers=[],
        prohibited_content=[],
        approved_offer=approved_offer or "Unknown; no approved offer is available.",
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
    source_visual_observations: list[dict[str, Any]] | None = None,
    campaign_context: CampaignCreativeContext | None = None,
    previous_draft: dict[str, Any] | None = None,
    voiceover_budget: VoiceoverBudget | None = None,
    audio_plan: dict[str, Any] | None = None,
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
        "immutable_campaign_context": (
            {
                "audience": campaign_context.audience,
                "offer": campaign_context.offer,
                "approved_claims": campaign_context.approved_claims,
                "proof": campaign_context.proof,
                "brand_examples": campaign_context.brand_examples,
                "placement_selection": campaign_context.placement_selection,
                "unknowns": campaign_context.unknowns,
                "source_nodes": campaign_context.source_nodes,
            }
            if campaign_context is not None
            else {"unknowns": ["immutable campaign context unavailable"]}
        ),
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
        # Sung segments (lyrics) never reach the copywriter (prompt v1.2).
        kinds = {
            item["evidence_id"]: item["kind"]
            for item in (audio_plan or {}).get("speech", [])
        }
        transcript = [
            {
                "text": s["text"],
                "start_ms": s["start_ms"],
                "end_ms": s["end_ms"],
                "kind": kinds.get(s.get("evidence_id", ""), "unknown"),
            }
            for s in source_speech[:80]
            if kinds.get(s.get("evidence_id", "")) != "singing"
        ]
        context["source_video"] = {
            "name": short.name,
            "transcript": transcript
            if audio_plan is not None
            else transcript or short.transcript,
            "on_screen_text_to_replace": [
                {"text": s["text"], "start_ms": s["start_ms"], "end_ms": s["end_ms"]}
                for s in source_on_screen[:40]
            ],
            "visual_scene_observations": (source_visual_observations or [])[:120],
        }
        if voiceover_budget is not None:
            context["voiceover_budget"] = voiceover_budget.prompt_context()
            context["field_limits"]["voiceover_text"] = voiceover_budget.max_characters
    if audio_plan is not None:
        context["audio_plan"] = {
            key: audio_plan.get(key)
            for key in ("voiceover_required", "reason", "speech_kinds")
        }
    if previous_draft:
        context["previous_draft"] = previous_draft
    return context


_CTA_URL = re.compile(r"\b[\w-]+(?:\.[\w-]+)*\.[a-z]{2,6}\b", re.IGNORECASE)
_TICKET = re.compile(r"(bilet|билет|ticket|karte)", re.IGNORECASE)


def cta_elements(cta: str) -> list[str]:
    """Tokens that must survive in the voiceover: URL/domain and multi-digit
    numbers (price) of the CTA; a ticket keyword when the CTA has neither."""
    found = [m.group(0).lower() for m in _CTA_URL.finditer(cta)]
    found += re.findall(r"\d{2,}", cta)
    return list(dict.fromkeys(found))


def has_cta(text: str, elements: list[str]) -> bool:
    lowered = text.lower()
    if elements:
        return any(element in lowered for element in elements)
    return bool(_TICKET.search(text))


def _join(parts: list[str]) -> str:
    return " ".join(p for p in parts if p).strip()


def _trim_cta_sentence(
    sentence: str, elements: list[str], budget: VoiceoverBudget, language_code: str
) -> str:
    """Shorten (never drop) the CTA sentence: remove words that carry no CTA
    element from the front until it fits."""
    words = sentence.split()
    index = 0
    while estimate_speech_ms(
        " ".join(words), language_code
    ) > budget.budget_ms and index < len(words):
        word = words[index]
        if any(e in word.lower() for e in elements) or _TICKET.search(word):
            index += 1
            continue
        words.pop(index)
    result = " ".join(words)
    return result if result[-1:] in ".!?…" else result.rstrip(",;:") + "."


async def fit_voiceover(
    llm: CreativeLLM,
    text: str,
    *,
    budget: VoiceoverBudget,
    language_code: str,
    language_name: str,
    cta: str = "",
) -> tuple[str, dict[str, Any]]:
    """Keep the voiceover within its duration budget without losing the CTA.

    The closing CTA sentence (the last sentence with the CTA's URL/price, else
    the last sentence) is always kept: only the body before it is shortened
    (one bounded LLM call on the body), then body sentences are cut from the
    end (the opening hook stays). A CTA sentence that alone exceeds the budget
    is shortened, never dropped.
    """
    provider = active_tts_provider()
    initial_ms = estimate_speech_ms(text, language_code)
    elements = cta_elements(cta)
    report: dict[str, Any] = {
        **budget.as_dict(),
        "language_code": language_code,
        "tts_provider": provider,
        "initial_estimated_ms": initial_ms,
        "initial_word_count": word_count(text),
        "cta_elements": elements,
        "action": "within_budget",
    }
    final = text
    if initial_ms > budget.budget_ms:
        parts = sentences(text)
        with_cta = [i for i, p in enumerate(parts) if has_cta(p, elements)]
        cta_index = with_cta[-1] if with_cta else len(parts) - 1
        cta_sentence = parts[cta_index] if parts else ""
        body = parts[:cta_index]
        cta_ms = estimate_speech_ms(cta_sentence, language_code)
        body_ms = budget.budget_ms - cta_ms - SENTENCE_PAUSE_MS
        report["action"] = "body_shortened_cta_kept"
        if body and body_ms >= 1_000:
            body_budget = voiceover_budget(int(body_ms / VOICEOVER_FILL), language_code)
            body_text = _join(body)
            if estimate_speech_ms(body_text, language_code) > body_ms:
                try:
                    shortened = await llm.generate(
                        task=_SHORTEN_TASK.format(
                            language_name=language_name, language_code=language_code
                        ),
                        context={
                            "shorten_voiceover": {
                                "voiceover_text": body_text,
                                "max_words": body_budget.max_words,
                                "max_characters": body_budget.max_characters,
                                "target_duration_ms": body_budget.target_duration_ms,
                                "note": "Opening part only; the closing CTA "
                                "sentence is appended by code.",
                            }
                        },
                        response_model=VoiceoverShorteningResponse,
                        max_tokens=4_000,
                    )
                    body = sentences(" ".join(shortened.voiceover_text.split()))
                except CreativeProviderError as exc:
                    report["shortening_error"] = exc.code
            # Cut body sentences from the end (keep the hook) until it all fits.
            while body and (
                estimate_speech_ms(_join([*body, cta_sentence]), language_code)
                > budget.budget_ms
            ):
                body.pop()
            if not body:
                report["action"] = "cta_only"
        else:
            body = []
            report["action"] = "cta_only"
        final = _join([*body, cta_sentence])
        if estimate_speech_ms(final, language_code) > budget.budget_ms:
            final = _trim_cta_sentence(cta_sentence, elements, budget, language_code)
            report["action"] = "cta_shortened"
        if not final:
            final = cut_to_budget(text, budget, language_code)
    report["estimated_ms"] = estimate_speech_ms(final, language_code)
    report["word_count"] = word_count(final)
    report["character_count"] = len(final)
    report["within_budget"] = bool(final.strip()) and (
        report["estimated_ms"] <= budget.budget_ms
    )
    report["cta_present"] = has_cta(final, elements)
    return final, report


def _revalidate_copy_surfaces(
    context: ApprovedCopyContext,
    validated: ValidatedLocalizedCopy,
    response: LocalizedCopyResponse,
    *,
    voiceover_text: str | None,
) -> ValidatedLocalizedCopy:
    """Recheck claim qualifiers/offer boundaries across every persisted copy surface.

    ``validate_localized_copy`` sees only the campaign draft fields. Video copy also
    persists hook, captions, title and the final (possibly shortened) voiceover, so
    those surfaces must satisfy the same immutable boundaries.
    """
    draft = validated.draft
    surface_parts = [
        draft.headline,
        draft.body,
        draft.call_to_action,
        *draft.disclaimer_texts,
        response.on_screen_hook,
        *response.caption_lines,
    ]
    if voiceover_text is not None:
        surface_parts.extend((response.short_title, voiceover_text))
    surface_text = "\n".join(surface_parts)

    issues = [
        issue
        for issue in validated.issues
        if issue.code
        not in {
            "claim_qualifier_missing",
            "offer_boundary_missing",
            "mandatory_disclaimer_missing",
            "prohibited_copy_pattern",
        }
    ]
    issues.extend(
        CopyValidationIssue(
            code="claim_qualifier_missing",
            severity="critical",
            message=f"Approved claim {claim_id} is used without preserving its qualifier.",
        )
        for claim_id in draft.approved_claim_ids
        if context.claim_qualifiers.get(claim_id)
        and not meaning_preserved(context.claim_qualifiers[claim_id], surface_text)
    )
    issues.extend(
        CopyValidationIssue(
            code="offer_boundary_missing",
            severity="critical",
            message=f"Approved offer boundary is missing or altered: {boundary[:300]}.",
        )
        for boundary in context.offer_boundaries
        if boundary and not meaning_preserved(boundary, surface_text)
    )
    surface_fold = surface_text.casefold()
    issues.extend(
        CopyValidationIssue(
            code="mandatory_disclaimer_missing",
            severity="critical",
            message="A mandatory disclaimer is missing from the localized copy.",
        )
        for disclaimer in context.mandatory_disclaimers
        if disclaimer.casefold() not in surface_fold
    )
    issues.extend(
        CopyValidationIssue(
            code="prohibited_copy_pattern",
            severity="critical",
            message="Localized copy contains prohibited brand content.",
        )
        for prohibited in context.prohibited_content
        if prohibited and prohibited.casefold() in surface_fold
    )
    status: Literal["valid", "blocked", "review_required"]
    if any(issue.severity == "critical" for issue in issues):
        status = "blocked"
    elif issues or draft.warnings:
        status = "review_required"
    else:
        status = "valid"
    return validated.model_copy(update={"issues": issues, "status": status})


async def generate_localized_copy(
    llm: CreativeLLM,
    *,
    copy_context: ApprovedCopyContext,
    language_name: str,
    extra_context: dict[str, Any],
    short: CountryShortInput | None,
    previous_issues: list[str] | None = None,
    voiceover_budget: VoiceoverBudget | None = None,
    audio_plan: dict[str, Any] | None = None,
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
    # No audio plan -> no voiceover (missing keys never mean "narrate").
    voiceover_required = bool((audio_plan or {}).get("voiceover_required", False))
    final_voiceover: str | None = None
    if short is not None and not voiceover_required:
        # Minimal change: the source audio (music/singing, or speech without an
        # offer) is kept; no localized narration is produced.
        voiceover_check = {
            "action": "not_required",
            "reason": (audio_plan or {}).get("reason"),
            "estimated_ms": None,
        }
    elif short is not None:
        voiceover = response.voiceover_text[:4000]
        if voiceover_budget is not None:
            voiceover, voiceover_check = await fit_voiceover(
                llm,
                voiceover,
                budget=voiceover_budget,
                language_code=copy_context.target_language_code,
                language_name=language_name,
                cta=draft.call_to_action,
            )
            if not voiceover_check["cta_present"]:
                warnings.append(
                    "Voiceover does not contain the CTA "
                    f"({', '.join(voiceover_check['cta_elements']) or 'ticket action'})."
                )
            if voiceover_check["action"] != "within_budget":
                warnings.append(
                    "Voiceover shortened to fit the video "
                    f"({voiceover_check['initial_estimated_ms']} ms -> "
                    f"{voiceover_check['estimated_ms']} ms estimated, budget "
                    f"{voiceover_budget.budget_ms} ms)."
                )
        if voiceover.strip():
            final_voiceover = voiceover
            legacy_short = LocalizedShortDraft(
                localized_name=fit_text(response.short_title, 255),
                voiceover_text=voiceover,
                rationale=fit_text(draft.rationale, 2000),
            )
        else:
            warnings.append("A voiceover is required but the model returned none.")
    validated = _revalidate_copy_surfaces(
        copy_context,
        validated,
        response,
        voiceover_text=final_voiceover,
    )
    return CopyGeneration(
        status=validated.status,
        validated=validated,
        response=response,
        legacy_campaign_draft=legacy_campaign,
        legacy_short_draft=legacy_short,
        warnings=warnings,
        voiceover_check=voiceover_check,
        audio_plan=audio_plan,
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
    campaign_context: CampaignCreativeContext | None = None,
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
        "immutable_campaign_context": (
            {
                "audience": campaign_context.audience,
                "offer": campaign_context.offer,
                "approved_claims": campaign_context.approved_claims,
                "proof": campaign_context.proof,
                "brand_examples": campaign_context.brand_examples,
                "placement_selection": campaign_context.placement_selection,
                "unknowns": campaign_context.unknowns,
                "source_nodes": campaign_context.source_nodes,
            }
            if campaign_context is not None
            else None
        ),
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
        # False: keep the source audio; N19 must not synthesize narration.
        "voiceover_required": bool(
            (generation.audio_plan or {}).get("voiceover_required", False)
        ),
        # Localized Short title, also when no voiceover (legacy_short_draft null).
        "short_title": response.short_title,
        "audio_plan": generation.audio_plan,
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
