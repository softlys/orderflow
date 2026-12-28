from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.core.schemas import Input, Name, WebImage
from app.modules.customers.schemas import normalize_email

type Email = Annotated[str, Field(min_length=3, max_length=320), AfterValidator(normalize_email)]
type Password = Annotated[str, Field(min_length=12, max_length=128)]


class Credentials(BaseModel):
    # Passwords must not be trimmed or otherwise normalized.
    model_config = ConfigDict(extra="forbid")
    email: Email
    password: str = Field(min_length=1, max_length=128)


class Register(Credentials):
    name: Annotated[str, Field(max_length=150), AfterValidator(str.strip), Field(min_length=1)]
    organization: Annotated[
        str, Field(max_length=150), AfterValidator(str.strip), Field(min_length=1)
    ]
    password: Password


class DemoLogin(Input):
    role: Literal["owner", "manager", "employee", "customer"] = "owner"


class Switch(Input):
    org_id: UUID


class Forgot(Input):
    email: Email


class ChangePassword(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    new_password: Password


class Reset(BaseModel):
    token: str = Field(min_length=20, max_length=128)
    password: Password


class Accept(Reset):
    name: Name


class Invite(Input):
    email: Email
    role: Literal["administrator", "manager", "employee", "warehouse", "courier", "customer"]


class Profile(Input):
    name: Name | None = None
    avatar_url: WebImage | None = None
