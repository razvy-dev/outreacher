# ruff: noqa: T201
"""Rebuild organization-knowledge and interest-role embeddings in-process.

Usage (from /app in the backend container):
    uv run python scripts/reindex_embeddings.py [--campaign-id UUID] [--query TEXT]
"""

import argparse
import asyncio
import uuid

from sqlmodel import Session, col, select

from app.core.database import engine
from app.modules.campaign.models import Campaign
from app.modules.interests.models import InterestRoleVersion
from app.modules.interests.schemas import InterestMatchRequest
from app.modules.interests.service import InterestsService
from app.modules.organization.models import Organization
from app.modules.organization_knowledge.schemas import OrganizationKnowledgeQuestion
from app.modules.organization_knowledge.service import OrganizationKnowledgeService
from app.modules.users.models import User

DEFAULT_CAMPAIGN_ID = "4eeaeb20-f6ee-4d64-8f8f-9e1ffbea55eb"


async def main(campaign_id: uuid.UUID, query: str) -> None:
    with Session(engine) as session:
        campaign = session.get(Campaign, campaign_id)
        if campaign is None:
            raise SystemExit(f"Campaign {campaign_id} not found")
        organization = session.get(Organization, campaign.organization_id)
        assert organization is not None
        user = session.get(User, organization.user_id)
        assert user is not None
        print(f"organization: {organization.id}")

        roles = await InterestsService(session).refresh_role_embeddings()
        print(f"interest roles: {roles.model_dump()}")

        service = OrganizationKnowledgeService(session)
        status = await service.refresh(organization.id, user)
        print(f"knowledge status: {status.model_dump(mode='json')}")

        result = await service.search(
            organization.id, OrganizationKnowledgeQuestion(question=query), user
        )
        for cite in result.citations[:5]:
            print(f"  {cite.score:.3f} {cite.source_title} :: {cite.excerpt[:140]!r}")

        interests = InterestsService(session)
        pair = session.exec(
            select(InterestRoleVersion.entity_id, InterestRoleVersion.country_code)
            .where(col(InterestRoleVersion.embedding).is_not(None))
            .limit(1)
        ).first()
        if pair is not None:
            match = interests.match_interests(
                InterestMatchRequest(
                    source_entity_id=pair[0],
                    source_country_code=pair[1],
                    target_country_code="DE" if pair[1] != "DE" else "RO",
                )
            )
            print(f"match: {match.model_dump(mode='json')}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--campaign-id", default=DEFAULT_CAMPAIGN_ID)
    parser.add_argument("--query", default="early bird tickets beach festival dates")
    args = parser.parse_args()
    asyncio.run(main(uuid.UUID(args.campaign_id), args.query))
