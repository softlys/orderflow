"""DataBridge header vocabulary. Mapping keys always match the rendered headers."""

import re
import unicodedata
from typing import Literal

EntityName = Literal["customers", "equipment", "orders"]
Mode = Literal["create", "update", "upsert", "skip", "validate"]

FIELDS: dict[str, tuple[str, ...]] = {
    "customers": ("name", "phone", "email", "company", "address", "tags", "status", "comment"),
    "equipment": (
        "sku",
        "name",
        "category",
        "quantity",
        "daily_rate",
        "weekly_rate",
        "deposit",
        "location",
        "description",
    ),
    "orders": (
        "external_id",
        "name",
        "phone",
        "email",
        "sku",
        "quantity",
        "start_date",
        "end_date",
        "status",
        "address",
        "amount",
        "comment",
    ),
}
REQUIRED: dict[str, tuple[str, ...]] = {
    "customers": ("name",),
    "equipment": ("sku", "name", "category", "quantity", "daily_rate"),
    "orders": ("sku", "quantity", "start_date", "end_date"),
}

_ALIASES = {
    "name": (
        "фио",
        "ф.и.о.",
        "клиент",
        "имя",
        "имя клиента",
        "заказчик",
        "контактное лицо",
        "название",
        "наименование",
        "оборудование",
        "customer",
        "customer name",
        "full name",
        "client",
        "client name",
        "equipment",
        "product",
        "title",
        "product name",
    ),
    "company": ("компания", "организация", "фирма", "company name", "organization"),
    "email": ("электронная почта", "эл. почта", "почта", "mail", "email address"),
    "phone": (
        "номер телефона",
        "телефон",
        "тел",
        "телефон клиента",
        "мобильный",
        "мобильный телефон",
        "телефон для связи",
        "mobile",
        "phone number",
        "mobile phone",
    ),
    "tags": ("метки", "теги", "tag", "тег", "labels"),
    "address": ("адрес", "адрес доставки", "delivery address", "shipping address"),
    "status": ("статус", "статус заказа", "статус клиента", "order status", "state"),
    "comment": ("примечание", "комментарий", "комментарии", "notes", "comments", "note"),
    "description": ("описание", "характеристики", "details"),
    "sku": ("артикул", "код", "код товара", "код оборудования", "item sku", "product sku"),
    "category": ("категория", "группа", "тип", "group", "product category"),
    "quantity": ("кол-во", "количество", "количество шт", "кол", "остаток", "шт", "qty", "stock"),
    "daily_rate": (
        "цена за сутки",
        "стоимость суток",
        "тариф за сутки",
        "в сутки",
        "руб сутки",
        "price per day",
        "rate per day",
        "daily price",
        "day rate",
    ),
    "weekly_rate": ("цена за неделю", "стоимость недели", "в неделю", "week rate", "weekly price"),
    "deposit": ("залог", "депозит", "залог руб", "security deposit"),
    "location": ("склад", "местоположение", "warehouse"),
    "amount": (
        "сумма",
        "стоимость",
        "итого",
        "сумма руб",
        "цена",
        "сумма заказа",
        "price",
        "total",
        "order amount",
        "order total",
    ),
    "external_id": (
        "номер заказа",
        "внешний номер",
        "внешний id",
        "заказ",
        "номер",
        "order id",
        "order number",
        "external id",
        "reference",
    ),
    "start_date": (
        "начало",
        "дата",
        "дата заказа",
        "дата начала",
        "начало аренды",
        "аренда с",
        "дата выдачи",
        "created at",
        "order date",
        "start",
        "date",
        "from",
    ),
    "end_date": (
        "конец",
        "дата окончания",
        "окончание аренды",
        "аренда до",
        "дата возврата",
        "end",
        "to",
        "return date",
        "until",
    ),
}


def canonical(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold().replace("ё", "е")
    return re.sub(r"[\W_]+", "", value)


def vocabulary(entity: str) -> dict[str, str]:
    result = {
        canonical(alias): field for field in FIELDS[entity] for alias in (field, *_ALIASES[field])
    }
    if entity == "equipment":
        for alias in ("стоимость", "цена", "price", "тариф"):
            result[alias] = "daily_rate"
    return result


def map_headers(headers: list[str], entity: str) -> dict[str, str]:
    """Keep ambiguous second instances unassigned instead of overwriting data."""
    aliases = vocabulary(entity)
    result: dict[str, str] = {}
    for header in headers:
        field = aliases.get(canonical(header))
        if field and field not in result.values():
            result[header] = field
    return result
