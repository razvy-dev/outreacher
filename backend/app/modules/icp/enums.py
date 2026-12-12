from enum import StrEnum


class PurchasingPower(StrEnum):
    LOW = "low"
    LOW_MEDIUM = "low_medium"
    MEDIUM = "medium"
    MEDIUM_HIGH = "medium_high"
    HIGH = "high"
    UNKNOWN = "unknown"


class Payer(StrEnum):
    SELF = "self"
    PARENTS = "parents"
    EMPLOYER = "employer"
    OTHER = "other"
    UNKNOWN = "unknown"


class GroupType(StrEnum):
    FRIENDS = "friends"
    COUPLE = "couple"
    FAMILY = "family"
    SOLO = "solo"
    OTHER = "other"
    UNKNOWN = "unknown"


class Platform(StrEnum):
    TIKTOK = "tiktok"
    INSTAGRAM = "instagram"
    YOUTUBE = "youtube"
    FACEBOOK = "facebook"
    OTHER = "other"


class DiscoveryChannel(StrEnum):
    SOCIAL_MEDIA = "social_media"
    SEARCH = "search"
    FRIENDS = "friends"
    CREATORS = "creators"
    EVENTS = "events"
    OTHER = "other"
