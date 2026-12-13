"""Text plate adapter: re-letter a caption in the source video's own typeface.

Given one source frame and the caption's old/new text, an image-editing model
(OpenAI ``gpt-image-2``) draws ONLY the new caption on a flat chroma-green
background, copying the original typeface, weight, colors, outline and layout.
The renderer keys out the green and composites the lettering over the
text-free video, so every video keeps its own font without a font library.

Provider HTTP/SDK logic only (AGENTS.md); keying, alignment and timing live in
``media_render.aleph_text_edit``.
"""

from __future__ import annotations

import base64
import logging
from pathlib import Path
from typing import Protocol

from openai import AsyncOpenAI, OpenAIError

from app.infrastructure.ai.prompts.inline import render_inline_prompt
from app.infrastructure.generate_video.runway_aleph import TextEditError

logger = logging.getLogger(__name__)

# Portrait canvas the model accepts; frames are padded to 2:3 before sending.
PLATE_WIDTH = 1024
PLATE_HEIGHT = 1536
PLATE_KEY_HEX = "00FF00"
PLATE_PROMPT_VERSION = "1.0"


class TextPlateMaker(Protocol):
    @property
    def model(self) -> str: ...

    async def make_plate(
        self,
        *,
        frame_path: Path,
        source_text: str,
        target_text: str,
        output_path: Path,
    ) -> None: ...


def plate_prompt(source_text: str, target_text: str) -> str:
    source = " / ".join(
        line.strip() for line in source_text.splitlines() if line.strip()
    )
    target = " / ".join(
        line.strip() for line in target_text.splitlines() if line.strip()
    )
    return render_inline_prompt(
        "campaign_generation.n21.letter_caption_plate",
        PLATE_PROMPT_VERSION,
        source=source or "the caption",
        target=target,
        key=PLATE_KEY_HEX,
    )


class OpenAITextPlateMaker:
    def __init__(self, *, api_key: str, model: str = "gpt-image-2") -> None:
        self._client = AsyncOpenAI(api_key=api_key, timeout=300.0)
        self._model = model

    @property
    def model(self) -> str:
        return self._model

    async def make_plate(
        self,
        *,
        frame_path: Path,
        source_text: str,
        target_text: str,
        output_path: Path,
    ) -> None:
        try:
            with frame_path.open("rb") as image:
                response = await self._client.images.edit(
                    model=self._model,
                    image=image,
                    prompt=plate_prompt(source_text, target_text),
                    size=f"{PLATE_WIDTH}x{PLATE_HEIGHT}",
                    quality="high",
                )
        except OpenAIError as exc:
            raise TextEditError("plate_provider_failed", str(exc)[:300]) from exc
        data = response.data[0].b64_json if response.data else None
        if not data:
            raise TextEditError("plate_no_output", "Image model returned no image.")
        output_path.write_bytes(base64.b64decode(data))
