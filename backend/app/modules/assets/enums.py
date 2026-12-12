from enum import StrEnum


class AssetKind(StrEnum):
    LOGO = "logo"
    FONT = "font"
    BRAND_GUIDE = "brand_guide"
    GUIDELINE = "guideline"
    PHOTO = "photo"
    VIDEO = "video"
    MUSIC = "music"
    REFERENCE_AD = "reference_ad"


class AssetProcessingStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"
