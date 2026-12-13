"""Collect the campaign materials the source creator role is read from (pure)."""

import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Literal

from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
)
from app.modules.creator_analogs.schemas import MaterialRead

MaterialKind = Literal[
    "copy",
    "objective",
    "product_context",
    "short_name",
    "short_transcript",
    "speech",
    "on_screen_text",
    "visual_context",
    "strategy_observation",
]

MAX_COPY_CHARS = 12_000
MAX_TRANSCRIPT_CHARS = 6_000
MAX_PRODUCTS = 10
MAX_PRODUCT_CHARS = 500
MAX_SHORTS = 6
MAX_MEDIA_ITEMS = 300
MAX_ITEM_CHARS = 2_000

_SPACES = re.compile(r"\s+")


def fold(text: str) -> str:
    """Lowercase, strip diacritics and quote variants, collapse whitespace."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    stripped = stripped.replace("’", "'").replace("‘", "'")
    stripped = stripped.replace("​", "")
    return _SPACES.sub(" ", stripped.lower()).strip()


@dataclass(frozen=True)
class Material:
    material_id: str
    kind: MaterialKind
    label: str
    text: str
    citable_for_identity: bool


class _Collector:
    def __init__(self) -> None:
        self.materials: list[Material] = []
        self.reads: list[MaterialRead] = []
        self._groups: dict[str, list[int]] = {}

    def add(
        self,
        group: str,
        material_id: str,
        kind: MaterialKind,
        label: str,
        text: str,
        cap: int,
        *,
        identity: bool = True,
    ) -> None:
        clean = text.strip()
        if not clean:
            return
        truncated = len(clean) > cap
        self.materials.append(Material(material_id, kind, label, clean[:cap], identity))
        indices = self._groups.setdefault(group, [0, 0])
        indices[0] += min(len(clean), cap)
        indices[1] += 1 if truncated else 0

    def finish(
        self, groups: dict[str, str], missing: list[tuple[str, str, str]]
    ) -> None:
        for group, label in groups.items():
            chars, truncated = self._groups.get(group, [0, 0])
            kind = group
            self.reads.append(
                MaterialRead(
                    material_id=group,
                    kind=kind,
                    label=label,
                    chars=chars,
                    truncated=truncated > 0,
                    available=group in self._groups,
                )
            )
        for material_id, kind, label in missing:
            self.reads.append(
                MaterialRead(
                    material_id=material_id,
                    kind=kind,
                    label=label,
                    chars=0,
                    truncated=False,
                    available=False,
                )
            )


def _items(payload: dict[str, Any] | None, *keys: str) -> list[dict[str, Any]]:
    if not payload:
        return []
    for key in keys:
        raw = payload.get(key)
        if isinstance(raw, list) and raw:
            return [item for item in raw if isinstance(item, dict)]
    return []


def _add_media_items(
    out: _Collector,
    seen: set[str],
    items: list[dict[str, Any]],
    *,
    prefix: str,
    kind: MaterialKind,
    label: str,
    budget: list[int],
) -> None:
    for item in items:
        if budget[0] <= 0:
            return
        text = str(item.get("text") or "").strip()
        key = fold(text)
        if not key or key in seen:
            continue
        seen.add(key)
        budget[0] -= 1
        number = sum(1 for m in out.materials if m.kind == kind) + 1
        out.add(
            kind,
            f"{prefix}-{number}",
            kind,
            label,
            text,
            MAX_ITEM_CHARS,
        )


def collect_materials(
    snapshot: dict[str, Any],
    n03: dict[str, Any] | None,
    n04: dict[str, Any] | None,
) -> tuple[list[Material], list[MaterialRead]]:
    data = CountryGenerationInput.model_validate(snapshot)
    out = _Collector()
    out.add("copy", "copy", "copy", "Campaign copy", data.original_text, MAX_COPY_CHARS)
    out.add("objective", "objective", "objective", "Objective", data.objective, 2_000)
    for i, product in enumerate(data.product_context[:MAX_PRODUCTS], start=1):
        out.add(
            "product_context",
            f"product-{i}",
            "product_context",
            f"Product context {i}",
            product,
            MAX_PRODUCT_CHARS,
        )
    missing: list[tuple[str, str, str]] = []
    for i, short in enumerate(data.shorts[:MAX_SHORTS], start=1):
        out.add(
            "short_name",
            f"short-{i}-name",
            "short_name",
            f"Short {i} name",
            short.name,
            255,
        )
        if short.transcript and short.transcript.strip():
            out.add(
                "short_transcript",
                f"short-{i}-transcript",
                "short_transcript",
                f"Short {i} transcript",
                short.transcript,
                MAX_TRANSCRIPT_CHARS,
            )
        else:
            missing.append(
                (f"short-{i}-transcript", "short_transcript", f"Short {i} transcript")
            )

    budget = [MAX_MEDIA_ITEMS]
    if n03 is None or n03.get("status") == "unavailable":
        missing.append(("n03", "speech", "Speech and on-screen text (N03 unavailable)"))
    else:
        seen: set[str] = set()
        _add_media_items(
            out,
            seen,
            _items(n03, "speech_segments", "transcript"),
            prefix="tr",
            kind="speech",
            label="Spoken words",
            budget=budget,
        )
        _add_media_items(
            out,
            seen,
            _items(n03, "on_screen_text"),
            prefix="ocr",
            kind="on_screen_text",
            label="On-screen text",
            budget=budget,
        )
        for i, obs in enumerate(_items(n03, "visual_scene_observations"), start=1):
            if budget[0] <= 0:
                break
            parts = [
                str(v)
                for key in ("observable_actions", "salient_visual_context")
                for v in (obs.get(key) or [])
                if isinstance(v, str)
            ]
            if parts:
                budget[0] -= 1
                out.add(
                    "visual_context",
                    f"vis-{i}",
                    "visual_context",
                    "Visual context (not identity evidence)",
                    "; ".join(parts),
                    MAX_ITEM_CHARS,
                    identity=False,
                )
    if n04 is None:
        missing.append(("n04", "strategy_observation", "Source strategy (N04 missing)"))
    else:
        for i, obs in enumerate(_items(n04, "observations"), start=1):
            if budget[0] <= 0:
                break
            budget[0] -= 1
            out.add(
                "strategy_observation",
                f"strat-{i}",
                "strategy_observation",
                "inferred strategy",
                str(obs.get("value") or ""),
                MAX_ITEM_CHARS,
                identity=False,
            )
    out.finish(
        {
            "copy": "Campaign copy",
            "objective": "Objective",
            "product_context": "Product context",
            "short_name": "Short names",
            "short_transcript": "Short transcripts",
            "speech": "Spoken words",
            "on_screen_text": "On-screen text",
            "visual_context": "Visual context",
            "strategy_observation": "Inferred strategy",
        },
        missing,
    )
    return out.materials, out.reads
