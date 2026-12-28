"""Data extraction never grants authority to set a price, reserve stock, or contact a customer."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt

ProviderName = Literal["local", "openai", "anthropic", "disabled"]
Intent = Literal["rental_request", "price_request", "support", "other"]


class StrictRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Product(StrictRecord):
    product: str = Field(min_length=1, max_length=120, pattern=r"^[^\x00-\x1f<>]+$")
    quantity: Annotated[StrictInt, Field(ge=1, le=10_000)] | None


class Extraction(StrictRecord):
    intent: Intent
    items: list[Product] = Field(max_length=20)
    rental_days: Annotated[StrictInt, Field(ge=1, le=3650)] | None
    budget: Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)] | None
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    delivery_required: bool | None = Field(strict=True)
    delivery_date: date | None
    priority: Literal["normal", "high"]
    missing_fields: list[str] = Field(default_factory=list, max_length=32)


class Suggestion(StrictRecord):
    product: str
    equipment_id: UUID
    name: str
    sku: str
    daily_rate: Decimal
    quantity: int | None


class NewLead(StrictRecord):
    message: str = Field(min_length=1, max_length=4000)
    customer_id: UUID | None = None
    manager_id: UUID | None = None


class EditLead(StrictRecord):
    customer_id: UUID | None = None
    manager_id: UUID | None = None
    extraction: Extraction | None = None
    draft_reply: str | None = Field(default=None, min_length=1, max_length=4000)


class LeadView(StrictRecord):
    id: UUID
    created_at: datetime
    source: str
    message: str
    customer_id: UUID | None
    customer_name: str | None
    manager_id: UUID | None
    status: str
    provider: str
    warning: str | None
    extraction: Extraction
    questions: list[str]
    draft_reply: str
    suggestions: list[Suggestion]
    order_id: UUID | None
    input_tokens: int
    output_tokens: int


class LeadPage(BaseModel):
    items: list[LeadView]
    total: int
    page: int
    page_size: int


class AIConfig(BaseModel):
    provider: ProviderName
    configured: bool
    model: str | None
