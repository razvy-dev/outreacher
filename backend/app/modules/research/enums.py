from enum import StrEnum


class SourceType(StrEnum):
    WIKIPEDIA = "wikipedia"
    PUBLIC_WEB = "public_web"
    # Cited result from the OpenAI web-search adapter.
    WEB = "web"


class SourceStatus(StrEnum):
    FOUND = "found"
    FETCHED = "fetched"
    UNAVAILABLE = "unavailable"
    FAILED = "failed"
