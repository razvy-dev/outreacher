"""Immutable versioned prompt loader for campaign generation nodes."""

from __future__ import annotations

import hashlib
from pathlib import Path

from app.infrastructure.workflows.campaign_generation.nodes.research_contracts import (
    PromptDocument,
)

PROMPTS_ROOT = (
    Path(__file__).resolve().parents[2]
    / "infrastructure"
    / "ai"
    / "prompts"
    / "campaign_generation"
)


class MarkdownPromptLoader:
    """Load immutable versioned Markdown prompts from the repository."""

    def __init__(self, root: Path = PROMPTS_ROOT) -> None:
        self._root = root

    def load(self, prompt_id: str, version: str) -> PromptDocument:
        safe_id = prompt_id.strip().strip("/")
        safe_version = version.strip().lstrip("v")
        path = self._root / safe_id / f"v{safe_version}.md"
        if not path.is_file():
            raise FileNotFoundError(f"Prompt file not found: {path}")
        content = path.read_text(encoding="utf-8")
        content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        return PromptDocument(
            prompt_id=safe_id,
            version=f"v{safe_version}",
            content=content,
            content_hash=content_hash,
        )
