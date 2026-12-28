from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.core.schemas import Input

from .fields import EntityName, Mode

type Mapping = dict[
    Annotated[str, Field(min_length=1, max_length=128)],
    Annotated[str, Field(min_length=1, max_length=40)],
]


class Preview(BaseModel):
    id: UUID
    filename: str
    entity: str
    sheets: list[str]
    sheet: str
    header_row: int
    headers: list[str]
    rows: list[list[str]]
    total: int
    mapping: Mapping
    fields: list[str]
    required: list[str]
    encoding: str | None
    delimiter: str | None
    duplicate_id: UUID | None


class ValidationInput(Input):
    mapping: Mapping = Field(min_length=1, max_length=64)
    mode: Mode


class TemplateInput(Input):
    name: str = Field(min_length=1, max_length=80)
    entity: EntityName
    mapping: Mapping = Field(min_length=1, max_length=64)


class TemplateView(TemplateInput):
    model_config = ConfigDict(from_attributes=True)
    id: UUID


class SuggestedMapping(BaseModel):
    mapping: Mapping
    provider: str


class Problem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    row: int
    field: str
    value: str
    message: str
    suggestion: str


class Job(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    filename: str
    entity: str
    sheet: str
    created_at: datetime
    mode: str
    mapping: dict[str, str]
    status: str
    total: int
    valid: int
    invalid: int
    duplicates: int
    processed: int
    created: int
    updated: int
    skipped: int
    message: str | None
    errors: list[Problem] = Field(default_factory=list)


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int
