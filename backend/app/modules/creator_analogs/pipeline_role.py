"""Job body: propose the source creator role from campaign materials (CA01)."""

import uuid

from sqlmodel import Session

from app.core.config import settings
from app.core.database import engine
from app.core.exceptions import AppError
from app.infrastructure.research.openai_web_search import (
    OpenAIWebSearchClient,
    WebSearchResult,
)
from app.modules.creator_analogs.ai import CreatorAnalogsAI
from app.modules.creator_analogs.constants import NODE_SOURCE_ROLE, SCHEMA_ROLE
from app.modules.creator_analogs.llm_contracts import SourceRoleProposalOut
from app.modules.creator_analogs.materials import collect_materials
from app.modules.creator_analogs.payloads import (
    now_utc,
    previous_revision,
    raw_payload,
)
from app.modules.creator_analogs.queries import build_profile_request
from app.modules.creator_analogs.repository import (
    CreatorAnalogsRepository,
    EvidenceRef,
    source_record_ref,
)
from app.modules.creator_analogs.schemas import SourceCreatorRolePayload
from app.modules.creator_analogs.verification import (
    PublicCitation,
    validate_role_proposal,
)
from app.modules.research.service import ResearchService
from app.modules.users.models import User

ROLE_LIMITATIONS = [
    "A creator is identified only when named in the campaign copy, transcripts or "
    "on-screen text. People who only appear visually are not identified; enter the "
    "role manually in that case.",
]


def _persist_citations(
    user_id: uuid.UUID, organization_id: uuid.UUID, result: WebSearchResult
) -> tuple[list[PublicCitation], dict[uuid.UUID, str | None]]:
    with Session(engine) as session:
        user = session.get(User, user_id)
        if user is None:
            raise AppError(404, "user_not_found", "User not found.")
        records = ResearchService(session).record_web_citations(
            current_user=user, organization_id=organization_id, result=result
        )
        citations = [
            PublicCitation(f"web-{i}", c.url, c.title, c.excerpt, record.id)
            for i, (c, record) in enumerate(
                zip(result.citations, records, strict=True), start=1
            )
        ]
        hashes = {record.id: record.content_hash for record in records}
    return citations, hashes


async def run_role_proposal(
    run_id: uuid.UUID, attempt_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    with Session(engine) as session:
        repo = CreatorAnalogsRepository(session)
        run = repo.persistence.get_run(run_id)
        snapshot = dict(run.snapshot)
        organization_id = run.organization_id
        n03 = raw_payload(repo.latest(run_id, "N03"))
        n04 = raw_payload(repo.latest(run_id, "N04"))
    materials, reads = collect_materials(snapshot, n03, n04)
    source_country = str(snapshot.get("source_country_name") or "")
    limitations = list(ROLE_LIMITATIONS)
    ai = CreatorAnalogsAI()

    first, prompt, usage = await ai.propose_source_role(materials, [], source_country)

    def validate(
        out: SourceRoleProposalOut, citations: list[PublicCitation]
    ) -> SourceCreatorRolePayload:
        return validate_role_proposal(
            out,
            materials,
            citations,
            revision=1,
            now=now_utc(),
            reads=reads,
            limitations=limitations,
        )

    payload = validate(first, [])
    hashes: dict[uuid.UUID, str | None] = {}
    searches = 0
    if payload.status == "proposed" and payload.creator_name:
        request = build_profile_request(
            payload.creator_name,
            str(snapshot.get("source_country_code") or ""),
            source_country,
            str(snapshot.get("source_language_code") or "") or None,
        )
        try:
            result = (await OpenAIWebSearchClient(max_calls=1).search_many([request]))[
                0
            ]
        except AppError as exc:
            result = exc
        if isinstance(result, WebSearchResult):
            searches = 1
            citations, hashes = _persist_citations(user_id, organization_id, result)
            if citations:
                second, prompt, usage2 = await ai.propose_source_role(
                    materials, citations, source_country
                )
                usage = {k: usage[k] + usage2[k] for k in usage}
                proposal = validate(second, citations)
                if proposal.status == "proposed":
                    payload = proposal
            else:
                limitations.append("Public profile search returned no usable sources.")
        else:
            limitations.append(f"Public profile search unavailable: {result.code}")

    with Session(engine) as session:
        repo = CreatorAnalogsRepository(session)
        revision = previous_revision(repo.latest(run_id, NODE_SOURCE_ROLE)) + 1
        payload = payload.model_copy(
            update={"revision": revision, "access_limitations": limitations}
        )
        refs: list[EvidenceRef] = [
            source_record_ref(e.source_record_id, hashes.get(e.source_record_id))
            for e in payload.evidence
            if e.source_record_id is not None
        ]
        repo.save_job_artifact(
            attempt_id,
            payload.model_dump(mode="json"),
            SCHEMA_ROLE,
            refs,
            [],
            provider=settings.AI_PROVIDER,
            model_version=settings.AI_MODEL,
            prompt_id=prompt.prompt_id,
            prompt_hash=prompt.content_hash,
            usage={"search_calls": searches, "llm": usage},
        )
