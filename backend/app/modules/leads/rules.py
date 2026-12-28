"""Deterministic Russian/English extraction. Weekdays without a date remain unresolved."""

import re
from datetime import date, timedelta
from decimal import Decimal

from .schemas import Extraction, Product

_NUMBERS = {
    "один": 1,
    "одну": 1,
    "одна": 1,
    "одного": 1,
    "one": 1,
    "a": 1,
    "an": 1,
    "два": 2,
    "две": 2,
    "пару": 2,
    "двух": 2,
    "two": 2,
    "три": 3,
    "трех": 3,
    "three": 3,
    "четыре": 4,
    "четырех": 4,
    "four": 4,
    "пять": 5,
    "пяти": 5,
    "five": 5,
    "шесть": 6,
    "six": 6,
    "семь": 7,
    "seven": 7,
    "восемь": 8,
    "eight": 8,
    "девять": 9,
    "nine": 9,
    "десять": 10,
    "ten": 10,
    "одиннадцать": 11,
    "двенадцать": 12,
    "двадцать": 20,
}
_COUNT = rf"\b(\d{{1,5}}|{'|'.join(_NUMBERS)})\b"
_UNITS = r"(?:шт(?:ук[аи]?)?\.?|ед(?:иниц[уы]?)?\.?|pieces?|units?|pcs?)"
_PRODUCTS = {
    "Генератор": r"(?:электро|бензо|дизель[- ]?)?генератор[а-я]*|generators?",
    "Компрессор": r"компрессор[а-я]*|compressors?",
    "Перфоратор": r"перфоратор[а-я]*|hammer drills?",
    "Шуруповёрт": r"шуруповерт[а-я]*|screwdrivers?",
    "Дрель": r"дрел[а-я]+|drills?",
    "Бетономешалка": r"бетономешал[а-я]+|бетоносмесител[а-я]+|concrete mixers?",
    "Виброплита": r"виброплит[а-я]+|plate compactors?",
    "Отбойный молоток": r"отбойн[а-я]+ молот[а-я]+|jackhammers?",
    "Лестница": r"лестниц[а-я]+|стремян[а-я]+|ladders?",
    "Пылесос": r"пылесос[а-я]*|vacuum cleaners?",
    "Мойка высокого давления": r"мойк[а-я]+(?: высокого давления)?|pressure washers?",
    "Поломоечная машина": r"поломоечн[а-я]+ машин[а-я]+|floor scrubbers?",
    "Прожектор": r"прожектор[а-я]*|floodlights?",
    "Световая башня": r"(?:светов|осветительн)[а-я]+ (?:башн|мачт)[а-я]+|light towers?",
    "Сварочный аппарат": r"сварочн[а-я]+ (?:аппарат|инвертор)[а-я]*|сварк[а-я]+|welders?",
    "Палатка": r"палат[а-я]+|tents?",
    "Шатёр": r"шат(?:ер|р[а-я]+)|marquees?",
    "Колонка": r"(?:акустическ[а-я]+ )?колон[а-я]+|speakers?",
    "Проектор": r"проектор[а-я]*|projectors?",
    "Обогреватель": r"обогревател[а-я]+|heaters?",
    "Тепловая пушка": r"теплов[а-я]+ пуш[а-я]+|heat guns?",
    "Пила": r"(?:бензо|электро|дисков[а-я]+ )?пил[ауы]|(?:chain)?saws?",
    "Шлифмашина": r"болгарк[а-я]+|шлифмашин[а-я]+|grinders?",
}
_PATTERN = re.compile(
    r"\b(?:" + "|".join(f"(?P<p{i}>{text})" for i, text in enumerate(_PRODUCTS.values())) + r")\b"
)
_MONEY = r"(\d{1,3}(?:[ \u00a0\u202f]\d{3}){1,3}|\d{1,12})(?:[,.](\d{1,2}))?"
_SCALE = r"\s*(тыс(?:яч[аиу]?)?\.?|млн\.?|[kк])?"
_MONEY_UNIT = r"(?:руб(?:л[ьяей]+)?\.?|доллар[а-я]*|евро|rub|usd|eur|[$₽€])"
_QUESTIONS = {
    "items": "Какое оборудование вам нужно?",
    "quantity": "Сколько единиц каждой позиции требуется?",
    "rental_days": "На какой срок нужна аренда?",
    "delivery_method": "Нужна доставка или удобнее самовывоз?",
    "delivery_address": "Укажите адрес доставки.",
    "generator_power": "Какая мощность генератора нужна в кВт?",
    "confirmed_delivery_date": "Подтвердите точную дату начала аренды.",
    "details": "Уточните, пожалуйста, чем мы можем помочь.",
    "order_number": "Уточните номер заказа и опишите проблему.",
}


def _integer(value: str) -> int:
    return int(value) if value.isdecimal() else _NUMBERS[value]


def _products(text: str) -> list[Product]:
    items: list[Product] = []
    for match in _PATTERN.finditer(text):
        if len(items) == 20:
            break
        name = list(_PRODUCTS)[int((match.lastgroup or "p0")[1:])]
        prefix = text[max(0, match.start() - 70) : match.start()]
        tail = text[match.end() : match.end() + 40]
        quantity = re.search(
            _COUNT
            + rf"(?:\s*{_UNITS})?\s+(?:(?:дизельн|бензинов|строительн|мощн|промышленн)[а-я]+\s+)?$",
            prefix,
        )
        if not quantity:
            quantity = re.match(r"\s*(?:[:—–xх-]\s*)?" + _COUNT + rf"\s*{_UNITS}", tail)
        count = _integer(quantity[1]) if quantity else None
        if count is not None and not 1 <= count <= 10_000:
            count = None
        items.append(Product(product=name, quantity=count))
    return items


def _duration(text: str) -> int | None:
    match = re.search(
        _COUNT + r"\s*(дней|дн[яий]|день|сут(?:ки|ок)?|недел[а-я]+|days?|weeks?)\b",
        text,
    )
    if match:
        days = _integer(match[1]) * (7 if match[2].startswith(("недел", "week")) else 1)
        return days if 1 <= days <= 3650 else None
    if re.search(r"\bна (?:сутки|день)\b", text):
        return 1
    if "на неделю" in text:
        return 7
    return None


def _budget(text: str) -> Decimal | None:
    match = re.search(
        r"\b(?:бюджет(?:ом)?|budget|max(?:imum)?)[\s:—–-]*(?:(?:до|up to)\s+)?[$€₽]?\s*"
        + _MONEY
        + _SCALE
        + r"(?!\d)(?![.:/]\d)(?!\s*(?:дн|сут|нед|квт|days?))",
        text,
    )
    if not match:
        match = re.search(r"\b" + _MONEY + _SCALE + r"\s*" + _MONEY_UNIT, text)
    if not match:
        match = re.search(r"(?:до|up to)\s+" + _MONEY + _SCALE.removesuffix("?") + r"\b", text)
    if not match:
        return None
    amount = Decimal("".join(match[1].split()) + "." + (match[2] or "0"))
    if match[3]:
        amount *= 1_000_000 if match[3].startswith("млн") else 1000
    return amount if 0 < amount < 10**12 else None


def _date(text: str, today: date) -> date | None:
    """Resolve unambiguous expressions only. A specific weekday still needs confirmation."""
    value: date | None = None
    iso = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", text)
    local = re.search(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4})\b", text)
    try:
        if iso:
            value = date.fromisoformat(iso[0])
        elif local:
            value = date(int(local[3]), int(local[2]), int(local[1]))
        elif re.search(r"\bпослезавтра\b|day after tomorrow", text):
            value = today + timedelta(days=2)
        elif re.search(r"\b(?:завтра|tomorrow)\b", text):
            value = today + timedelta(days=1)
        elif re.search(r"\b(?:сегодня|today)\b", text):
            value = today
    except ValueError:
        return None
    return value if value and value >= today else None


def enrich(result: Extraction, message: str) -> Extraction:
    """Derive questions locally, including for edited or remote results."""
    missing: list[str] = []
    if result.intent in {"rental_request", "price_request"}:
        if not result.items:
            missing.append("items")
        if any(item.quantity is None for item in result.items):
            missing.append("quantity")
        if result.rental_days is None:
            missing.append("rental_days")
        if result.delivery_required is None:
            missing.append("delivery_method")
        elif result.delivery_required and not re.search(
            r"\b(?:ул\.|улица|проспект|переулок|пр-т|наб\.|street|avenue)\s+[^,\n]{2,40},?\s+\d+",
            message.casefold(),
        ):
            missing.append("delivery_address")
        if any(re.search("генератор|generator", p.product.casefold()) for p in result.items):
            if not re.search(r"\d\s*(?:квт|kw|ква|kva)\b", message.casefold()):
                missing.append("generator_power")
        if result.delivery_date is None:
            missing.append("confirmed_delivery_date")
    elif result.intent == "support":
        missing.append("order_number")
    else:
        missing.append("details")
    return result.model_copy(update={"missing_fields": missing})


def questions(result: Extraction) -> list[str]:
    return [_QUESTIONS[field] for field in result.missing_fields if field in _QUESTIONS]


def draft(result: Extraction) -> str:
    prompt = " ".join(questions(result))
    if not prompt:
        prompt = "Менеджер проверит наличие и стоимость и свяжется с вами для подтверждения."
    return f"Здравствуйте! Спасибо за обращение. {prompt}"


def extract(message: str, today: date, currency: str) -> Extraction:
    text = " ".join(message.casefold().replace("ё", "е").split())
    items = _products(text)
    support = re.search(
        r"слома|не работает|поломк|вернуть|продлить|отмен|support|broken|cancel", text
    )
    price = re.search(r"сколько стоит|какая цена|прайс|цен[ау] на|how much|price", text)
    rental = bool(items or re.search(r"аренд|прокат|взять|снять|rent|hire", text))
    delivery = None
    if re.search(r"без доставки|самовывоз|заберу сам|pick[- ]?up|no delivery", text):
        delivery = False
    elif re.search(r"достав|привез|привоз|deliver|ship", text):
        delivery = True
    if re.search(r"\b(?:usd|доллар[а-я]*)\b|\$", text):
        currency = "USD"
    elif re.search(r"\b(?:eur|евро)\b|€", text):
        currency = "EUR"
    elif re.search(r"\b(?:rub|руб[а-я]*)\b|₽", text):
        currency = "RUB"
    urgent = re.search(r"срочно|срочн[аяо]|немедленно|как можно скорее|urgent|asap", text)
    return enrich(
        Extraction(
            intent="support"
            if support
            else "price_request"
            if price
            else "rental_request"
            if rental
            else "other",
            items=items,
            rental_days=_duration(text),
            budget=_budget(text),
            currency=currency,
            delivery_required=delivery,
            delivery_date=_date(text, today),
            priority="high" if urgent else "normal",
        ),
        message,
    )
