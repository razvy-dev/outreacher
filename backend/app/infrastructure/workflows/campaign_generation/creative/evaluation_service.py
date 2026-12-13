"""N17 service: seven-dimension rubric + deterministic copy/offer/placement gates."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, cast
from uuid import UUID

from pydantic import PrivateAttr

from app.infrastructure.workflows.campaign_generation.creative.fact_checks import (
    REVIEWER_ONLY_CODES,
    FactCheckInputs,
    FactCheckReport,
    copy_fields,
    lineup_unannounced,
    media_inputs,
    research_texts,
    run_fact_checks,
    video_fields,
)
from app.infrastructure.workflows.campaign_generation.creative.inputs import (
    ApprovedStrategy,
    CampaignCreativeContext,
    SourceText,
    as_dict,
    as_list,
    offer_text,
)
from app.infrastructure.workflows.campaign_generation.creative.llm import (
    CreativeLLM,
    DraftEvaluationResponse,
    DraftIssueResponse,
)
from app.infrastructure.workflows.campaign_generation.nodes.evaluate_draft import (
    RUBRIC_DIMENSIONS,
    DraftEvaluation,
    DraftIssue,
    EvaluationDraftInput,
    RubricDimension,
    RubricFinding,
    evaluate_draft,
)

STRATEGY_CHANGE_CODE = "strategy_change_required"
# Issues a copy/EDL revision cannot fix (they need evidence, rules or services).
# fact_source_artist_visible: names in the unchanged source footage are allowed
# by the minimal-change rule; they go to human review, not to N18.
_NOT_REVISABLE = frozenset({"unverified_placement", *REVIEWER_ONLY_CODES})
_TASK = "Follow the Task section of the system prompt for this input."


# Code prefixes for readiness gates that are deterministic elsewhere (N16 / Alex's gates).
_INFRA_PREFIXES = (
    "placement",
    "unverified_placement",
    "preflight",
    "n16",
    "font",
    "text_overlay",
    "rights",
    "attestation",
)


class _FactCheckedDraftInput(EvaluationDraftInput):
    """EvaluationDraftInput carrying the deterministic fact-check inputs.

    The extra data is a private attribute: it is not serialized, so the model
    context is unchanged, but ``run_evaluation`` (shared by N17 and N18) can run
    the validators without the caller passing anything new.
    """

    _fact_inputs: FactCheckInputs | None = PrivateAttr(default=None)


def _issue(item: DraftIssueResponse) -> DraftIssue:
    code = item.code.strip().lower().replace(" ", "_")[:64] or "unspecified"
    if code.startswith(_INFRA_PREFIXES):
        # Readiness gates are deterministic (N16 / evaluate_draft); keep model notes advisory.
        return DraftIssue(
            code=code,
            severity="info",
            message=item.message,
            suggested_fix=item.suggested_fix,
        )
    severity = (
        item.severity.lower()
        if item.severity.lower() in {"critical", "warning", "info"}
        else "warning"
    )
    return DraftIssue(
        code=code,
        severity=cast(Literal["critical", "warning", "info"], severity),
        message=item.message,
        suggested_fix=item.suggested_fix,
    )


def to_draft_evaluation(
    response: DraftEvaluationResponse, allowed_evidence: set[str]
) -> DraftEvaluation:
    findings: dict[str, RubricFinding] = {}
    for item in response.rubric:
        dimension = item.dimension.strip().lower()
        if dimension in RUBRIC_DIMENSIONS and dimension not in findings:
            findings[dimension] = RubricFinding(
                dimension=cast(RubricDimension, dimension),
                score=item.score,
                reason=item.reason,
                evidence_ids=[e for e in item.evidence_ids if e in allowed_evidence],
                fixes=item.fixes,
            )
    for dimension in sorted(RUBRIC_DIMENSIONS - findings.keys()):
        findings[dimension] = RubricFinding(
            dimension=cast(RubricDimension, dimension),
            score=None,
            reason="The evaluator did not assess this dimension; unknown is not a pass.",
        )
    return DraftEvaluation(
        rubric=[findings[d] for d in sorted(findings)],
        issues=[_issue(item) for item in response.issues],
        paid_ad_checks=[_issue(item) for item in response.paid_ad_checks],
        overall_status="review_required",
        warnings=response.warnings,
    )


class LLMDraftEvaluator:
    """Implements Alex's ``DraftEvaluationService``; keeps the raw provider result."""

    def __init__(
        self,
        llm: CreativeLLM,
        *,
        video_context: dict[str, Any],
        prior_issue_codes: list[str] | None = None,
        fact_checks: FactCheckReport | None = None,
    ) -> None:
        self.llm = llm
        self.video_context = video_context
        self.prior_issue_codes = prior_issue_codes
        self.fact_checks = fact_checks
        self.raw: DraftEvaluation | None = None

    async def evaluate_draft(self, draft: EvaluationDraftInput) -> DraftEvaluation:
        context = {
            **draft.model_dump(mode="json"),
            "planned_video_edit": self.video_context,
        }
        if self.prior_issue_codes:
            context["previous_issue_codes"] = self.prior_issue_codes[:60]
        if self.fact_checks is not None:
            # Authoritative deterministic findings (prompt v1.2): the model must
            # not re-raise or contradict them.
            context["deterministic_fact_checks"] = [
                {"code": i.code, "severity": i.severity, "message": i.message}
                for i in self.fact_checks.issues
                # Reviewer-only notes stay out of the model context: the model
                # escalated them into its own critical in the live run.
                if i.code not in REVIEWER_ONLY_CODES
            ]
        response = await self.llm.generate(
            task=_TASK, context=context, response_model=DraftEvaluationResponse
        )
        self.raw = to_draft_evaluation(response, set(draft.evidence_ids))
        return self.raw


def visual_evidence_records(text: SourceText) -> list[dict[str, Any]]:
    """Observation details plus explicit coverage rows for missing scenes."""
    coverage = {item.scene_id: item for item in text.visual_coverage}
    records: list[dict[str, Any]] = []
    for observation in text.visual_observations:
        item = observation.model_dump(mode="json")
        item["status"] = (
            coverage[observation.scene_id].status
            if observation.scene_id in coverage
            else "observed"
        )
        records.append(item)
    observed = {item.scene_id for item in text.visual_observations}
    records.extend(
        item.model_dump(mode="json")
        for item in text.visual_coverage
        if item.scene_id not in observed
    )
    return records[:120]


def build_evaluation_input(
    *,
    objective: str,
    strategy: ApprovedStrategy,
    target_country: str,
    language_name: str,
    source_analysis: dict[str, Any],
    copy: dict[str, Any],
    placement_status: str,
    placement_checks: list[str],
    critical_issues: list[str],
    copy_artifact_id: UUID | None,
    edit_artifact_id: UUID | None,
    product_facts: list[str] | None = None,
    source_text: str | None = None,
    research_payload: dict[str, Any] | None = None,
    source_media: dict[str, Any] | None = None,
    cultural_risk_status: Literal["clear", "review_required", "blocked"] = "clear",
    calendar_fit_status: Literal[
        "clear", "review_required", "conflict_detected", "unknown"
    ] = "clear",
    cultural_prohibitions: list[str] | None = None,
    campaign_context: CampaignCreativeContext | None = None,
    visual_scene_evidence: list[dict[str, Any]] | None = None,
) -> EvaluationDraftInput:
    """Build the N17 input. ``source_text`` (original copy), ``research_payload``
    (N10) and ``source_media`` (``{"N02": ..., "N03": ...}``) only feed the
    deterministic fact checks; they are optional so N18 keeps working."""
    result = strategy.result
    observations = (
        source_analysis.get("observations")
        if isinstance(source_analysis, dict)
        else None
    )
    culture = (
        f"Target market: {target_country}; copy language: {language_name}. "
        f"Approved positioning: {result.positioning}. Strategy change rationale: "
        f"{result.material_change_rationale}. Source strategy observations: "
        + "; ".join(
            f"{o.get('field')}={o.get('value')}"
            for o in (observations or [])
            if isinstance(o, dict)
        )
    )
    status: Literal["verified", "unverified", "unavailable"] = "unavailable"
    if placement_status == "verified":
        status = "verified"
    elif placement_status == "unverified":
        status = "unverified"
    immutable_offer = campaign_context.offer if campaign_context is not None else None
    immutable_offer_text = (
        offer_text(immutable_offer)[:2000]
        if immutable_offer not in (None, "", [], {})
        else None
    )
    approved_offer = immutable_offer_text or result.approved_offer_cta
    offer_boundaries: list[str] = []
    if immutable_offer_text:
        offer_boundaries.append(immutable_offer_text)
    elif approved_offer and not approved_offer.casefold().startswith("unknown"):
        offer_boundaries.append(approved_offer[:2000])
    visual_ids = [
        str(item.get("evidence_id"))
        for item in (visual_scene_evidence or [])
        if isinstance(item, dict) and item.get("evidence_id")
    ]
    copy_evidence = [str(item) for item in copy.get("evidence_ids") or []]
    evidence_ids = list(
        dict.fromkeys([*result.evidence_ids, *copy_evidence, *visual_ids])
    )[:100]
    voiceover_budget = copy.get("voiceover_budget")
    budget_ms = None
    within_budget = None
    if isinstance(voiceover_budget, dict):
        budget_ms = voiceover_budget.get("budget_ms")
        within_budget = voiceover_budget.get("within_budget")
    approved_claim_ids = (
        campaign_context.claim_ids if campaign_context is not None else []
    )
    copy_draft = as_dict(copy.get("copy"))
    disclaimer_texts = [
        str(item)[:500]
        for item in as_list(
            copy_draft.get("disclaimer_texts") or copy.get("disclaimer_texts")
        )
        if item
    ][:30]
    proof_items = list(result.proof)
    if campaign_context is not None:
        for item in campaign_context.proof[:30]:
            if isinstance(item, dict):
                proof_text = (
                    item.get("summary")
                    or item.get("text")
                    or item.get("statement")
                    or item.get("id")
                )
            else:
                proof_text = item
            if proof_text:
                proof_items.append(str(proof_text)[:500])
    brand_example_texts: list[str] = []
    if campaign_context is not None:
        for item in campaign_context.brand_examples[:50]:
            if isinstance(item, dict):
                example_text = item.get("text") or item.get("summary") or item.get("id")
            else:
                example_text = item
            if example_text:
                brand_example_texts.append(str(example_text)[:1000])
    draft = _FactCheckedDraftInput(
        objective=(objective or "unspecified")[:500],
        audience=result.audience[:2000],
        culture_and_market_context=culture[:4000],
        headline=str(copy.get("headline") or "")[:1000],
        body=str(copy.get("primary_text") or "")[:10000],
        call_to_action=str(copy.get("call_to_action") or "")[:1000],
        on_screen_hook=str(copy.get("on_screen_hook") or "")[:500],
        caption_lines=[
            str(item)[:200] for item in as_list(copy.get("caption_lines")) if item
        ][:30],
        disclaimer_texts=disclaimer_texts,
        positioning=result.positioning[:2000],
        offer=approved_offer[:2000],
        proof=proof_items[:30],
        brand_constraints=result.brand_constraints[:50],
        brand_examples=brand_example_texts[:50],
        referenced_claim_ids=list(copy.get("claim_refs") or [])[:100],
        copy_evidence_ids=copy_evidence[:100],
        approved_claim_ids=approved_claim_ids[:100],
        claim_qualifiers=(
            campaign_context.claim_qualifiers if campaign_context is not None else {}
        ),
        offer_boundaries=offer_boundaries[:100],
        unresolved_claims=result.unresolved_claims[:100],
        visual_scene_evidence=(visual_scene_evidence or [])[:120],
        voiceover_text=str(copy.get("voiceover_text") or "")[:4000],
        voiceover_required=copy.get("voiceover_required") is True,
        voiceover_estimated_ms=(
            copy.get("voiceover_estimated_ms")
            if isinstance(copy.get("voiceover_estimated_ms"), int)
            else None
        ),
        voiceover_budget_ms=budget_ms if isinstance(budget_ms, int) else None,
        voiceover_within_budget=(
            within_budget if isinstance(within_budget, bool) else None
        ),
        evidence_ids=evidence_ids,
        placement_status=status,
        placement_checks=[c[:500] for c in placement_checks][:50],
        critical_issues=[c[:2000] for c in critical_issues][:100],
        cultural_risk_status=cultural_risk_status,
        calendar_fit_status=calendar_fit_status,
        cultural_prohibitions=list(cultural_prohibitions or [])[:100],
        # First-party facts from the organization's own product records,
        # frozen in the N01 snapshot (name, dates, price, ticket URL).
        landing_page_facts=[
            f"Organization product record: {fact}"[:2000]
            for fact in (product_facts or [])
            if fact
        ][:100],
        strategy_artifact_id=strategy.artifact_id,
        copy_artifact_id=copy_artifact_id,
        edit_plan_artifact_id=edit_artifact_id,
    )
    facts = [f for f in (product_facts or []) if f]
    strategy_texts = [
        *result.brand_constraints,
        *result.unresolved_claims,
        *result.objections,
        result.positioning,
        result.hook,
    ]
    media = media_inputs(
        (source_media or {}).get("N02"), (source_media or {}).get("N03")
    )
    draft._fact_inputs = FactCheckInputs(
        target_language_code=str(
            copy.get("target_language_code") or language_name or ""
        ),
        fields=copy_fields(copy),
        product_facts=facts,
        source_texts=[source_text] if source_text else [],
        research_texts=research_texts(research_payload),
        strategy_texts=strategy_texts,
        target_country=target_country,
        lineup_unannounced=lineup_unannounced([*facts, *strategy_texts]),
        **media,
    )
    return draft


def video_context(edit: dict[str, Any], preflight: dict[str, Any]) -> dict[str, Any]:
    edl = as_dict(edit.get("edit_decision_list"))
    scenes = as_list(edl.get("scenes"))
    return {
        "available": bool(scenes),
        "status": edit.get("status"),
        "scenes": [
            {
                "operation": s.get("operation"),
                "source_in_ms": s.get("source_in_ms"),
                "source_out_ms": s.get("source_out_ms"),
                "overlay_text": s.get("overlay_text"),
                "audio_action": s.get("audio_action"),
                "evidence_ids": s.get("evidence_ids") or [],
                "text_replacements": s.get("text_replacements") or [],
            }
            for s in scenes
            if isinstance(s, dict)
        ],
        "non_translation_changes": edit.get("non_translation_changes"),
        "warnings": edit.get("warnings") or [],
        "source_text_handling": _source_text_handling(edit),
        "preflight_status": preflight.get("status"),
    }


def _source_text_handling(edit: dict[str, Any]) -> dict[str, Any]:
    """N15's deterministic evidence: which burned-in source text each caption
    hides (opaque caption box over the OCR region), what was cut, what stays."""
    rules = as_dict(edit.get("edit_rules"))
    if not rules:
        return {}
    return {
        "captions": [
            {
                "output_index": c.get("output_index"),
                "text": c.get("text"),
                "duration_ms": c.get("duration_ms"),
                "chars_per_second": c.get("chars_per_second"),
                "covers_source_text_ids": c.get("covers_source_text_ids"),
            }
            for c in as_list(rules.get("captions"))
            if isinstance(c, dict)
        ],
        "end_card": rules.get("end_card"),
        "strategy_conflicts": [
            {
                "evidence_id": c.get("evidence_id"),
                "text": c.get("text"),
                "start_ms": c.get("start_ms"),
                "end_ms": c.get("end_ms"),
                "action": c.get("action"),
                "reason": c.get("reason"),
            }
            for c in as_list(rules.get("strategy_conflicts"))
            if isinstance(c, dict)
        ],
        "source_text_left_visible": rules.get("source_text_leakage") or [],
        "note": (
            "Conflicts with action 'trimmed' are not in the edit; action 'cover' "
            "text is hidden under an opaque localized caption box on every output "
            "scene listed in covers_source_text_ids (and the end card when it covers "
            "it). Only source_text_left_visible items remain visible."
        ),
    }


def critical_upstream_issues(copy: dict[str, Any], edit: dict[str, Any]) -> list[str]:
    issues = [
        f"copy:{item.get('code')}: {item.get('message')}"
        for item in copy.get("issues") or []
        if isinstance(item, dict)
        and (
            item.get("severity") == "critical"
            or item.get("code") == "mixed_script_word"
        )
    ]
    check = as_dict(edit.get("self_check"))
    issues.extend(f"edit: {item}" for item in check.get("issues") or [])
    return issues


@dataclass(frozen=True)
class EvaluationOutcome:
    evaluation: DraftEvaluation
    provider_evaluation: DraftEvaluation
    actionable_issues: list[str]
    needs_revision: bool
    strategy_change_required: bool
    fact_checks: dict[str, Any] = field(default_factory=dict)


def summarize(
    evaluation: DraftEvaluation,
    provider: DraftEvaluation,
    fact_checks: dict[str, Any] | None = None,
) -> EvaluationOutcome:
    actionable: list[str] = []
    for finding in evaluation.rubric:
        if finding.score is not None and finding.score < 2 and finding.fixes:
            actionable.append(
                f"{finding.dimension} ({finding.score}/2): {'; '.join(finding.fixes)[:600]}"
            )
    for issue in (*evaluation.issues, *evaluation.paid_ad_checks):
        if issue.code in _NOT_REVISABLE or issue.severity == "info":
            continue
        if issue.severity == "critical" or issue.suggested_fix:
            fix = f" Fix: {issue.suggested_fix}" if issue.suggested_fix else ""
            actionable.append(
                f"{issue.code} [{issue.severity}]: {issue.message}{fix}"[:800]
            )
    strategy_change = any(
        issue.code == STRATEGY_CHANGE_CODE
        for issue in (*evaluation.issues, *evaluation.paid_ad_checks)
    )
    return EvaluationOutcome(
        evaluation=evaluation,
        provider_evaluation=provider,
        actionable_issues=actionable[:40],
        needs_revision=bool(actionable) and not strategy_change,
        strategy_change_required=strategy_change,
        fact_checks=fact_checks or {},
    )


async def run_evaluation(
    llm: CreativeLLM,
    *,
    draft_input: EvaluationDraftInput,
    video: dict[str, Any],
    prior_issue_codes: list[str] | None = None,
) -> EvaluationOutcome:
    report = fact_check_draft(draft_input, video)
    evaluator = LLMDraftEvaluator(
        llm,
        video_context=video,
        prior_issue_codes=prior_issue_codes,
        fact_checks=report,
    )
    evaluation = await evaluate_draft(draft_input, evaluator=evaluator)
    assert evaluator.raw is not None
    if report is None:
        return summarize(evaluation, evaluator.raw)
    return summarize(
        apply_fact_checks(evaluation, report), evaluator.raw, report.payload()
    )


def fact_check_draft(
    draft_input: EvaluationDraftInput, video: dict[str, Any]
) -> FactCheckReport | None:
    """Run the deterministic validators (copy fields + EDL text/scenes)."""
    inputs = getattr(draft_input, "_fact_inputs", None)
    if not isinstance(inputs, FactCheckInputs):
        return None
    handling = as_dict(video.get("source_text_handling"))
    inputs = FactCheckInputs(
        **{
            **inputs.__dict__,
            "fields": [*inputs.fields, *video_fields(video)],
            "scenes": [s for s in as_list(video.get("scenes")) if isinstance(s, dict)],
            "strategy_conflicts": [
                c
                for c in as_list(handling.get("strategy_conflicts"))
                if isinstance(c, dict)
            ],
        }
    )
    return run_fact_checks(inputs)


def apply_fact_checks(
    evaluation: DraftEvaluation, report: FactCheckReport
) -> DraftEvaluation:
    """Deterministic findings go first (never dropped by caps); any critical one
    blocks, the same rule ``evaluate_draft`` applies to its own gates."""
    issues = [*report.issues, *evaluation.issues][:200]
    status = evaluation.overall_status
    if any(i.severity == "critical" for i in report.issues):
        status = "blocked"
    return evaluation.model_copy(update={"issues": issues, "overall_status": status})


def evaluation_payload(
    outcome: EvaluationOutcome,
    *,
    copy_artifact_id: UUID | None,
    edit_artifact_id: UUID | None,
    preflight_status: str | None,
) -> dict[str, Any]:
    scores = [f.score for f in outcome.evaluation.rubric]
    known = [s for s in scores if s is not None]
    return {
        "status": "ready",
        "overall_status": outcome.evaluation.overall_status,
        "evaluation": outcome.evaluation.model_dump(mode="json"),
        "provider_evaluation": outcome.provider_evaluation.model_dump(mode="json"),
        "rubric_scores": {f.dimension: f.score for f in outcome.evaluation.rubric},
        "rubric_total_known": sum(known),
        "rubric_max_known": 2 * len(known),
        "quality_score_percent": (
            round(sum(known) / (2 * len(known)) * 100, 1) if known else None
        ),
        "quality_score_coverage": f"{len(known)}/{len(scores)}",
        "unknown_dimensions": [
            f.dimension for f in outcome.evaluation.rubric if f.score is None
        ],
        "actionable_issues": outcome.actionable_issues,
        "needs_revision": outcome.needs_revision,
        "strategy_change_required": outcome.strategy_change_required,
        "evaluated_copy_artifact_id": str(copy_artifact_id)
        if copy_artifact_id
        else None,
        "evaluated_edit_artifact_id": str(edit_artifact_id)
        if edit_artifact_id
        else None,
        "preflight_status": preflight_status,
        "fact_checks": outcome.fact_checks,
        "performance_note": "Rubric scores are qualitative review aids, not CTR/ROAS forecasts.",
    }
