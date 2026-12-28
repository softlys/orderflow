from decimal import ROUND_HALF_UP, Decimal

from app.core.errors import DomainError

CENT = Decimal("0.01")
MAX_AMOUNT = Decimal("9999999999999999.99")


def money(value: Decimal) -> Decimal:
    if abs(value) > MAX_AMOUNT:
        raise DomainError("amount_limit", "Сумма превышает допустимый предел", 422)
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def rental_price(daily: Decimal, weekly: Decimal, days: int) -> Decimal:
    """A weekly cap applies to each consecutive block, including the final part-week."""
    if days < 1 or daily < 0 or weekly < 0:
        raise DomainError("invalid_price", "Проверьте срок и тариф", 422)
    weeks, rest = divmod(days, 7)
    return money(weeks * min(daily * 7, weekly) + min(daily * rest, weekly))


def order_total(subtotal: Decimal, discount: Decimal, delivery: Decimal) -> Decimal:
    if discount < 0 or discount > subtotal or delivery < 0:
        raise DomainError("invalid_discount", "Скидка не может превышать сумму позиций", 422)
    return money(subtotal - discount + delivery)
