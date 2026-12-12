"""Load immutable workflow prompts from the package-owned prompt directory."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from app.infrastructure.ai.prompts.document import PromptDocument

_PROMPT_ID_RE = re.compile(r"^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*){1,2}$", re.ASCII)
_VERSION_RE = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$", re.ASCII)
_MAX_PROMPT_BYTES = 100_000


class FileCampaignGenerationPromptService:
    """Resolve validated prompt identifiers beneath the bundled prompts root."""

    def __init__(self, prompts_root: Path | None = None) -> None:
        self._root = (prompts_root or Path(__file__).parent).resolve(strict=True)

    def load(self, prompt_id: str, version: str) -> PromptDocument:
        if not _PROMPT_ID_RE.fullmatch(prompt_id):
            raise ValueError("Prompt ID has an invalid format.")
        if not _VERSION_RE.fullmatch(version):
            raise ValueError("Prompt version has an invalid format.")
        parts = prompt_id.split(".")
        workflow = parts[0]
        capability = parts[-1]
        path = (self._root / workflow / capability / f"v{version}.md").resolve(
            strict=True
        )
        try:
            path.relative_to(self._root)
        except ValueError:
            raise ValueError(
                "Prompt path escapes the configured prompt directory."
            ) from None
        if path.parent.parent != (self._root / workflow).resolve(strict=True):
            raise ValueError("Prompt path is outside its workflow directory.")
        if not path.is_file():
            raise ValueError("Prompt version was not found.")
        raw = path.read_bytes()
        if not raw or len(raw) > _MAX_PROMPT_BYTES:
            raise ValueError("Prompt content is empty or exceeds the size limit.")
        try:
            content = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise ValueError("Prompt content is not valid UTF-8.") from None
        lines = content.splitlines()
        if (
            len(lines) < 2
            or lines[0] != f"# Prompt ID: {prompt_id}"
            or lines[1] != f"# Version: {version}"
        ):
            raise ValueError(
                "Prompt header does not match the requested ID and version."
            )
        return PromptDocument(
            prompt_id=prompt_id,
            version=version,
            content=content,
            content_hash=hashlib.sha256(raw).hexdigest(),
        )
