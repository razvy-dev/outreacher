from enum import StrEnum


class SourceType(StrEnum):
    WIKIPEDIA = "wikipedia"


class SourceStatus(StrEnum):
    FOUND = "found"
    FETCHED = "fetched"
    UNAVAILABLE = "unavailable"
    FAILED = "failed"
