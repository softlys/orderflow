import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.schemas import Input

type CRMName = Literal["local", "bitrix24", "disabled"]
type Stage = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_:\-]{1,80}$")]

STAGES = {
    "new": "NEW",
    "clarification": "PREPARATION",
    "confirmed": "PREPAYMENT_INVOICE",
    "assigned": "EXECUTING",
    "preparing": "EXECUTING",
    "ready": "EXECUTING",
    "delivering": "EXECUTING",
    "issued": "EXECUTING",
    "awaiting_return": "EXECUTING",
    "returned": "FINAL_INVOICE",
    "completed": "WON",
    "cancelled": "LOSE",
}
CUSTOM_FIELDS = frozenset({"number", "address", "start_date", "end_date", "source"})


class ConnectionUpdate(Input):
    stages: dict[str, Stage] | None = None
    fields: dict[str, str] | None = None
    responsible_id: int | None = Field(default=None, gt=0, le=2_147_483_647)
    auto_sync: bool | None = None

    @model_validator(mode="after")
    def check_fields(self) -> "ConnectionUpdate":
        if self.stages and not set(self.stages) <= STAGES.keys():
            raise ValueError("Неизвестный статус заказа.")
        if self.fields:
            if not set(self.fields) <= CUSTOM_FIELDS or len(set(self.fields.values())) != len(
                self.fields
            ):
                raise ValueError("Проверьте назначение дополнительных полей.")
            if not all(
                re.fullmatch(r"ufCrm[A-Za-z0-9_]{1,64}", key) for key in self.fields.values()
            ):
                raise ValueError("Используйте идентификаторы дополнительных полей вида ufCrm123.")
        return self


class Config(BaseModel):
    provider: CRMName
    configured: bool
    stages: dict[str, str]
    fields: dict[str, str]
    responsible_id: int | None
    auto_sync: bool


class ConnectionTest(BaseModel):
    ok: bool
    provider: str
    message: str


class SyncInput(Input):
    order_id: UUID


class UpdateStage(Input):
    stage: Stage


class SyncView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime
    order_id: UUID | None
    number: str | None
    status: str
    provider: str
    attempts: int
    error: str | None
    direction: str
    external_id: str | None


class DealView(BaseModel):
    id: UUID
    order_id: UUID
    number: str
    customer_name: str
    amount: Decimal
    currency: str
    stage: str
    provider: str
    external_id: str
    updated_at: datetime


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int
