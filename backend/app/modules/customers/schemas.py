import re
from typing import Annotated, Literal
from uuid import UUID

from email_validator import EmailNotValidError, validate_email
from pydantic import Field, field_validator, model_validator

from app.core.schemas import Input, Name, Source


def normalize_phone(value: str) -> str:
    if re.search(r"[^\d+().\s-]", value) or "+" in value.strip()[1:]:
        raise ValueError("Недопустимый формат телефона")
    digits = re.sub(r"\D", "", value)
    if len(digits) == 10:
        digits = "7" + digits
    if len(digits) == 11 and digits.startswith("8") and not value.strip().startswith("+"):
        digits = "7" + digits[1:]
    if not re.fullmatch(r"[1-9][0-9]{6,14}", digits):
        raise ValueError("Проверьте код страны и номер телефона")
    return "+" + digits


def normalize_email(value: str) -> str:
    try:
        return validate_email(
            value.strip(), check_deliverability=False, test_environment=True
        ).normalized.lower()
    except EmailNotValidError as exc:
        raise ValueError("Проверьте адрес электронной почты") from exc


type CustomerStatus = Literal["active", "vip", "archived"]


class CustomerInput(Input):
    name: Name
    last_name: str = Field(default="", max_length=100)
    company: str = Field(default="", max_length=180)
    phone: str | None = None
    email: str | None = None
    telegram_username: str = Field(default="", max_length=100)
    addresses: list[Annotated[str, Field(min_length=1, max_length=400)]] = Field(
        default_factory=list, max_length=20
    )
    source: Source = "web"
    manager_id: UUID | None = None
    tags: list[Annotated[str, Field(min_length=1, max_length=64)]] = Field(
        default_factory=list, max_length=32
    )
    status: CustomerStatus = "active"
    notes: str = ""

    @field_validator("phone")
    @classmethod
    def phone_value(cls, v: str | None) -> str | None:
        return normalize_phone(v) if v else None

    @field_validator("email")
    @classmethod
    def email_value(cls, v: str | None) -> str | None:
        return normalize_email(v) if v else None

    @model_validator(mode="after")
    def contact_required(self) -> "CustomerInput":
        if not (self.phone or self.email):
            raise ValueError("Укажите телефон или email")
        return self


class Merge(Input):
    duplicate_id: UUID


class Bulk(Input):
    ids: list[UUID] = Field(min_length=1, max_length=100)
    status: CustomerStatus
