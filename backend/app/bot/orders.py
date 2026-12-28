"""Shared order cards. Incoming callbacks never supply a trusted entity ID."""

from uuid import UUID

from sqlalchemy import select

from app.bot.checkout import repeat
from app.bot.context import PAGE_SIZE, Chat, InvalidInput
from app.bot.locale import short
from app.bot.state import Stage, View
from app.db.base import utcnow
from app.db.models import Membership, Order, User
from app.modules.activity.service import comment
from app.modules.orders.policy import CLOSED, visible
from app.modules.orders.service import assign, order_detail, review, transition


async def _list(c: Chat) -> View:
    d, t = c.d, c.t
    query = visible(c.member)
    if c.manager:
        active = Order.status.notin_(CLOSED)
        if d.screen.key == "new":
            query = query.where(Order.status == "new")
        elif d.screen.key == "open":
            query = query.where(active, Order.assignee_id.is_(None))
        elif d.screen.key == "late":
            query = query.where(active, Order.deadline < utcnow())
        elif d.screen.key == "deadlines":
            query = query.where(active, Order.deadline.is_not(None)).order_by(Order.deadline)
    rows = (
        await c.db.scalars(
            query.order_by(Order.created_at.desc(), Order.id).offset(c.offset).limit(PAGE_SIZE + 1)
        )
    ).all()
    title = {
        "new": t("Новые заявки", "New requests"),
        "open": t("Без исполнителя", "Unassigned"),
        "late": t("Просроченные заказы", "Overdue orders"),
        "deadlines": t("Ближайшие дедлайны", "Upcoming deadlines"),
    }.get(d.screen.key, t("Заказы", "Orders"))
    view = View(d, title if rows else title + "\n" + t("Заказов пока нет.", "No orders yet."))
    for row in rows[:PAGE_SIZE]:
        label = (
            t.deadline(row.deadline, c.org.timezone)
            if d.screen.key in {"deadlines", "late"}
            else t.label(row.status)
        )
        view.row((f"{row.number} · {label}", f"order:{row.id}"))
    view.pagination(len(rows) > PAGE_SIZE)
    view.row((t("Найти по номеру", "Find by number"), "search"))
    return view


async def _employees(c: Chat) -> View:
    c.member.require("orders.write")
    t, d = c.t, c.d
    rows = (
        await c.db.execute(
            select(Membership.id, User.name, Membership.role)
            .join(User, User.id == Membership.user_id)
            .where(
                Membership.org_id == c.org.id,
                Membership.active,
                Membership.available,
                User.active,
                Membership.role.in_(("employee", "warehouse", "courier")),
            )
            .order_by(User.name, Membership.id)
            .offset(c.offset)
            .limit(PAGE_SIZE + 1)
        )
    ).all()
    view = View(
        d,
        t("Назначение · выберите сотрудника", "Assignment · Choose a team member")
        if rows
        else t("Свободных сотрудников нет.", "No staff available."),
    )
    view.row((t("Подобрать автоматически", "Assign automatically"), "assign:auto"))
    for member_id, name, role in rows[:PAGE_SIZE]:
        view.row((short(name, 25) + " · " + t.label(role), f"assign:{member_id}"))
    view.pagination(len(rows) > PAGE_SIZE)
    return view


async def order_view(c: Chat) -> View:
    d, t = c.d, c.t
    match d.screen.stage:
        case Stage.SEARCH:
            return View(
                d,
                t(
                    "Пришлите номер заказа, например ORD-2026-000001.",
                    "Send the order number, e.g. ORD-2026-000001.",
                ),
            )
        case Stage.ORDERS:
            return await _list(c)
        case Stage.ASSIGN:
            return await _employees(c)
        case Stage.CANCEL:
            return View(
                d,
                t(
                    "Для отмены пришлите причину. Отправка сообщения отменит заказ.",
                    "Send a reason to confirm cancellation. This will cancel the order.",
                ),
            )
        case Stage.REPLY:
            return View(
                d,
                t(
                    "Напишите открытый комментарий к заказу. Он будет виден клиенту.",
                    "Enter a public order comment. It will be visible to the customer.",
                ),
            )

    order = await order_detail(c.db, c.member, d.screen.id)
    d.screen.version = order["version"]
    if d.screen.stage == Stage.DUPLICATE and order.get("possible_duplicate_id"):
        c.member.require("orders.write")
        previous = await order_detail(c.db, c.member, UUID(str(order["possible_duplicate_id"])))
        view = View(
            d,
            t(
                f"Заказы {order['number']} и {previous['number']} похожи. Подтвердите отдельную заявку только после сверки с клиентом.",
                f"Orders {order['number']} and {previous['number']} look alike. Check with the customer before keeping both.",
            ),
        )
        view.row((t("Это отдельная заявка", "Keep both orders"), "distinct"))
        return view
    if d.screen.stage == Stage.ORDER_STATUS:
        c.member.require("orders.write")
        view = View(d, t("Выберите следующий этап", "Choose the next stage"))
        for status in order["transitions"]:
            operation = {"assigned": "team", "cancelled": "cancel_order"}.get(
                status, f"move:{status}"
            )
            view.row((t.label(status), operation))
        return view

    lines = [
        f"{order['number']} · {t.label(order['status'])}",
        t("Аренда", "Rental") + f" · {t.date(order['start_date'])} → {t.date(order['end_date'])}",
        short(order["address"], 200) if order.get("address") else t("Самовывоз", "Pickup"),
        "",
    ]
    lines.extend(
        f"• {short(item['name'], 55)} × {item['quantity']}"
        for item in order["items"][c.offset : c.offset + PAGE_SIZE]
    )
    lines += [
        "",
        t("Итого", "Total") + " · " + t.money(order["total"], order["currency"]),
        t("Залог", "Deposit") + " · " + t.money(order["deposit"], order["currency"]),
        t.label(order["payment_status"]),
    ]
    if order.get("cancel_reason"):
        lines.append(
            t("Причина отмены", "Cancellation reason") + " · " + short(order["cancel_reason"], 160)
        )
    if c.manager:
        customer = order.get("customer") or {}
        lines += [
            "",
            t("Клиент", "Customer") + " · " + short(order["customer_name"], 60),
            customer.get("phone") or customer.get("email") or "",
            t("Исполнитель", "Assignee") + " · " + (order.get("assignee_name") or "—"),
            t("Дедлайн", "Due") + " · " + t.deadline(order.get("deadline"), c.org.timezone),
        ]
    history = order.get("history") or []
    if history:
        lines += ["", t("Этапы заказа", "Order history")]
        for row in sorted(history, key=lambda x: str(x["created_at"]))[-6:]:
            lines.append(
                t.deadline(row["created_at"], c.org.timezone) + " · " + t.label(row["status"])
            )
    view = View(d, "\n".join(lines))
    view.pagination(len(order["items"]) > c.offset + PAGE_SIZE)
    if c.manager:
        if order.get("possible_duplicate_id"):
            view.row(
                (
                    t("Открыть похожий заказ", "View possible duplicate"),
                    f"order:{order['possible_duplicate_id']}",
                )
            )
            view.row((t("Проверить совпадение", "Review match"), "compare"))
        if "confirmed" in order["transitions"]:
            view.row((t("Подтвердить заказ", "Confirm order"), "move:confirmed"))
        if order["transitions"]:
            view.row((t("Изменить статус", "Change status"), "order_status"))
        if order["status"] in {"confirmed", "assigned"}:
            view.row((t("Назначить исполнителя", "Assign staff"), "team"))
        view.row((t("Написать клиенту", "Contact customer"), "reply"))
    else:
        view.row((t("Повторить заказ", "Order again"), "repeat"))
        if "cancelled" in order["transitions"]:
            view.row((t("Отменить заказ", "Cancel order"), "cancel_order"))
        view.row((t("Связаться с менеджером", "Contact manager"), "support"))
    return view


async def _find(c: Chat) -> None:
    query = (
        visible(c.member).with_only_columns(Order.id).where(Order.number == c.text(1, 50).upper())
    )
    key = await c.db.scalar(query)
    if key is None:
        raise InvalidInput(
            c.t("Заказ не найден. Проверьте номер.", "No match. Check your order number.")
        )
    c.d.go(Stage.ORDER, str(key))


async def handle_order(c: Chat, op: str, arg: str) -> None:
    d, t = c.d, c.t
    screen = d.screen
    if screen.stage == Stage.SEARCH:
        await _find(c)
        return
    if op in {"order_status", "team", "reply", "cancel_order", "compare"}:
        target = {
            "order_status": Stage.ORDER_STATUS,
            "team": Stage.ASSIGN,
            "reply": Stage.REPLY,
            "cancel_order": Stage.CANCEL,
            "compare": Stage.DUPLICATE,
        }[op]
        d.go(target, screen.key, version=screen.version)
        return
    if op == "repeat":
        repeat(c, await order_detail(c.db, c.member, screen.id))
        return
    if screen.stage == Stage.CANCEL:
        await transition(c.db, c.member, screen.id, "cancelled", screen.version, c.text(2, 300))
        c.notice = t("Заказ отменён.", "Order cancelled.")
    elif screen.stage == Stage.REPLY:
        c.member.require("orders.write")
        await comment(c.db, c.member, "order", screen.id, c.text(1, 1500))
        c.notice = t("Комментарий опубликован.", "Comment published.")
    elif op == "assign":
        c.member.require("orders.write")
        order = await assign(
            c.db, c.member, screen.id, screen.version, UUID(arg) if arg != "auto" else None
        )
        c.notice = (
            t("Исполнитель назначен.", "Staff assigned.")
            if order.assignee_id
            else t("Заказ остался в очереди.", "Order remains in the queue.")
        )
    elif op == "move":
        c.member.require("orders.write")
        await transition(c.db, c.member, screen.id, arg, screen.version)
        c.notice = t("Статус изменён.", "Status changed.")
    elif op == "distinct":
        await review(c.db, c.member, screen.id, screen.version)
        c.notice = t("Подтверждена отдельная заявка.", "Both orders retained.")
    else:
        raise InvalidInput(t("Выберите действие.", "Choose an action."))
    d.home()
    d.go(Stage.ORDER, screen.key)
