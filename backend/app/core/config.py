import warnings
from typing import Literal, Self

from pydantic import (
    EmailStr,
    Field,
    PostgresDsn,
    SecretStr,
    computed_field,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Use top level .env file (one level above ./backend/)
        env_file=".env",
        env_ignore_empty=True,
        extra="ignore",
    )
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str
    # 60 minutes * 24 hours * 8 days = 8 days
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 8
    SESSION_COOKIE_NAME: str = "outreacher_session"
    FRONTEND_HOST: str = "http://localhost:3000"
    FASTAPI_ENV: Literal["development"] | None = None

    PROJECT_NAME: str
    DATABASE_URL: PostgresDsn
    REDIS_URL: str = "redis://redis:6379/0"

    # Bounded campaign-country Taskiq fan-out and durable outbox delivery.
    CAMPAIGN_WORKFLOW_MAX_ACTIVE_COUNTRIES: int = Field(default=3, ge=1, le=32)
    CAMPAIGN_WORKFLOW_DISPATCH_BATCH: int = Field(default=3, ge=1, le=32)
    CAMPAIGN_WORKFLOW_MAX_ATTEMPTS: int = Field(default=4, ge=1, le=10)
    CAMPAIGN_WORKFLOW_LEASE_SECONDS: int = Field(default=3600, ge=60, le=86400)
    CAMPAIGN_GENERATION_QUERY_BUDGET: int = Field(default=20, ge=1, le=100)
    CAMPAIGN_GENERATION_FETCH_BUDGET: int = Field(default=40, ge=1, le=200)
    CAMPAIGN_RESEARCH_BROWSER_ENABLED: bool = False
    CAMPAIGN_RESEARCH_SOURCE_TTL_HOURS: int = Field(default=24, ge=1, le=720)
    CAMPAIGN_GENERATION_MODEL_CALL_BUDGET: int = Field(default=60, ge=1, le=200)
    CAMPAIGN_GENERATION_TOKEN_BUDGET: int = Field(default=250000, ge=1000, le=500000)
    CAMPAIGN_GENERATION_COST_BUDGET_MICROS: int | None = Field(default=None, ge=1)

    # Organization knowledge retrieval and grounded answers.
    AI_PROVIDER: Literal["anthropic", "openai", "gemini"] = "openai"
    AI_MODEL: str = "gpt-4.1-mini"
    # Comma-separated models tried in order when AI_MODEL is rate limited (429).
    AI_MODEL_FALLBACKS: str = ""
    # Multimodal (video) analysis always uses Gemini; free-tier quotas are per model.
    GEMINI_MEDIA_MODEL: str = "gemini-3.5-flash"
    GEMINI_MEDIA_MODEL_FALLBACKS: str = ""
    OPENAI_API_KEY: SecretStr | None = None
    ANTHROPIC_API_KEY: SecretStr | None = None
    GEMINI_API_KEY: SecretStr | None = None
    EMBEDDING_PROVIDER: Literal["openai", "gemini"] = "openai"
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"
    OPENAI_EMBEDDING_DIMENSIONS: int = 1536
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"
    KNOWLEDGE_MAX_GUIDE_BYTES: int = 5242880
    KNOWLEDGE_MAX_GUIDE_CHARS: int = 200000
    KNOWLEDGE_MAX_SOURCES: int = 100
    KNOWLEDGE_MAX_PASSAGES: int = 500
    KNOWLEDGE_TOP_K: int = 8
    MCP_SERVER_URL: str | None = None
    MCP_ALLOWED_HOSTS: list[str] = [
        "127.0.0.1:*",
        "localhost:*",
        "[::1]:*",
        "backend:*",
        "127.0.0.1",
        "localhost",
        "backend",
    ]

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def _use_psycopg_driver(cls, value: str | PostgresDsn) -> str:
        database_url = str(value)
        for scheme in ("postgres://", "postgresql://"):
            if database_url.startswith(scheme):
                return database_url.replace(scheme, "postgresql+psycopg://", 1)
        return database_url

    SMTP_TLS: bool = True
    SMTP_SSL: bool = False
    SMTP_PORT: int = 587
    SMTP_HOST: str | None = None
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    EMAILS_FROM_EMAIL: EmailStr | None = None
    EMAILS_FROM_NAME: str | None = None

    @model_validator(mode="after")
    def _apply_embedding_provider(self) -> Self:
        # Retrieval/interest modules read OPENAI_EMBEDDING_MODEL as the "active
        # embedding model" when stamping and comparing stored vectors. Make it
        # the provider-neutral effective model so vectors from a different
        # provider are detected as stale instead of silently compared.
        if self.EMBEDDING_PROVIDER == "gemini":
            self.OPENAI_EMBEDDING_MODEL = self.GEMINI_EMBEDDING_MODEL
        return self

    @property
    def EMBEDDING_MODEL(self) -> str:  # noqa: N802
        return self.OPENAI_EMBEDDING_MODEL

    @property
    def EMBEDDING_DIMENSIONS(self) -> int:  # noqa: N802
        return self.OPENAI_EMBEDDING_DIMENSIONS

    @model_validator(mode="after")
    def _set_default_emails_from(self) -> Self:
        if not self.EMAILS_FROM_NAME:
            self.EMAILS_FROM_NAME = self.PROJECT_NAME
        return self

    EMAIL_RESET_TOKEN_EXPIRE_HOURS: int = 48

    @computed_field  # type: ignore[prop-decorator]
    @property
    def emails_enabled(self) -> bool:
        return bool(self.SMTP_HOST and self.EMAILS_FROM_EMAIL)

    # Meilisearch powers product/campaign search; indexing is best-effort so the
    # app keeps working when it is unreachable. Key is optional in development.
    MEILISEARCH_URL: str = "http://meilisearch:7700"
    MEILISEARCH_API_KEY: SecretStr | None = None
    MEILISEARCH_TIMEOUT_SECONDS: float = 5.0

    # Railway S3-compatible object storage (auto-injected when bucket is linked)
    BUCKET: str | None = None
    ENDPOINT: str | None = None
    ACCESS_KEY_ID: str | None = None
    SECRET_ACCESS_KEY: str | None = None
    REGION: str | None = None
    STORAGE_PRESIGNED_URL_EXPIRE_SECONDS: int = 900
    # Mount the same private staging volume into the API and worker services.
    ASSET_STAGING_DIR: str = "/var/lib/outreacher/asset-staging"
    ASSET_MAX_UPLOAD_BYTES: int = 104857600
    # Bounded deterministic campaign render QA (the 100 ms drift value is a
    # proposed default, configurable while placement requirements are validated).
    CAMPAIGN_QA_TIMEOUT_SECONDS: float = 120.0
    CAMPAIGN_AV_DRIFT_TOLERANCE_MS: int = 100

    @computed_field  # type: ignore[prop-decorator]
    @property
    def storage_enabled(self) -> bool:
        return bool(
            self.BUCKET
            and self.ENDPOINT
            and self.ACCESS_KEY_ID
            and self.SECRET_ACCESS_KEY
        )

    # ElevenLabs (text-to-audio / audio-to-text); key optional so the app boots without it
    ELEVENLABS_API_KEY: SecretStr | None = None
    ELEVENLABS_TTS_MODEL: str = "eleven_multilingual_v2"
    # Default: premade "George"; pick a Romanian-capable voice from your library
    ELEVENLABS_VOICE_ID: str = "JBFqnCBsd6RMkjVDRZzb"
    # Voice per language, JSON in env: {"ro": "<voice_id>", "en": "<voice_id>"}.
    # Languages not listed fall back to ELEVENLABS_VOICE_ID.
    ELEVENLABS_VOICES: dict[str, str] = {}
    ELEVENLABS_STT_MODEL: str = "scribe_v2"

    # Primary text-to-speech provider for the N19 voiceover; the fallback is tried when
    # the primary fails. "openai" uses OPENAI_API_KEY with generic stock voices only
    # (never a cloned/source voice).
    TTS_PROVIDER: Literal["elevenlabs", "openai"] = "elevenlabs"
    TTS_FALLBACK_PROVIDER: Literal["elevenlabs", "openai"] | None = None
    OPENAI_TTS_MODEL: str = "gpt-4o-mini-tts"
    OPENAI_TTS_VOICE: str = "coral"

    # Runway Aleph (video-to-video) edits burned-in source text in place, keeping
    # the original font/outline/animation. Without a key, or on any failure, the
    # renderer falls back to the opaque cover box + drawtext path.
    RUNWAY_API_KEY: SecretStr | None = None
    RUNWAY_API_BASE: str = "https://api.dev.runwayml.com"
    RUNWAY_API_VERSION: str = "2024-11-06"
    RUNWAY_ALEPH_MODEL: str = "aleph2"
    RUNWAY_TEXT_EDIT_ENABLED: bool = True
    RUNWAY_TASK_TIMEOUT_S: int = Field(default=900, ge=60, le=3600)
    # Hard cap on Aleph seconds billed per render (28 credits/s, 56 minimum).
    RUNWAY_MAX_SECONDS_PER_RENDER: int = Field(default=60, ge=2, le=300)
    # Credit pricing used by the pre-flight estimate (aleph_budget.py): 28 credits per
    # second with a 56-credit minimum per generation.
    RUNWAY_CREDITS_PER_SECOND: int = Field(default=28, ge=1)
    RUNWAY_MIN_CREDITS_PER_TASK: int = Field(default=56, ge=0)
    # Optional credit cap per render; None means only the seconds cap applies.
    RUNWAY_MAX_CREDITS_PER_RENDER: int | None = Field(default=None, ge=1)
    # "all_or_nothing": if the uncached chunks do not fit the caps, skip Aleph for the
    # whole render (one caption look, no mid-render fallback to cover boxes).
    # "partial": spend until a cap is hit, the rest falls back to cover boxes.
    RUNWAY_BUDGET_POLICY: Literal["all_or_nothing", "partial"] = "all_or_nothing"
    # Level of the source audio bed under the narration in the "mix_approved" mix.
    # 0 drops the source bed entirely (narration-only sources leave no ghost speech).
    VOICEOVER_SOURCE_BED_VOLUME: float = Field(default=0.5, ge=0.0, le=1.0)
    # Image model (OpenAI key) that draws the translated caption in the source
    # video's own typeface after Aleph erased the original caption.
    TEXT_PLATE_MODEL: str = "gpt-image-2"

    FIRST_SUPERUSER: EmailStr
    FIRST_SUPERUSER_PASSWORD: str

    def _check_default_secret(self, var_name: str, value: str | None) -> None:
        if value == "changethis":
            message = (
                f'The value of {var_name} is "changethis", '
                "for security, please change it, at least for deployments."
            )
            if self.FASTAPI_ENV == "development":
                warnings.warn(message, stacklevel=1)
            else:
                raise ValueError(message)

    @model_validator(mode="after")
    def _enforce_non_default_secrets(self) -> Self:
        self._check_default_secret("SECRET_KEY", self.SECRET_KEY)
        for host in self.DATABASE_URL.hosts():
            self._check_default_secret("DATABASE_URL password", host["password"])
        self._check_default_secret(
            "FIRST_SUPERUSER_PASSWORD", self.FIRST_SUPERUSER_PASSWORD
        )

        return self


settings = Settings()  # type: ignore # ty: ignore[unused-ignore-comment]
