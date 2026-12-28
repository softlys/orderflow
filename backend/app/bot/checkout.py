"""Preview and submit use the exact same request object as the public API."""

import json
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select

from app.bot.context import PAGE_SIZE, Chat, InvalidInput
from app.bot.locale import short
from app.bot.state import Cart, Stage, View
from app.core.security import digest
from app.db.models import Equipment
from app.modules.orders.schemas import LineInput, OrderInput
from app.modules.orders.service import create_order, quote


def request(c: Chat) -> OrderInput:
    cart = c.d.cart
    if not cart.lines or not cart.start or not cart.end or cart.start < c.today:
        raise InvalidInput(c.t("Уточните даты и состав заказа.", "Check your dates and items."))
    return OrderInput(
        customer_id=c.customer_id,
        items=[LineInput(equipment_id=k, quantity=v) for k, v in cart.lines.items()],
        source="telegram",
        start_date=cart.start,
        end_date=cart.end,
        address=cart.address,
        delivery_fee=c.org.delivery_fee if cart.address else Decimal(0),
    )


def available(result: dict[str, Any]) -> bool:
    return all(row["available"] >= row["quantity"] for row in result["items"])


def terms(c: Chat, result: dict[str, Any]) -> str:
    """Include every item across pages, but exclude changing counts of remaining stock."""
    snapshot = {
        "request": request(c).model_dump(mode="json"),
        "totals": {
            k: result[k] for k in ("subtotal", "delivery_fee", "total", "deposit", "currency")
        },
        "lines": [
            {k: row[k] for k in ("equipment_id", "name", "sku", "quantity", "total")}
            for row in result["items"]
        ],
    }
    return digest(json.dumps(snapshot, sort_keys=True, default=str))


def receipt(c: Chat, result: dict[str, Any]) -> str:
    t, cart = c.t, c.d.cart
    assert cart.start and cart.end
    currency = result["currency"]
    period = f"{t.date(cart.start)} → {t.date(cart.end)}"
    lines = [
        t("Проверьте заказ", "Review your order"),
        period + t(f" · {result['days']} сут.", f" · {result['days']} days"),
        cart.address or t("Самовывоз", "Pickup"),
        "",
    ]
    if len(result["items"]) > PAGE_SIZE:
        lines.append(t("Всего позиций", "Items in order") + f" · {len(result['items'])}")
    for row in result["items"][c.offset : c.offset + PAGE_SIZE]:
        lines.append(
            f"{short(row['name'], 60)} × {row['quantity']} · {t.money(row['total'], currency)}"
        )
    lines.extend(
        [
            "",
            t("Аренда", "Rental") + " · " + t.money(result["subtotal"], currency),
            t("Доставка", "Delivery") + " · " + t.money(result["delivery_fee"], currency),
            t("Итого", "Total") + " · " + t.money(result["total"], currency),
            t("Возвратный залог отдельно", "Refundable deposit, separate")
            + " · "
            + t.money(result["deposit"], currency),
            "",
            t(
                "Резерв появится после подтверждения менеджером.",
                "The reservation starts after manager approval.",
            ),
        ]
    )
    return "\n".join(lines)


async def _cart(c: Chat) -> View:
    d, t = c.d, c.t
    cart = d.cart
    if not cart.lines:
        view = View(d, t("Корзина пуста.", "Your cart is empty."))
        view.row((t("В каталог", "Browse catalog"), "catalog"))
        return view

    rows = (
        await c.db.scalars(
            select(Equipment).where(Equipment.org_id == c.org.id, Equipment.id.in_(cart.lines))
        )
    ).all()
    items = {item.id: item for item in rows}
    lines = [t("Ваша корзина", "Your cart") + f" · {len(cart.lines)}"]
    if cart.start and cart.end:
        lines.append(f"{t.date(cart.start)} → {t.date(cart.end)}")
    can_order = bool(
        cart.start
        and cart.start >= c.today
        and cart.end
        and len(items) == len(cart.lines)
        and all(item.status == "available" for item in rows)
    )
    d.screen.page = min(d.screen.page, (len(cart.lines) - 1) // PAGE_SIZE)
    view = View(d, "")
    for key, quantity in list(cart.lines.items())[c.offset : c.offset + PAGE_SIZE]:
        item = items.get(key)
        name = short(item.name, 32) if item else t("Товар удалён", "Removed item")
        remove = (t("Убрать", "Remove"), f"remove:{key}")
        if item and item.status == "available":
            view.row((f"{name} × {quantity}", f"quantity:{key}"), remove)
        else:
            view.row((t(f"Убрать · {name}", f"Remove · {name}"), remove[1]))
    view.pagination(len(cart.lines) > c.offset + PAGE_SIZE)
    if can_order:
        result = await quote(c.db, c.member, request(c))
        can_order = available(result)
        if can_order:
            lines.append(
                t("Аренда без доставки", "Rental before delivery")
                + " · "
                + t.money(result["subtotal"], result["currency"])
            )
    if not can_order:
        lines.append(
            t(
                "Проверьте даты и остатки. Измените количество или удалите недоступную позицию.",
                "Check your dates and availability. Adjust quantity or remove unavailable items.",
            )
        )
    view.text = "\n".join(lines)
    view.row(
        (t("Изменить даты", "Change dates"), "period"), (t("Добавить ещё", "Add more"), "catalog")
    )
    if can_order:
        view.row((t("К оформлению ›", "Checkout ›"), "delivery"))
    return view


async def checkout(c: Chat) -> View:
    d, t = c.d, c.t
    if d.screen.stage == Stage.CART:
        return await _cart(c)
    if d.screen.stage == Stage.DELIVERY:
        view = View(d, t("Как получить заказ?", "How would you like to receive your order?"))
        fee = t.money(c.org.delivery_fee, c.org.currency)
        view.row((t("Самовывоз", "Pickup"), "pickup"))
        view.row((t(f"Доставка · {fee}", f"Delivery · {fee}"), "address"))
        return view
    if d.screen.stage == Stage.ADDRESS:
        return View(d, t("Укажите полный адрес доставки.", "Enter the full delivery address."))

    result = await quote(c.db, c.member, request(c))
    if not available(result):
        d.go(Stage.CART, replace=True)
        return await _cart(c)
    d.cart.reviewed = terms(c, result)
    view = View(d, receipt(c, result))
    view.pagination(len(result["items"]) > c.offset + PAGE_SIZE)
    view.row((t("Подтвердить заказ", "Confirm order"), "checkout"))
    return view


async def submit(c: Chat) -> None:
    data = request(c)
    result = await quote(c.db, c.member, data)
    if not available(result):
        c.d.go(Stage.CART, replace=True)
        return
    if c.d.cart.reviewed != terms(c, result):
        c.notice = c.t(
            "Условия изменились. Проверьте сумму ещё раз.",
            "The terms have changed. Please review the total again.",
        )
        return
    order = await create_order(c.db, c.member, data, str(c.d.cart.checkout))
    # create_order acquired the counter, customer and stock locks in the canonical
    # order. A rate change between preview and lock must roll back this whole step.
    await c.db.refresh(c.org)
    verified = await quote(c.db, c.member, request(c))
    if terms(c, verified) != c.d.cart.reviewed:
        raise InvalidInput(
            c.t(
                "Условия изменились. Проверьте сумму ещё раз.",
                "The terms have changed. Please review the total again.",
            )
        )
    c.notice = c.t(f"Заказ {order.number} создан.", f"Order {order.number} placed.")
    c.d.home(discard=True)
    c.d.go(Stage.ORDER, str(order.id))


def repeat(c: Chat, detail: dict[str, Any]) -> None:
    c.d.cart = Cart(
        lines={UUID(str(item["equipment_id"])): item["quantity"] for item in detail["items"]}
    )
    c.d.go(Stage.START)
    c.notice = c.t(
        "Позиции скопированы. Условия будут пересчитаны.",
        "Items copied. We will recalculate the price.",
    )
