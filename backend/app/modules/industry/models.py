from sqlmodel import Field, SQLModel


class Industry(SQLModel, table=True):
    """An English-language node in the UN ISIC Revision 5 taxonomy."""

    __tablename__ = "industry"

    code: str = Field(primary_key=True, max_length=10)
    label: str = Field(max_length=255)
    level: str = Field(max_length=16, index=True)
    parent_code: str | None = Field(
        default=None,
        foreign_key="industry.code",
        max_length=10,
        index=True,
    )
    revision: int = Field(default=5)
    language: str = Field(default="en", max_length=2)
