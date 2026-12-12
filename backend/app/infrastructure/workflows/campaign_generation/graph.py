"""Composed N01-N26 campaign generation graph for one (country, Short) run.

Routing, joins, reducers and bounded loops live in ``topology.py``; this module
only builds the real node callables from ``CampaignGraphDeps`` and hands them
to ``compose_campaign_graph``. Invoke with
``{"recursion_limit": RECURSION_LIMIT}``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, cast

from app.infrastructure.ai.prompts.loader import FileCampaignGenerationPromptService
from app.infrastructure.workflows.campaign_generation.creative import (
    build_analyze_source_strategy_graph_node,
    build_draft_localized_copy_graph_node,
    build_evaluate_draft_graph_node,
    build_plan_video_edit_graph_node,
    build_revise_draft_once_graph_node,
)
from app.infrastructure.workflows.campaign_generation.media_analysis import (
    build_inspect_source_media_graph_node,
    build_review_render_semantically_graph_node,
    build_transcribe_and_ocr_graph_node,
)
from app.infrastructure.workflows.campaign_generation.media_render import (
    build_align_audio_and_captions_graph_node,
    build_compile_video_graph_node,
    build_generate_voiceover_graph_node,
    build_resolve_render_issues_graph_node,
)
from app.infrastructure.workflows.campaign_generation.media_validation import (
    CampaignMediaValidationService,
)
from app.infrastructure.workflows.campaign_generation.nodes.assess_competitors_and_conventions import (
    build_assess_competitors_and_conventions_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.assess_consumer_and_offer_fit import (
    build_assess_consumer_and_offer_fit_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.await_final_review import (
    build_await_final_review_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.await_strategy_approval import (
    build_await_strategy_approval_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.evidence_services import (
    CampaignEvidenceServiceAdapter,
)
from app.infrastructure.workflows.campaign_generation.nodes.map_audience_and_interests import (
    build_map_audience_and_interests_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.package_and_export import (
    build_package_and_export_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.plan_research import (
    build_plan_research_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.preflight_render import (
    build_preflight_render_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.research_market_evidence import (
    build_research_market_evidence_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.retrieve_org_knowledge import (
    build_retrieve_org_knowledge_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.synthesize_strategy import (
    build_synthesize_strategy_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.validate_and_snapshot import (
    build_validate_and_snapshot_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.validate_render_technically import (
    build_validate_render_technically_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.verify_placement_constraints import (
    build_verify_placement_constraints_node,
)
from app.infrastructure.workflows.campaign_generation.persistence import (
    WorkflowPersistence,
)
from app.infrastructure.workflows.campaign_generation.research_service_adapter import (
    CampaignResearchServiceAdapter,
)
from app.infrastructure.workflows.campaign_generation.runtime import (
    CampaignGraphDeps,
)
from app.infrastructure.workflows.campaign_generation.topology import (
    RECURSION_LIMIT,
    NodeFn,
    compose_campaign_graph,
)
from app.modules.campaign_workflow.export_service import (
    PackageExportService,
    SqlExportDataSource,
)
from app.modules.campaign_workflow.service import WorkflowGateStore
from app.modules.campaign_workflow.snapshot_service import CampaignSnapshotService

__all__ = ["RECURSION_LIMIT", "build_campaign_generation_graph", "build_graph_nodes"]


@dataclass(frozen=True)
class _ResearchNodeServices:
    """``PersistedResearchNodeServices`` for N08-N12."""

    research: CampaignResearchServiceAdapter
    prompts: FileCampaignGenerationPromptService
    persistence: WorkflowPersistence


def build_graph_nodes(deps: CampaignGraphDeps) -> dict[str, NodeFn]:
    """Real node callables for one run, keyed by node id."""
    session = deps.session
    persistence = deps.persistence
    gate_store = WorkflowGateStore(session)
    evidence = CampaignEvidenceServiceAdapter(session)
    research = _ResearchNodeServices(
        research=CampaignResearchServiceAdapter(
            session=session, persistence=persistence
        ),
        prompts=deps.prompts,
        persistence=persistence,
    )
    media_validation = CampaignMediaValidationService(session)
    nodes: dict[str, Any] = {
        "N01": build_validate_and_snapshot_node(
            persistence=persistence,
            snapshot_service=CampaignSnapshotService(session),
        ),
        "N02": build_inspect_source_media_graph_node(deps),
        "N03": build_transcribe_and_ocr_graph_node(deps),
        "N04": build_analyze_source_strategy_graph_node(deps),
        "N05": build_retrieve_org_knowledge_node(evidence, persistence, deps.run),
        "N06": build_plan_research_node(evidence, persistence, deps.run, deps.prompts),
        "N07": build_research_market_evidence_node(evidence, persistence, deps.run),
        "N08": build_map_audience_and_interests_node(research),
        "N09": build_assess_competitors_and_conventions_node(research),
        "N10": build_assess_consumer_and_offer_fit_node(research),
        "N11": build_verify_placement_constraints_node(research),
        "N12": build_synthesize_strategy_node(research),
        "N13": build_await_strategy_approval_node(gate_store),
        "N14": build_draft_localized_copy_graph_node(deps),
        "N15": build_plan_video_edit_graph_node(deps),
        "N16": build_preflight_render_node(media_validation, persistence),
        "N17": build_evaluate_draft_graph_node(deps),
        "N18": build_revise_draft_once_graph_node(deps),
        "N19": build_generate_voiceover_graph_node(deps),
        "N20": build_align_audio_and_captions_graph_node(deps),
        "N21": build_compile_video_graph_node(deps),
        "N22": build_validate_render_technically_node(media_validation, persistence),
        "N23": build_review_render_semantically_graph_node(deps),
        "N24": build_resolve_render_issues_graph_node(deps),
        "N25": build_await_final_review_node(gate_store),
        "N26": build_package_and_export_node(
            persistence, PackageExportService(SqlExportDataSource(session))
        ),
    }
    return cast(dict[str, NodeFn], nodes)


def build_campaign_generation_graph(deps: CampaignGraphDeps) -> Any:
    """Compile the full campaign graph around one run's dependencies."""
    return compose_campaign_graph(
        build_graph_nodes(deps), on_error=deps.session.rollback
    )
