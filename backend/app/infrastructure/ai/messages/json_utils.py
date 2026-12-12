import json
import re
from typing import Any

from pydantic import BaseModel, ValidationError

from app.infrastructure.ai.messages.errors import AIInvalidJSONError

_FENCE = re.compile(r"```(?:json|JSON)?\s*(.*?)```", re.DOTALL)
_MAX_CANDIDATES = 50
_MAX_ERROR_LEN = 500


def _scan(text: str) -> tuple[str, Any] | None:
    """Find the first object or array that decodes, skipping prose and broken fragments."""
    decoder = json.JSONDecoder()
    tried = 0
    for i, ch in enumerate(text):
        if ch not in "{[":
            continue
        tried += 1
        if tried > _MAX_CANDIDATES:
            return None
        try:
            value, end = decoder.raw_decode(text, i)
        except ValueError:
            continue
        return text[i:end], value
    return None


def extract_json(text: str | None) -> str | None:
    """Return the JSON object/array found in model output, or None."""
    if not text:
        return None
    for source in (*_FENCE.findall(text), text):
        found = _scan(source)
        if found:
            return found[0]
    return None


def parse_json(text: str | None, model: type[BaseModel] | None = None) -> dict | list:
    """Parse model output into a dict or list; optionally validate it against `model`.

    Raises AIInvalidJSONError with a short message safe to send back to the model.
    The returned data is the parsed JSON itself, not the validated model's dump.
    """
    if not text or not text.strip():
        raise AIInvalidJSONError("Reply was empty; expected a JSON object or array.")

    stripped = text.strip()
    candidate = next(iter(_FENCE.findall(stripped)), stripped).strip()
    try:
        data = json.loads(candidate)
    except ValueError as direct_error:
        extracted = extract_json(text)
        if extracted is None:
            msg = getattr(direct_error, "msg", "no JSON found")
            line = getattr(direct_error, "lineno", None)
            col = getattr(direct_error, "colno", None)
            where = f" at line {line} column {col}" if line else ""
            raise AIInvalidJSONError(f"Invalid JSON: {msg}{where}.") from None
        data = json.loads(extracted)

    if not isinstance(data, (dict, list)):
        raise AIInvalidJSONError("JSON must be an object or an array.")

    if model is not None:
        try:
            model.model_validate(data)
        except ValidationError as e:
            details = "; ".join(
                f"{'.'.join(str(p) for p in err['loc']) or 'root'}: {err['msg']}"
                for err in e.errors(include_input=False)
            )
            raise AIInvalidJSONError(
                f"JSON does not match the required schema: {details}"[:_MAX_ERROR_LEN]
            ) from None
    return data
