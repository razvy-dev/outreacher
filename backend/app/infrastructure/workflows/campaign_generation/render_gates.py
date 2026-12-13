"""Pure render-routing predicates (minimal-change localization, WP3).

Every function reads ``node_outputs`` only (no extra state keys), so it gives the
same answer after a resume hydrates ``node_outputs`` from artifacts. Missing or
malformed keys read as "no voiceover" and "not no-change": the run then renders
normally and adds no voice.

Contracts read (see docs/plans/sebi/minimal-change-localization-plan.md):

- C1 ``node_outputs["N03"]``: ``speech_segments[i].speech_kind``,
  ``music_present``, ``lyrics_present``.
- C2 ``node_outputs["N15"]["edit_rules"]``: ``no_change`` and
  ``audio_plan.voiceover_required``; ``node_outputs["N14"]``:
  ``voiceover_required``, ``voiceover_text`` / ``voiceover_script``.

``voice_mode`` is the single VideoGen seam: a later ``"dub_video"`` value would
route N17/N18 to a dub node instead of N19.
"""

from __future__ import annotations

from typing import Any, Literal

from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

_SCRIPT_KEYS = ("voiceover_text", "voiceover_script")


def _out(state: CampaignGenerationState, node_id: str) -> dict[str, Any]:
    value = (state.get("node_outputs") or {}).get(node_id)
    return value if isinstance(value, dict) else {}


def _edit_rules(state: CampaignGenerationState) -> dict[str, Any]:
    value = _out(state, "N15").get("edit_rules")
    return value if isinstance(value, dict) else {}


def audio_plan(state: CampaignGenerationState) -> dict[str, Any]:
    """``N15.edit_rules.audio_plan``; ``{}`` when absent."""
    value = _edit_rules(state).get("audio_plan")
    return value if isinstance(value, dict) else {}


def _segment_kind(segment: Any) -> str:
    kind = segment.get("speech_kind") if isinstance(segment, dict) else None
    return kind if isinstance(kind, str) and kind else "unknown"


def source_has_singing(state: CampaignGenerationState) -> bool:
    """Singing anywhere in the source (D4/D5).

    True when any segment is ``singing``, ``lyrics_present`` is set, or music is
    present and every segment kind is ``unknown`` (a legacy N03 payload without
    ``speech_kind`` counts as unknown; so does music with no speech segment).
    """
    n03 = _out(state, "N03")
    raw = n03.get("speech_segments")
    segments = raw if isinstance(raw, list) else []
    if n03.get("lyrics_present") is True:
        return True
    if any(_segment_kind(s) == "singing" for s in segments):
        return True
    return n03.get("music_present") is True and all(
        _segment_kind(s) == "unknown" for s in segments
    )


def voiceover_script(state: CampaignGenerationState) -> str | None:
    """Stripped N14 voiceover script, else ``None``."""
    n14 = _out(state, "N14")
    for key in _SCRIPT_KEYS:
        value = n14.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def voiceover_needed(state: CampaignGenerationState) -> bool:
    """D5: the audio plan wants a voice, a script exists and nothing is sung."""
    return (
        audio_plan(state).get("voiceover_required") is True
        and _out(state, "N14").get("voiceover_required") is not False
        and voiceover_script(state) is not None
        and not source_has_singing(state)
    )


def voiceover_skip_reason(state: CampaignGenerationState) -> str:
    """First reason a voiceover is not produced; ``""`` when it is needed."""
    if voiceover_needed(state):
        return ""
    if source_has_singing(state):
        return "source_audio_is_music"
    if (
        audio_plan(state).get("voiceover_required") is not True
        or _out(state, "N14").get("voiceover_required") is False
    ):
        return "not_required_by_audio_plan"
    return "no_script"


def voice_mode(state: CampaignGenerationState) -> Literal["none", "tts_mix"]:
    """VideoGen seam (D13): ``"tts_mix"`` routes through N19, ``"none"`` skips it."""
    return "tts_mix" if voiceover_needed(state) else "none"


def is_no_change(state: CampaignGenerationState) -> bool:
    """Passthrough render: nothing replaced and no voice added."""
    return _edit_rules(state).get("no_change") is True and not voiceover_needed(state)
