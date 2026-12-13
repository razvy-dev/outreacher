from enum import StrEnum


class SourceType(StrEnum):
    WIKIPEDIA = "wikipedia"
    # Cited web page from the OpenAI web-search adapter (column is varchar(9)).
    WEB = "web"


class SourceStatus(StrEnum):
    FOUND = "found"
    FETCHED = "fetched"
    UNAVAILABLE = "unavailable"
    FAILED = "failed"
