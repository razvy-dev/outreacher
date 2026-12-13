"""Render short provider instructions kept as versioned prompt files.

Some providers (video and image edit models) take one plain instruction rather
than a chat transcript. Their prompt files hold header comment lines and then a
body with ``{placeholders}``; the body is rendered with whitespace collapsed to
single spaces so line wrapping in the file never changes the instruction.
"""

from __future__ import annotations

from functools import cache

from app.infrastructure.ai.prompts.loader import FileCampaignGenerationPromptService


@cache
def _body(prompt_id: str, version: str) -> str:
    content = FileCampaignGenerationPromptService().load(prompt_id, version).content
    lines = content.splitlines()
    start = next(
        (
            n
            for n, line in enumerate(lines)
            if line.strip() and not line.startswith("#")
        ),
        len(lines),
    )
    return " ".join(" ".join(lines[start:]).split())


def render_inline_prompt(prompt_id: str, version: str, **values: str) -> str:
    """Load ``prompt_id`` at ``version`` and fill its placeholders."""
    return _body(prompt_id, version).format(**values)
