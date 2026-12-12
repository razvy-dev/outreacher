import math
from typing import Any


def parse_retry_after(response: Any) -> float | None:
    """Seconds from a Retry-After header, or None if missing or malformed."""
    try:
        value = float(response.headers.get("retry-after"))
    except (AttributeError, TypeError, ValueError):
        return None
    return value if math.isfinite(value) and value >= 0 else None
