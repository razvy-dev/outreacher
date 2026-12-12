from sqlmodel import Field, SQLModel


class Message(SQLModel):
    message: str


class ErrorDetail(SQLModel):
    field: str
    message: str
    code: str


class ErrorResponse(SQLModel):
    code: str
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)
