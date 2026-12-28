from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import Field, field_validator, model_validator

from app.core.schemas import Amount, Input, WebImage


class EquipmentInput(Input):
    name: str = Field(min_length=1, max_length=200)
    sku: str = Field(min_length=1, max_length=64)
    category: str = Field(min_length=1, max_length=120)
    quantity: int = Field(ge=0, le=1_000_000)
    daily_rate: Amount
    weekly_rate: Amount | None = None
    deposit: Amount = Decimal(0)
    description: str = ""
    location: str = Field(default="", max_length=200)
    serial_number: str | None = Field(default=None, max_length=100)
    image_url: WebImage | None = None
    specs: dict[str, str] = Field(default_factory=dict, max_length=50)
    last_service: date | None = None
    status: Literal["available", "maintenance", "damaged", "retired"] = "available"

    @field_validator("sku")
    @classmethod
    def canonical(cls, v: str) -> str:
        return v.upper()

    @model_validator(mode="after")
    def serial(self) -> "EquipmentInput":
        if self.serial_number and self.quantity > 1:
            raise ValueError("Для серийного номера укажите одну единицу")
        self.serial_number = self.serial_number or None
        if self.weekly_rate is None:
            self.weekly_rate = self.daily_rate * 7
        return self


class CategoryInput(Input):
    name: str = Field(min_length=1, max_length=120)


class Repair(Input):
    quantity: int = Field(gt=0)
    note: str = Field(default="", max_length=1000)
