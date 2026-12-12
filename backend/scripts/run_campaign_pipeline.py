# ruff: noqa: T201
"""Run one campaign country through the composed N01-N26 graph, in-process.

Uses exactly the Taskiq code path (``run_country_pipeline`` /
``resume_workflow_run``) but synchronously, with full tracebacks on stderr,
then prints node-by-node status from ``campaign_workflow_attempt`` rows.

Examples (from the repo root)::

    docker compose exec -T backend sh -c 'cd /app && uv run python \
        scripts/run_campaign_pipeline.py --campaign-id <source> --country DE'
    ... --short-id <short uuid>            # only this source Short
    ... --resume-run <run uuid>            # continue a run after a gate decision
    ... --dry-run                          # resolve targets + print the graph only

``--campaign-id`` accepts the source campaign or its internationalized child.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from uuid import UUID

from sqlmodel import Session, col, select

from app.core.database import engine
from app.infrastructure.tasks.campaign_internationalization import (
    RunOutcome,
    resume_workflow_run,
    run_country_pipeline,
)
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowRun,
)
from app.infrastructure.workflows.campaign_generation.persistence import (
    WorkflowPersistence,
)
from app.infrastructure.workflows.campaign_generation.topology import (
    compose_campaign_graph,
    stub_nodes,
)
from app.modules.campaign.models import Campaign
from app.modules.campaign_internationalization.models import (
    CampaignCountryGeneration,
    CampaignShortGeneration,
)
from app.modules.campaign_internationalization.repository import (
    CampaignInternationalizationRepository,
)


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--campaign-id", type=UUID)
    parser.add_argument("--country")
    parser.add_argument("--short-id", type=UUID, action="append", default=None)
    parser.add_argument("--resume-run", type=UUID)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.resume_run is None and (args.campaign_id is None or not args.country):
        parser.error("--campaign-id and --country are required unless --resume-run")
    return args


def _resolve_target_campaign(session: Session, campaign_id: UUID, country: str) -> UUID:
    """The internationalized child campaign targeting ``country``.

    Ensures its ``CampaignCountryGeneration`` row exists (seeded campaigns have
    target countries but no generation rows until "generate" is pressed).
    """
    campaign = session.get(Campaign, campaign_id)
    if campaign is None:
        raise SystemExit(f"campaign {campaign_id} not found")
    if campaign.source_campaign_id is not None:
        candidates = [campaign.id]
    else:
        candidates = list(
            session.exec(
                select(Campaign.id).where(
                    col(Campaign.source_campaign_id) == campaign_id
                )
            ).all()
        )
    repository = CampaignInternationalizationRepository(session)
    for candidate in candidates:
        if country in repository.get_target_country_codes(candidate):
            repository.ensure_generations(candidate, [country])
            return candidate
    raise SystemExit(
        f"no internationalized campaign of {campaign_id} targets {country}"
    )


def _print_run(session: Session, run_id: UUID) -> None:
    persistence = WorkflowPersistence(session)
    run = session.get(CampaignWorkflowRun, run_id)
    if run is None:
        print(f"  run {run_id}: not found")
        return
    session.refresh(run)
    focus = (run.snapshot or {}).get("focus_short_id")
    print(
        f"\nrun {run.id} status={run.status} country={run.country_code} "
        f"short={focus or 'text-only'} attempt={run.attempt}"
    )
    print(
        f"  {'node':<5} {'#':>2} {'status':<10} {'elapsed':>9}  "
        f"{'provider/model':<34} error"
    )
    for attempt in persistence.list_attempts(run.id):
        elapsed = f"{attempt.elapsed_ms} ms" if attempt.elapsed_ms is not None else "-"
        provider = "/".join(
            item for item in (attempt.provider, attempt.model_version) if item
        ) or (attempt.service_version or "-")
        error = ""
        if attempt.error:
            error = f"{attempt.error.get('code')}: {attempt.error.get('message', '')}"
        print(
            f"  {attempt.node_id:<5} {attempt.attempt:>2} {attempt.status:<10} "
            f"{elapsed:>9}  {provider[:34]:<34} {error[:160]}"
        )
    latest = persistence.latest_artifacts_by_node(run.id)
    print(
        "  latest artifacts: "
        + ", ".join(
            f"{node_id}={artifact.id}" for node_id, artifact in sorted(latest.items())
        )
    )


def _print_outcomes(outcomes: list[RunOutcome]) -> None:
    print("\n== outcomes ==")
    for item in outcomes:
        print(
            f"run={item.run_id} short={item.short_id} status={item.status} "
            f"stage={item.stage} code={item.error_code} {item.details or ''}"
        )


def _print_country(session: Session, campaign_id: UUID, country: str) -> None:
    generation = session.exec(
        select(CampaignCountryGeneration).where(
            col(CampaignCountryGeneration.campaign_id) == campaign_id,
            col(CampaignCountryGeneration.country_code) == country,
        )
    ).first()
    if generation is None:
        return
    session.refresh(generation)
    print(
        f"\ncountry {country}: status={generation.status} "
        f"lang={generation.target_language_code}/{generation.target_language_name} "
        f"headline={(generation.headline or '')[:80]!r} error={generation.error_message}"
    )
    for short in session.exec(
        select(CampaignShortGeneration).where(
            col(CampaignShortGeneration.campaign_id) == campaign_id,
            col(CampaignShortGeneration.country_code) == country,
        )
    ).all():
        session.refresh(short)
        print(
            f"  short {short.source_short_id}: status={short.status} "
            f"video={short.video_asset_id} error={short.error_message}"
        )


async def _run(args: argparse.Namespace) -> int:
    if args.dry_run:
        graph = compose_campaign_graph(stub_nodes())
        print(graph.get_graph().draw_mermaid())
    if args.resume_run is not None:
        if args.dry_run:
            return 0
        outcome = await resume_workflow_run(args.resume_run)
        _print_outcomes([outcome])
        with Session(engine) as session:
            _print_run(session, args.resume_run)
        return 0 if outcome.status in {"succeeded", "paused"} else 1

    country = args.country.strip().upper()
    with Session(engine) as session:
        target_id = _resolve_target_campaign(session, args.campaign_id, country)
    print(f"target campaign={target_id} country={country}")
    if args.dry_run:
        return 0
    outcomes = await run_country_pipeline(
        str(target_id),
        country,
        short_ids=set(args.short_id) if args.short_id else None,
    )
    _print_outcomes(outcomes)
    with Session(engine) as session:
        for item in outcomes:
            if item.run_id is not None:
                _print_run(session, item.run_id)
        _print_country(session, target_id, country)
    return 0 if all(item.status in {"succeeded", "paused"} for item in outcomes) else 1


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stderr,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    return asyncio.run(_run(_arguments()))


if __name__ == "__main__":
    raise SystemExit(main())
