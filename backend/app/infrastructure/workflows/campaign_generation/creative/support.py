"""Attempt/artifact bookkeeping shared by the creative graph nodes."""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from app.infrastructure.workflows.campaign_generation.artifacts import canonical_hash
from app.infrastructure.workflows.campaign_generation.creative.llm import (
    CreativeLLM,
    CreativeProviderError,
)
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowArtifact,
    CampaignWorkflowAttempt,
)
from app.infrastructure.workflows.campaign_generation.runtime import (
    CampaignGraphDeps,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

logger = logging.getLogger(__name__)

SERVICE_VERSION = "creative-nodes-1"


def input_artifact_ids(
    state: CampaignGenerationState, node_ids: list[str]
) -> list[UUID]:
    ids = state.get("workflow_artifact_ids") or {}
    return [ids[node] for node in node_ids if isinstance(ids.get(node), UUID)]


def node_update(
    node_id: str, artifact: CampaignWorkflowArtifact, payload: dict[str, Any]
) -> dict[str, Any]:
    return {
        "workflow_artifact_ids": {node_id: artifact.id},
        "node_outputs": {node_id: payload},
    }


def unavailable_payload(reason: str, message: str, **extra: Any) -> dict[str, Any]:
    return {
        "status": "unavailable",
        "reason": reason[:64],
        "message": message[:500],
        **extra,
    }


class NodeRecorder:
    """begin_attempt -> save_artifact | fail_attempt (+ explicit unavailable artifact)."""

    def __init__(
        self, deps: CampaignGraphDeps, *, node_id: str, schema_version: str
    ) -> None:
        self.deps = deps
        self.node_id = node_id
        self.schema_version = schema_version
        self.attempt: CampaignWorkflowAttempt | None = None
        self.input_hash = canonical_hash({"node": node_id, "empty": True})
        self.input_ids: list[UUID] = []

    def begin(
        self, inputs: dict[str, Any], input_ids: list[UUID]
    ) -> CampaignWorkflowAttempt:
        self.input_hash = canonical_hash({"node": self.node_id, "inputs": inputs})
        self.input_ids = input_ids
        self.attempt = self.deps.persistence.begin_attempt(
            run=self.deps.run,
            node_id=self.node_id,
            input_hash=self.input_hash,
            input_artifact_ids=input_ids,
            service_version=SERVICE_VERSION,
        )
        return self.attempt

    def save(
        self,
        payload: dict[str, Any],
        *,
        llm: CreativeLLM | None = None,
        warnings: list[str] | None = None,
        evidence: list[dict[str, Any]] | None = None,
        assets: list[dict[str, Any]] | None = None,
        usage: dict[str, Any] | None = None,
    ) -> CampaignWorkflowArtifact:
        if self.attempt is None:
            self.begin({"payload_only": canonical_hash(payload)}, self.input_ids)
        assert self.attempt is not None
        return self.deps.persistence.save_artifact(
            run=self.deps.run,
            attempt=self.attempt,
            payload=payload,
            schema_version=self.schema_version,
            assets=assets,
            evidence=evidence,
            warnings=[w[:500] for w in (warnings or [])][:100],
            provider=self.deps.ai_provider if llm is not None else None,
            model_version=self.deps.ai_model if llm is not None else None,
            prompt_id=llm.persisted_prompt_id if llm is not None else None,
            prompt_hash=llm.prompt.content_hash if llm is not None else None,
            usage=usage
            if usage is not None
            else (llm.usage_dict() if llm is not None else None),
        )

    def unavailable(self, reason: str, message: str, **extra: Any) -> dict[str, Any]:
        """Persist an explicit ``unavailable`` artifact (no exception path)."""
        payload = unavailable_payload(reason, message, **extra)
        if self.attempt is None:
            self.begin({"unavailable": reason}, self.input_ids)
        artifact = self.save(payload, warnings=[message])
        return node_update(self.node_id, artifact, payload)

    def fail(self, exc: Exception, *, llm: CreativeLLM | None = None) -> dict[str, Any]:
        """Record the failed attempt, then persist an ``unavailable`` artifact."""
        code = (
            exc.code
            if isinstance(exc, CreativeProviderError)
            else "creative_node_failed"
        )
        message = (
            exc.safe_message
            if isinstance(exc, CreativeProviderError)
            else f"{self.node_id} could not be completed ({type(exc).__name__})."
        )
        logger.error(
            "%s failed for run %s: %s",
            self.node_id,
            self.deps.run.id,
            type(exc).__name__,
        )
        try:
            return self._record_failure(code, message, llm)
        except Exception as record_exc:
            logger.error(
                "%s could not record its failure for run %s: %s",
                self.node_id,
                self.deps.run.id,
                type(record_exc).__name__,
            )
            return {"stage_errors": {self.node_id: code.upper()}}

    def _record_failure(
        self, code: str, message: str, llm: CreativeLLM | None
    ) -> dict[str, Any]:
        failed_hash = self.input_hash
        if self.attempt is None:
            self.begin({"failed_before_input": True}, self.input_ids)
        assert self.attempt is not None
        if llm is not None:
            self.attempt.provider = self.deps.ai_provider
            self.attempt.model_version = self.deps.ai_model
            self.attempt.prompt_id = llm.persisted_prompt_id
            self.attempt.prompt_hash = llm.prompt.content_hash
            self.attempt.usage = llm.usage_dict()
        self.deps.persistence.fail_attempt(self.attempt, code=code, message=message)
        payload = unavailable_payload(code, message)
        self.begin(
            {"unavailable_after_failure": failed_hash, "code": code}, self.input_ids
        )
        artifact = self.save(payload, warnings=[message])
        return node_update(self.node_id, artifact, payload)


def fit_text(value: str, limit: int) -> str:
    """Trim to ``limit`` characters at a word boundary (legacy schema limits)."""
    text = " ".join(value.split())
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    space = cut.rfind(" ")
    if space > limit // 2:
        cut = cut[:space]
    return cut.rstrip(" ,.;:") + "…"
