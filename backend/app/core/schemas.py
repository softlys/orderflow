from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator


def https_url(value: str) -> str:
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or "\\" in value:
        raise ValueError("Требуется HTTPS-адрес без авторизации")
    return value


type WebImage = Annotated[str, Field(max_length=1024), AfterValidator(https_url)]
type Amount = Annotated[Decimal, Field(ge=0, decimal_places=2, max_digits=14, allow_inf_nan=False)]
type Priority = Literal["low", "normal", "high", "urgent"]
type Role = Literal[
    "owner", "administrator", "manager", "employee", "warehouse", "courier", "customer"
]
type Source = Annotated[str, Field(min_length=1, max_length=32, pattern=r"^[a-zA-Z0-9._-]+$")]
type Name = Annotated[str, Field(min_length=1, max_length=150)]
type Text = Annotated[str, Field(min_length=1, max_length=4000)]
type Data = dict[str, Any]


class Input(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, str_max_length=4000, allow_inf_nan=False
    )


class Version(Input):
    version: int = Field(ge=1)


class Transition(Version):
    status: str = Field(max_length=24)
    reason: str | None = Field(default=None, max_length=1000)


class Filters(BaseModel):
    page: int = Field(default=1, ge=1, le=1_000_000)
    size: int = Field(default=20, ge=1, le=100)
    q: str = Field(default="", max_length=150)
    sort: str = Field(default="created_at", max_length=40)
    direction: Literal["asc", "desc"] = "desc"
    status: str | None = Field(default=None, max_length=32)
    priority: Priority | None = None
    tag: str | None = Field(default=None, max_length=64)
    source: str | None = Field(default=None, max_length=32)
    payment_status: str | None = Field(default=None, max_length=20)
    start: date | None = None
    end: date | None = None
    manager_id: UUID | None = None
    customer_id: UUID | None = None
    assignee_id: UUID | None = None
    category_id: UUID | None = None
    equipment_id: UUID | None = None
    overdue: bool | None = None
    unassigned: bool | None = None
    available_only: bool = False

    @model_validator(mode="after")
    def period(self) -> "Filters":
        if self.start and self.end and self.end < self.start:
            raise ValueError("Конец периода раньше начала")
        return self

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.size

    def result(self, items: list[Data], total: int) -> Data:
        return {"items": items, "total": total, "page": self.page, "page_size": self.size}


def fields(row: object, attrs: str) -> Data:
    """An explicit allowlist keeps credentials, bytes and internal columns off the wire."""
    return {key: getattr(row, key) for key in attrs.split()}
