"""Bounded deterministic services backing N16 render preflight and N22 media QA."""

from __future__ import annotations

import asyncio
import hashlib
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sqlmodel import Session, col, select

from app.core.config import settings
from app.core.exceptions import AppError
from app.infrastructure.generate_video import probe_media
from app.infrastructure.storage import get_storage_service
from app.infrastructure.workflows.campaign_generation.artifacts import (
    AssetRightsAttestation,
    EditDecisionList,
    NormalizedBox,
)
from app.infrastructure.workflows.campaign_generation.nodes.validation_contracts import (
    RenderPreflightResult,
    TechnicalRenderQAResult,
    ValidationCheck,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)
from app.modules.assets.enums import AssetKind, AssetProcessingStatus
from app.modules.assets.models import Asset
from app.modules.campaign.models import Campaign
from app.modules.organization.enums import DeletionState
from app.modules.organization.models import Organization

ALLOWED_MEDIA_OPERATIONS = frozenset(
    {"keep", "trim", "reorder", "overlay", "caption", "mask", "crop", "end_card"}
)
BLACK_DETECT_MIN_DURATION_S = 2.0
BLACK_DETECT_PIXEL_THRESHOLD = 0.1
FREEZE_DETECT_MIN_DURATION_S = 2.0
FREEZE_DETECT_NOISE_DB = -50
# Product rule: localized text keeps the source's own font/outline/colour, so a
# cover-box fallback is a quality finding. Flip to True to make it block export.
TEXT_EDIT_FALLBACK_BLOCKS = False


def render_asset_id(payload: object) -> str | None:
    """Rendered MP4 id from an N21/N24 payload (``video.asset_id`` contract)."""
    if not isinstance(payload, dict):
        return None
    video = payload.get("video")
    if isinstance(video, dict) and video.get("asset_id"):
        return str(video["asset_id"])
    for key in ("video_asset_id", "revised_video_asset_id"):
        if payload.get(key):
            return str(payload[key])
    return None


def _box_inside(box: NormalizedBox, safe_zone: NormalizedBox) -> bool:
    return (
        box.x >= safe_zone.x
        and box.y >= safe_zone.y
        and box.x + box.width <= safe_zone.x + safe_zone.width
        and box.y + box.height <= safe_zone.y + safe_zone.height
    )


def text_edit_style_check(
    summary: object,
) -> tuple[ValidationCheck | None, str | None]:
    """N22 check on how the render localized on-screen text.

    Returns (check, finding_message). No check for payloads without a summary
    (older runs) or without replacements. The finding is a non-blocking
    warning unless TEXT_EDIT_FALLBACK_BLOCKS is set.
    """
    if not isinstance(summary, dict):
        return None, None
    total = int(summary.get("replacements_total") or 0)
    if total <= 0:
        return None, None
    aleph = int(summary.get("aleph_erase_plate") or 0)
    boxes = int(summary.get("cover_box") or 0)
    if boxes <= 0:
        return (
            ValidationCheck(
                key="text_edit_style",
                status="passed",
                message=f"All {total} text replacement(s) kept the source's own "
                "lettering (aleph_erase_plate).",
            ),
            None,
        )
    codes = [str(c) for c in summary.get("skipped_reason_codes") or []]
    why = (
        "reasons: " + ", ".join(codes)
        if codes
        else "the Aleph text edit was not used or reported no failure"
    )
    code = "text_edit_mixed_methods" if aleph > 0 else "text_replacement_cover_box"
    message = (
        f"{code}: {boxes} of {total} text replacement(s) fell back to an opaque "
        f"cover box in a fixed font ({why})."
    )[:500]
    return (
        ValidationCheck(key="text_edit_style", status="warning", message=message),
        message,
    )


class CampaignMediaValidationService:
    """Resolve organization-owned assets and validate media in bounded temp files."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _active_scope(
        self, state: CampaignGenerationState
    ) -> tuple[Organization | None, Campaign | None]:
        generation_input = state.get("generation_input")
        if generation_input is None:
            return None, None
        organization = self.session.get(Organization, generation_input.organization_id)
        campaign = self.session.exec(
            select(Campaign).where(
                col(Campaign.id) == generation_input.campaign_id,
                col(Campaign.organization_id) == generation_input.organization_id,
            )
        ).first()
        if organization is None or organization.deletion_state != DeletionState.ACTIVE:
            return None, None
        if campaign is None:
            return organization, None
        return organization, campaign

    async def preflight_render(
        self, state: CampaignGenerationState
    ) -> RenderPreflightResult:
        organization, campaign = self._active_scope(state)
        checks: list[ValidationCheck] = []
        blockers: list[str] = []
        warnings: list[str] = []
        if organization is None or campaign is None:
            return RenderPreflightResult(
                status="blocked",
                blockers=["The campaign or active organization could not be verified."],
                checks=[
                    ValidationCheck(
                        key="campaign_scope",
                        status="failed",
                        message="Campaign ownership or organization status is invalid.",
                    )
                ],
            )
        checks.append(
            ValidationCheck(
                key="campaign_scope",
                status="passed",
                message="Campaign belongs to the active organization.",
            )
        )

        outputs = state.get("node_outputs", {})
        # After the single N18 revision, preflight checks the revised plan.
        revised = outputs.get("N18", {}).get("revised_edit")
        edit_payload = (
            revised if isinstance(revised, dict) and revised else outputs.get("N15")
        )
        if edit_payload is None:
            return RenderPreflightResult(
                status="blocked",
                checks=checks,
                blockers=["A persisted edit plan is required before render preflight."],
            )
        try:
            raw_plan = edit_payload.get("edit_decision_list", edit_payload)
            plan = EditDecisionList.model_validate(raw_plan)
        except Exception:
            return RenderPreflightResult(
                status="blocked",
                checks=checks
                + [
                    ValidationCheck(
                        key="edit_plan_schema",
                        status="failed",
                        message="The persisted edit plan does not match the supported schema.",
                    )
                ],
                blockers=["The edit plan is invalid or unsupported."],
            )

        asset_ids = {scene.source_asset_id for scene in plan.scenes}
        if plan.end_card_asset_id is not None:
            asset_ids.add(plan.end_card_asset_id)
        assets = {
            asset.id: asset
            for asset in self.session.exec(
                select(Asset).where(
                    col(Asset.id).in_(asset_ids),
                    col(Asset.organization_id) == organization.id,
                )
            ).all()
        }
        if set(assets) != asset_ids:
            blockers.append(
                "One or more edit-plan assets are missing or outside the organization."
            )
            checks.append(
                ValidationCheck(
                    key="asset_ownership",
                    status="failed",
                    message="Every source and end-card asset must belong to this organization.",
                )
            )
        else:
            checks.append(
                ValidationCheck(
                    key="asset_ownership",
                    status="passed",
                    message="All referenced assets belong to the organization.",
                )
            )

        for asset in assets.values():
            if asset.processing_status != AssetProcessingStatus.READY:
                blockers.append(f"Asset {asset.id} is not ready for rendering.")
            if asset.kind not in {AssetKind.VIDEO, AssetKind.PHOTO, AssetKind.LOGO}:
                blockers.append(f"Asset {asset.id} has an unsupported render kind.")

        text_scenes = [
            scene for scene in plan.scenes if scene.operation in {"overlay", "caption"}
        ]
        for scene in plan.scenes:
            if scene.operation not in ALLOWED_MEDIA_OPERATIONS:
                blockers.append("The edit plan contains an unsupported operation.")
            if scene.operation in {"overlay", "caption"} and (
                not scene.overlay_text or scene.overlay_box is None
            ):
                blockers.append(
                    "Overlay and caption operations require text and a normalized layout box."
                )
            if scene.audio_action == "unknown":
                blockers.append("Every scene requires an explicit audio action.")
            asset = assets.get(scene.source_asset_id)
            if asset is None:
                continue
            if asset.duration is None and asset.kind == AssetKind.VIDEO:
                warnings.append(f"Source duration is unknown for asset {asset.id}.")
            elif (
                asset.duration is not None
                and scene.source_out_ms > asset.duration * 1000
            ):
                blockers.append(
                    f"A scene range exceeds source asset {asset.id} bounds."
                )

        replacement_problems: list[str] = []
        replacement_count = 0
        for index, scene in enumerate(plan.scenes):
            duration = scene.source_out_ms - scene.source_in_ms
            for r_index, replacement in enumerate(scene.text_replacements):
                replacement_count += 1
                where = f"Scene {index} text replacement {r_index}"
                box = replacement.box
                if (
                    box.width <= 0
                    or box.height <= 0
                    or box.x + box.width > 1.0
                    or box.y + box.height > 1.0
                ):
                    replacement_problems.append(f"{where} box leaves the canvas.")
                if not replacement.text.strip():
                    replacement_problems.append(f"{where} has empty localized text.")
                if replacement.start_ms >= duration or replacement.end_ms > duration:
                    replacement_problems.append(
                        f"{where} window {replacement.start_ms}-{replacement.end_ms} ms "
                        f"is outside the {duration} ms scene."
                    )
        if replacement_count:
            blockers.extend(replacement_problems)
            checks.append(
                ValidationCheck(
                    key="text_replacements",
                    status="failed" if replacement_problems else "passed",
                    message=(
                        "; ".join(replacement_problems)[:1000]
                        if replacement_problems
                        else f"{replacement_count} in-place text replacement(s) have "
                        "in-canvas boxes, in-scene windows and non-empty text; the "
                        "compiler fits them deterministically with the pinned font."
                    ),
                )
            )

        if text_scenes:
            # Integration decision (razvan, 2026-12-12): no pre-render text
            # measurement service exists; overflow is checked on the rendered
            # MP4 by N22/N23 and the human final review, so this is a warning.
            warnings.append(
                "Text overlay overflow is not measured before render; verify in technical/semantic QA."
            )
            checks.append(
                ValidationCheck(
                    key="font_and_text_measurement",
                    status="warning",
                    message="Font availability and rendered text overflow will be verified after render.",
                )
            )
        else:
            checks.append(
                ValidationCheck(
                    key="font_and_text_measurement",
                    status="passed",
                    message="The edit plan contains no text overlays requiring font measurement.",
                )
            )
        if any(scene.audio_action == "unknown" for scene in plan.scenes):
            checks.append(
                ValidationCheck(
                    key="voice_and_audio_plan",
                    status="unknown",
                    message="One or more scene audio actions have not been specified.",
                )
            )
        else:
            checks.append(
                ValidationCheck(
                    key="voice_and_audio_plan",
                    status="passed",
                    message="Every scene has an explicit audio action.",
                )
            )

        ordered = sorted(plan.scenes, key=lambda scene: scene.output_start_ms)
        cursor = 0
        for scene in ordered:
            if scene.output_start_ms < cursor:
                blockers.append("Edit-plan output scenes overlap.")
            elif scene.output_start_ms > cursor:
                blockers.append("Edit-plan output timeline has a gap.")
            cursor = max(
                cursor,
                scene.output_start_ms + scene.source_out_ms - scene.source_in_ms,
            )
        checks.append(
            ValidationCheck(
                key="source_and_output_bounds",
                status="failed" if blockers else "passed",
                message=(
                    "Edit-plan source ranges and output timing were checked."
                    if not blockers
                    else "One or more asset or timeline bounds need correction."
                ),
            )
        )

        placement = outputs.get("N11", {})
        placement_status = placement.get("status")
        selected_placement = placement.get("placement")
        if placement_status != "verified" or not selected_placement:
            # Integration decision: campaigns do not yet capture a platform or
            # placement, so N11 is "unverified" for every run. Render against
            # the conservative safe zone and surface it instead of blocking.
            warnings.append(
                "Selected placement rules are missing or unverified; a conservative safe zone applies."
            )
            checks.append(
                ValidationCheck(
                    key="placement_rules",
                    status="unknown",
                    message="Placement readiness cannot be claimed without verified selected rules.",
                )
            )
        else:
            placement_blocker_count = len(blockers)
            current_rule_version = placement.get("rule_set_version")
            if (
                not plan.placement_rule_version
                or current_rule_version != plan.placement_rule_version
            ):
                blockers.append(
                    "Edit plan placement rules do not match the currently verified rule-set version."
                )
                checks.append(
                    ValidationCheck(
                        key="placement_rule_version",
                        status="failed",
                        message="The edit plan must be regenerated for the current placement rule-set version.",
                    )
                )
            else:
                checks.append(
                    ValidationCheck(
                        key="placement_rule_version",
                        status="passed",
                        message="Edit plan and selected placement use the same verified rule-set version.",
                    )
                )
            safe_zones: list[NormalizedBox] = []
            raw_constraints = placement.get("constraints", [])
            if isinstance(raw_constraints, list):
                for constraint in raw_constraints:
                    if not isinstance(constraint, dict):
                        continue
                    raw_safe_zone = constraint.get("safe_zone")
                    if not isinstance(raw_safe_zone, dict):
                        continue
                    try:
                        safe_zones.append(NormalizedBox.model_validate(raw_safe_zone))
                    except Exception:
                        continue
            text_scenes = [
                scene
                for scene in plan.scenes
                if scene.operation in {"overlay", "caption"}
                and scene.overlay_box is not None
            ]
            if text_scenes and not safe_zones:
                blockers.append(
                    "Text layout cannot be checked because the selected placement has no structured safe-zone data."
                )
                checks.append(
                    ValidationCheck(
                        key="text_safe_zone",
                        status="unknown",
                        message="No machine-readable safe zone is available for text overlays.",
                    )
                )
            elif text_scenes:
                outside_safe_zone = any(
                    not any(
                        _box_inside(scene.overlay_box, safe_zone)
                        for safe_zone in safe_zones
                    )
                    for scene in text_scenes
                )
                if outside_safe_zone:
                    blockers.append(
                        "One or more text overlays extend outside all verified placement safe zones."
                    )
                checks.append(
                    ValidationCheck(
                        key="text_safe_zone",
                        status="failed" if outside_safe_zone else "passed",
                        message=(
                            "Text overlays extend outside the verified safe zones."
                            if outside_safe_zone
                            else "Text overlays fit within a verified placement safe zone."
                        ),
                    )
                )
            # In-place replacements must cover the source text wherever it is,
            # so a box outside the safe zone is advisory only, never a blocker.
            replacement_boxes = [
                replacement.box
                for scene in plan.scenes
                for replacement in scene.text_replacements
            ]
            if replacement_boxes and safe_zones:
                outside = sum(
                    1
                    for box in replacement_boxes
                    if not any(_box_inside(box, zone) for zone in safe_zones)
                )
                if outside:
                    warnings.append(
                        f"{outside} in-place text replacement(s) sit outside the "
                        "placement safe zone because the source text does."
                    )
                checks.append(
                    ValidationCheck(
                        key="text_replacement_safe_zone",
                        status="warning" if outside else "passed",
                        message=(
                            f"{outside} replacement box(es) follow source text outside "
                            "the safe zone (advisory; not a blocker)."
                            if outside
                            else "Text replacement boxes fit within a placement safe zone."
                        ),
                    )
                )
            checks.append(
                ValidationCheck(
                    key="placement_rules",
                    status=(
                        "failed"
                        if len(blockers) > placement_blocker_count
                        else "passed"
                    ),
                    message="Selected placement rules and structured layout constraints were checked.",
                )
            )

        raw_rights = outputs.get("N01", {}).get("rights_attestations", [])
        try:
            rights = [
                AssetRightsAttestation.model_validate(item) for item in raw_rights
            ]
        except Exception:
            rights = []
        rights_by_asset = {item.asset_id: item for item in rights}
        now = datetime.now(UTC)
        rights_valid = asset_ids.issubset(rights_by_asset) and all(
            rights_by_asset[asset_id].asset_checksum == assets[asset_id].checksum
            and rights_by_asset[asset_id].attested_by_user_id == organization.user_id
            and rights_by_asset[asset_id].attested_at.utcoffset() is not None
            and rights_by_asset[asset_id].attested_at <= now
            for asset_id in asset_ids
            if asset_id in assets and asset_id in rights_by_asset
        )
        org_owned_ready = set(assets) == asset_ids and all(
            asset.processing_status == AssetProcessingStatus.READY
            for asset in assets.values()
        )
        if not rights_valid and org_owned_ready:
            # Integration decision: assets the organization uploaded itself
            # (ownership verified above) are not blocked for a missing explicit
            # attestation; this stays a visible warning for the final reviewer.
            warnings.append(
                "No explicit rights attestation; source assets are organization uploads."
            )
            checks.append(
                ValidationCheck(
                    key="asset_rights",
                    status="warning",
                    message="Assets are organization-owned uploads without an explicit rights attestation.",
                )
            )
        elif not rights_valid:
            blockers.append("Required source-asset rights attestations are missing.")
            checks.append(
                ValidationCheck(
                    key="asset_rights",
                    status="unknown",
                    message="Rights status must be supplied and confirmed before rendering.",
                )
            )
        else:
            checks.append(
                ValidationCheck(
                    key="asset_rights",
                    status="passed",
                    message="Rights attestations were supplied for preflight.",
                )
            )

        return RenderPreflightResult(
            status="blocked" if blockers else "ready",
            checks=checks,
            blockers=list(dict.fromkeys(blockers)),
            warnings=list(dict.fromkeys(warnings)),
            selected_placement=selected_placement,
            source_asset_ids=sorted(asset_ids, key=str),
            planned_operations=[scene.operation for scene in plan.scenes],
        )

    async def validate_render_technically(
        self, state: CampaignGenerationState
    ) -> TechnicalRenderQAResult:
        outputs = state.get("node_outputs", {})
        raw_asset_id = next(
            (
                candidate
                for name in ("N24", "N21")
                if (candidate := render_asset_id(outputs.get(name))) is not None
            ),
            None,
        )
        generation_input = state.get("generation_input")
        if generation_input is None or raw_asset_id is None:
            return TechnicalRenderQAResult(
                status="unavailable",
                checks=[
                    ValidationCheck(
                        key="render_asset",
                        status="unknown",
                        message="No persisted render asset is available for technical QA.",
                    )
                ],
                warnings=["Technical QA requires a persisted MP4 asset ID."],
            )

        try:
            asset_id = UUID(str(raw_asset_id))
        except ValueError:
            return TechnicalRenderQAResult(
                status="unavailable",
                checks=[
                    ValidationCheck(
                        key="render_asset",
                        status="failed",
                        message="Render asset reference is invalid.",
                    )
                ],
                warnings=["The render asset reference could not be resolved."],
            )

        asset = self.session.exec(
            select(Asset).where(
                col(Asset.id) == asset_id,
                col(Asset.organization_id) == generation_input.organization_id,
                col(Asset.kind) == AssetKind.VIDEO,
            )
        ).first()
        if (
            asset is None
            or asset.processing_status != AssetProcessingStatus.READY
            or asset.size > settings.ASSET_MAX_UPLOAD_BYTES
        ):
            return TechnicalRenderQAResult(
                status="failed",
                video_asset_id=asset_id,
                video_checksum=asset.checksum if asset is not None else "unavailable",
                full_decode_passed=False,
                duration_ms=asset.duration * 1000 if asset and asset.duration else 0,
                width=asset.width or 0 if asset else 0,
                height=asset.height or 0 if asset else 0,
                checks=[
                    ValidationCheck(
                        key="render_asset_scope",
                        status="failed",
                        message="Render asset is missing, unready, oversized, or outside the organization.",
                    )
                ],
                critical_issues=["Render asset cannot be safely processed."],
            )

        organization = self.session.get(Organization, generation_input.organization_id)
        if organization is None or organization.deletion_state != DeletionState.ACTIVE:
            return TechnicalRenderQAResult(
                status="failed",
                video_asset_id=asset_id,
                video_checksum=asset.checksum if asset is not None else "unavailable",
                full_decode_passed=False,
                duration_ms=asset.duration * 1000 if asset and asset.duration else 0,
                width=(asset.width or 0) if asset else 0,
                height=(asset.height or 0) if asset else 0,
                checks=[
                    ValidationCheck(
                        key="organization_scope",
                        status="failed",
                        message="The organization is not active for media processing.",
                    )
                ],
                critical_issues=["Organization is inactive."],
            )

        data = await get_storage_service().download_bytes(key=asset.storage_key)
        if (
            len(data) != asset.size
            or hashlib.sha256(data).hexdigest() != asset.checksum
        ):
            return TechnicalRenderQAResult(
                status="failed",
                video_asset_id=asset.id,
                video_checksum=asset.checksum,
                full_decode_passed=False,
                duration_ms=asset.duration * 1000 if asset.duration else 0,
                width=asset.width or 0,
                height=asset.height or 0,
                checks=[
                    ValidationCheck(
                        key="render_asset_checksum",
                        status="failed",
                        message="Stored render bytes do not match the asset checksum or size.",
                    )
                ],
                critical_issues=["Render asset integrity validation failed."],
            )

        with tempfile.TemporaryDirectory(prefix="campaign-qa-") as temp_dir:
            media_path = Path(temp_dir) / "render.mp4"
            await asyncio.to_thread(media_path.write_bytes, data)
            await asyncio.to_thread(media_path.chmod, 0o600)
            try:
                probe = await probe_media(
                    media_path,
                    timeout_s=min(30.0, settings.CAMPAIGN_QA_TIMEOUT_SECONDS),
                )
                (
                    decode_ok,
                    black_frame_detected,
                    frozen_frame_detected,
                ) = await _full_decode(
                    media_path, timeout_s=settings.CAMPAIGN_QA_TIMEOUT_SECONDS
                )
            except Exception:
                return TechnicalRenderQAResult(
                    status="failed",
                    video_asset_id=asset.id,
                    video_checksum=asset.checksum,
                    full_decode_passed=False,
                    duration_ms=asset.duration * 1000 if asset.duration else 0,
                    width=asset.width or 0,
                    height=asset.height or 0,
                    checks=[
                        ValidationCheck(
                            key="full_decode",
                            status="failed",
                            message="Probe or full media decode failed.",
                        )
                    ],
                    critical_issues=["Rendered media could not be fully decoded."],
                )

        if not probe.has_video or probe.video is None:
            return TechnicalRenderQAResult(
                status="failed",
                video_asset_id=asset.id,
                video_checksum=asset.checksum,
                full_decode_passed=decode_ok,
                duration_ms=probe.duration_ms or 0,
                width=probe.video.width if probe.video else 0,
                height=probe.video.height if probe.video else 0,
                checks=[
                    ValidationCheck(
                        key="video_stream",
                        status="failed",
                        message="Rendered output has no decodable video stream.",
                    )
                ],
                critical_issues=["Video stream is missing."],
            )

        if asset.mime != "video/mp4":
            mime_check = ValidationCheck(
                key="output_mime",
                status="failed",
                message="The final rendered asset must be stored as video/mp4.",
            )
        else:
            mime_check = ValidationCheck(
                key="output_mime",
                status="passed",
                message="The final rendered asset is stored as video/mp4.",
            )
        video_duration = probe.video.duration_ms or probe.duration_ms
        audio_duration = probe.audio.duration_ms if probe.audio else None
        drift = (
            abs(video_duration - audio_duration)
            if video_duration is not None and audio_duration is not None
            else None
        )
        critical: list[str] = []
        checks = [
            ValidationCheck(
                key="full_decode",
                status="passed" if decode_ok else "failed",
                message="Full output decode completed."
                if decode_ok
                else "Full output decode failed.",
            ),
            ValidationCheck(
                key="video_stream",
                status="passed",
                message="Output contains a video stream with nonzero dimensions."
                if probe.video.width > 0 and probe.video.height > 0
                else "Video stream dimensions are invalid.",
            ),
            mime_check,
            ValidationCheck(
                key="black_frames",
                status=("warning" if black_frame_detected else "passed"),
                message=(
                    "FFmpeg detected a sustained black segment; review the cited frames."
                    if black_frame_detected
                    else "No sustained black segment was detected."
                ),
            ),
            ValidationCheck(
                key="frozen_frames",
                status=("warning" if frozen_frame_detected else "passed"),
                message=(
                    "FFmpeg detected a sustained frozen segment; review the cited frames."
                    if frozen_frame_detected
                    else "No sustained frozen segment was detected."
                ),
            ),
        ]
        if asset.mime != "video/mp4":
            critical.append("Rendered asset MIME type is not video/mp4.")
        if not decode_ok:
            critical.append("Full output decode failed.")
        if probe.video.width <= 0 or probe.video.height <= 0:
            critical.append("Video stream dimensions are invalid.")
        placement = outputs.get("N11", {})
        placement_unverified = placement.get("status") != "verified"
        # X10: an untouched passthrough keeps the source's own shape; placement
        # aspect/duration mismatches are reviewer warnings, not QA failures.
        passthrough = any(
            (outputs.get(node) or {}).get("video_asset_id") == str(asset_id)
            and ((outputs.get(node) or {}).get("render") or {}).get("passthrough")
            is True
            for node in ("N21", "N24")
        )
        placement_warnings: list[str] = []
        if placement_unverified:
            # Same integration decision as N16: campaigns do not capture a
            # platform/placement yet, so this is surfaced as a warning (check
            # "unknown") and left to the human final review, not a QA failure.
            checks.append(
                ValidationCheck(
                    key="placement_requirements",
                    status="unknown",
                    message="Aspect and duration requirements cannot be checked without verified placement rules.",
                )
            )
        else:
            required_ratio = placement.get("aspect_ratio")
            min_duration_ms = placement.get("min_duration_ms")
            max_duration_ms = placement.get("max_duration_ms")
            requirements_valid = (
                isinstance(required_ratio, int | float)
                and required_ratio > 0
                and isinstance(min_duration_ms, int)
                and isinstance(max_duration_ms, int)
                and min_duration_ms > 0
                and max_duration_ms >= min_duration_ms
            )
            if not requirements_valid:
                critical.append(
                    "Verified placement timing/aspect requirements are incomplete."
                )
                checks.append(
                    ValidationCheck(
                        key="placement_requirements",
                        status="unknown",
                        message="The verified rule set lacks usable aspect or duration bounds.",
                    )
                )
            else:
                aspect_ratio = probe.video.width / probe.video.height
                ratio = float(required_ratio) if required_ratio is not None else 0.0
                min_ms = min_duration_ms if isinstance(min_duration_ms, int) else 0
                max_ms = max_duration_ms if isinstance(max_duration_ms, int) else 0
                aspect_ok = abs(aspect_ratio - ratio) <= 0.01
                duration_ok = (
                    probe.duration_ms is not None
                    and min_ms <= probe.duration_ms <= max_ms
                )
                placement_findings = (
                    []
                    if aspect_ok
                    else [
                        "Rendered aspect ratio violates selected placement requirements."
                    ]
                ) + (
                    []
                    if duration_ok
                    else ["Rendered duration violates selected placement requirements."]
                )
                if passthrough:
                    placement_warnings += [
                        f"{f} (untouched passthrough of the source; reviewer decides)"
                        for f in placement_findings
                    ]
                else:
                    critical.extend(placement_findings)
                checks.append(
                    ValidationCheck(
                        key="placement_requirements",
                        status=(
                            "passed"
                            if aspect_ok and duration_ok
                            else "warning"
                            if passthrough
                            else "failed"
                        ),
                        message=(
                            f"Rendered aspect ratio {aspect_ratio:.4f} and duration "
                            f"{probe.duration_ms} ms were checked against verified placement rules."
                        ),
                    )
                )
        if drift is not None:
            checks.append(
                ValidationCheck(
                    key="audio_video_duration_drift",
                    status=(
                        "passed"
                        if drift <= settings.CAMPAIGN_AV_DRIFT_TOLERANCE_MS
                        else "failed"
                    ),
                    message=f"Measured audio/video endpoint drift: {drift} ms.",
                )
            )
            if drift > settings.CAMPAIGN_AV_DRIFT_TOLERANCE_MS:
                critical.append(
                    "Audio/video endpoint drift exceeds the configured tolerance."
                )
        else:
            critical.append("Audio/video endpoint timing could not be measured.")
            checks.append(
                ValidationCheck(
                    key="audio_video_duration_drift",
                    status="unknown",
                    message="Audio or video endpoint duration is unavailable.",
                )
            )
        text_edit_summary = next(
            (
                (outputs.get(node) or {}).get("render", {}).get("text_edit_summary")
                for node in ("N24", "N21")
                if (outputs.get(node) or {}).get("video_asset_id") == str(asset_id)
                and isinstance((outputs.get(node) or {}).get("render"), dict)
            ),
            None,
        )
        style_check, style_finding = text_edit_style_check(text_edit_summary)
        if style_check is not None:
            checks.append(style_check)
        if style_finding is not None and TEXT_EDIT_FALLBACK_BLOCKS:
            critical.append(style_finding)
        return TechnicalRenderQAResult(
            status="failed" if critical else "passed",
            video_asset_id=asset.id,
            video_checksum=asset.checksum,
            full_decode_passed=decode_ok,
            duration_ms=probe.duration_ms or 0,
            width=probe.video.width,
            height=probe.video.height,
            audio_video_drift_ms=drift,
            black_frame_detected=black_frame_detected,
            frozen_frame_detected=frozen_frame_detected,
            checks=checks,
            critical_issues=critical,
            warnings=[
                *placement_warnings,
                *([style_finding] if style_finding else []),
                *(
                    [
                        "Selected placement requirements are unverified; aspect and "
                        "duration were not checked against platform rules."
                    ]
                    if placement_unverified
                    else []
                ),
                *(
                    []
                    if drift is not None
                    else ["Audio/video sync could not be measured."]
                ),
                *(
                    ["Sustained black frames need visual review."]
                    if black_frame_detected
                    else []
                ),
                *(
                    ["Sustained frozen frames need visual review."]
                    if frozen_frame_detected
                    else []
                ),
            ],
        )


async def _full_decode(path: Path, *, timeout_s: float) -> tuple[bool, bool, bool]:
    filters = (
        f"blackdetect=d={BLACK_DETECT_MIN_DURATION_S}:"
        f"pix_th={BLACK_DETECT_PIXEL_THRESHOLD},"
        f"freezedetect=n={FREEZE_DETECT_NOISE_DB}dB:"
        f"d={FREEZE_DETECT_MIN_DURATION_S}"
    )
    try:
        process = await asyncio.create_subprocess_exec(
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-v",
            "error",
            "-threads",
            "1",
            "-i",
            str(path),
            "-vf",
            filters,
            "-f",
            "null",
            "-",
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError as exc:
        raise AppError(
            503, "ffmpeg_not_found", "FFmpeg is unavailable for media QA."
        ) from exc
    try:
        _, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout_s)
    except TimeoutError:
        process.kill()
        await process.wait()
        raise AppError(
            504, "full_decode_timeout", "Full media decode timed out."
        ) from None
    if process.returncode != 0:
        del stderr
        return False, False, False
    diagnostic_output = stderr.decode("utf-8", errors="replace")
    return (
        True,
        "black_start:" in diagnostic_output,
        "freeze_start:" in diagnostic_output,
    )
