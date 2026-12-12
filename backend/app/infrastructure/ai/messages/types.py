from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Role = Literal["user", "assistant", "tool"]
StopReason = Literal["end", "tool_use", "max_tokens", "stop_sequence", "timeout", "error"]
ErrorKind = Literal["transport", "rate_limit", "auth", "invalid_json", "bad_response", "unknown"]


class ToolCall(BaseModel):
    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolSpec(BaseModel):
    name: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    description: str
    parameters: dict[str, Any]


class Message(BaseModel):
    role: Role
    content: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    tool_call_id: str | None = None
    name: str | None = None

    @model_validator(mode="after")
    def _check_role_fields(self) -> "Message":
        if self.role == "tool" and not self.tool_call_id:
            raise ValueError("tool messages require tool_call_id")
        if self.role != "tool" and (self.tool_call_id or self.name):
            raise ValueError("tool_call_id and name are only valid on tool messages")
        if self.role != "assistant" and self.tool_calls:
            raise ValueError("tool_calls are only valid on assistant messages")
        return self


class ChatConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    model: str
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int = Field(default=4096, gt=0)
    timeout_s: float = Field(default=60, gt=0)
    max_retries: int = Field(default=3, ge=0)
    max_json_retries: int = Field(default=3, ge=0)


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
        )


class ChatError(BaseModel):
    kind: ErrorKind
    message: str
    retryable: bool = False


class ChatResult(BaseModel):
    text: str = ""
    parsed: dict[str, Any] | list[Any] | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list)
    stop_reason: StopReason | None = None
    usage: Usage = Field(default_factory=Usage)
    error: ChatError | None = None
    raw: Any = Field(default=None, exclude=True, repr=False)

    @property
    def ok(self) -> bool:
        return self.error is None
