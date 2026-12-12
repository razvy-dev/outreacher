import logging
import math
from typing import Literal

from sqlmodel import Session

from app.core.config import settings
from app.core.exceptions import AppError
from app.infrastructure.ai.embeddings import get_embeddings_client
from app.modules.interests.models import InterestEntity, InterestRoleVersion
from app.modules.interests.repository import InterestsRepository
from app.modules.interests.schemas import (
    EmbeddingsRefreshResult,
    InterestMatchCandidate,
    InterestMatchRequest,
    InterestMatchResult,
    InterestMatchSource,
)

logger = logging.getLogger(__name__)

EMBEDDING_BATCH_SIZE = 64
SCORING_VERSION = "equivalence-v1"
# Calibrated 2026-12-12 against the seeded taxonomy fixture: same-entity
# pairs score 0.796-0.930, different-entity pairs 0.292-0.702 (median 0.417)
# with defensible cultural analogs clustering at >= 0.52. Same-entity
# candidates are direct mappings and bypass the threshold; analogs must
# clear it. Recalibrate when the taxonomy or embedding model changes.
ANALOG_SELECTION_THRESHOLD = 0.55
# equivalence-v1 component weights: role 0.5, audience 0.3, seasonality 0.2.
# Audience and seasonality components are unavailable in P0, so the
# quantitative score cannot be computed and the ranking is qualitative.
ROLE_WEIGHT = 0.5
AUDIENCE_WEIGHT = 0.3
SEASONALITY_WEIGHT = 0.2
MISSING_COMPONENTS: list[Literal["audience", "seasonality"]] = [
    "audience",
    "seasonality",
]


def _role_text(entity: InterestEntity, role: InterestRoleVersion) -> str:
    """Deterministic text representation of a country-specific social role."""
    return (
        f"{entity.canonical_name}. "
        f"Social context: {role.social_context} "
        f"Setting: {role.setting} "
        f"Participation: {role.participation} "
        f"Season: {role.season} "
        f"Spend context: {role.spend_context} "
        f"Motivation: {role.motivation}"
    )


class InterestsService:
    def __init__(self, session: Session) -> None:
        self.repository = InterestsRepository(session)

    async def refresh_role_embeddings(self) -> EmbeddingsRefreshResult:
        """Compute and persist role embeddings for the configured model.

        Roles whose embedding is missing or was computed with a different
        model are refreshed; unchanged roles are skipped. Vectors are
        validated for dimension before persisting.
        """
        client = get_embeddings_client()
        model = settings.OPENAI_EMBEDDING_MODEL
        dimensions = settings.OPENAI_EMBEDDING_DIMENSIONS
        pending = self.repository.list_roles_pending_embedding(embedding_model=model)
        refreshed = 0
        for start in range(0, len(pending), EMBEDDING_BATCH_SIZE):
            batch = pending[start : start + EMBEDDING_BATCH_SIZE]
            texts: list[str] = []
            for role in batch:
                entity = self.repository.get_entity(role.entity_id)
                if entity is None:
                    raise AppError(
                        500,
                        "interest_entity_missing",
                        "A role references a missing interest entity.",
                    )
                texts.append(_role_text(entity, role))
            vectors = await client.embed(texts)
            if len(vectors) != len(batch):
                raise AppError(
                    502,
                    "embedding_provider_failure",
                    "The embedding provider returned an unexpected result count.",
                )
            for role, vector in zip(batch, vectors, strict=True):
                if len(vector) != dimensions:
                    raise AppError(
                        502,
                        "embedding_provider_failure",
                        "The embedding provider returned an unexpected dimension.",
                    )
                role.embedding = vector
                role.embedding_model = model
                self.repository.add(role)
                refreshed += 1
        self.repository.session.commit()
        total = self.repository.count_roles()
        result = EmbeddingsRefreshResult(
            refreshed=refreshed,
            skipped=total - refreshed,
            model=model,
            dimensions=dimensions,
        )
        logger.info("Refreshed %s interest role embeddings", refreshed)
        return result

    def match_interests(self, request: InterestMatchRequest) -> InterestMatchResult:
        """Rank target-country equivalents for a source interest (qualitative).

        Deterministic equivalence-v1 scoring over persisted role embeddings.
        Audience and seasonality components are unavailable in P0, so only the
        role component is scored and the ranking is explicitly qualitative;
        the quantitative threshold is applied only to this labeled mode as a
        provisional no-match cutoff.
        """
        source_country = request.source_country_code.upper()
        target_country = request.target_country_code.upper()
        entity = self.repository.get_entity(request.source_entity_id)
        if entity is None:
            raise AppError(404, "interest_not_found", "Interest entity not found.")
        source_role = self.repository.get_role(
            entity_id=entity.id, country_code=source_country
        )
        if source_role is None:
            raise AppError(
                404,
                "interest_role_not_found",
                "The interest has no role in the source country.",
            )
        if source_role.embedding is None:
            raise AppError(
                409,
                "embeddings_not_ready",
                "Refresh interest role embeddings before matching.",
            )

        target_terms = {
            term.entity_id: term
            for term in self.repository.get_entity_terms(
                entity_id=entity.id, country_code=target_country
            )
        }
        candidates: list[InterestMatchCandidate] = []
        for role, target_entity in self.repository.list_roles_for_country(
            country_code=target_country
        ):
            if role.embedding is None or len(role.embedding) != len(
                source_role.embedding or []
            ):
                continue
            similarity = _clamped_cosine(
                source_role.embedding or [], role.embedding or []
            )
            term = target_terms.get(role.entity_id)
            same_entity = role.entity_id == entity.id
            score = similarity
            # Same-entity candidates are direct mappings and bypass the
            # analog threshold; different-entity candidates are cultural
            # analogs and must clear it (calibrated, see constant).
            selected = same_entity or score >= ANALOG_SELECTION_THRESHOLD
            if same_entity and term is not None:
                reason = (
                    "Same entity with an explicit target-country alias "
                    f"({term.term}); role similarity from stored embeddings."
                )
            elif same_entity:
                reason = "Same entity with a target-country role; role similarity."
            elif term is not None:
                reason = (
                    "Explicit target-country alias of the source entity; "
                    "role similarity from stored embeddings."
                )
            else:
                reason = "Role similarity from stored embeddings."
            if not selected:
                reason = (
                    "Below the calibrated analog threshold "
                    f"({ANALOG_SELECTION_THRESHOLD}). {reason}"
                )
            candidates.append(
                InterestMatchCandidate(
                    entity_id=target_entity.id,
                    canonical_name=target_entity.canonical_name,
                    role_id=role.id,
                    country_code=target_country,
                    same_entity=same_entity,
                    match_kind="same_entity" if same_entity else "analog",
                    exact_alias=term.term if term is not None else None,
                    role_similarity=round(similarity, 4),
                    score=round(score, 4),
                    selected=selected,
                    missing_components=MISSING_COMPONENTS,
                    evidence_ids=list(role.evidence_ids),
                    reason=reason,
                )
            )
        # Rank by score desc, tie-break by stable entity ID (spec §6.2).
        candidates.sort(key=lambda item: (-item.score, item.entity_id))
        selected_any = any(item.selected for item in candidates)
        if not selected_any and candidates:
            for item in candidates:
                item.reason = f"No target equivalent met the threshold. {item.reason}"
        return InterestMatchResult(
            source=InterestMatchSource(
                entity_id=entity.id,
                canonical_name=entity.canonical_name,
                country_code=source_country,
                role_id=source_role.id,
            ),
            target_country_code=target_country,
            scoring_version=SCORING_VERSION,
            embedding_model=settings.OPENAI_EMBEDDING_MODEL,
            score_mode="qualitative",
            threshold=ANALOG_SELECTION_THRESHOLD,
            no_match=not selected_any,
            missing_components=MISSING_COMPONENTS,
            applied_weights={
                "role": 1.0,
                "audience": 0.0,
                "seasonality": 0.0,
            },
            candidates=candidates[: request.limit],
        )


def _clamped_cosine(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    dot = math.fsum(a * b for a, b in zip(left, right, strict=True))
    norm_left = math.sqrt(math.fsum(a * a for a in left))
    norm_right = math.sqrt(math.fsum(b * b for b in right))
    if norm_left == 0.0 or norm_right == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_left * norm_right)))
