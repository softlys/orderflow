from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.events import audit, notify, notify_managers
from app.db.models import Membership, Order, OrderHistory


async def changed(
    db: AsyncSession,
    actor: Actor,
    order: Order,
    action: str,
    reason: str | None = None,
    *,
    history: bool = False,
) -> None:
    if history:
        db.add(
            OrderHistory(
                org_id=actor.org_id,
                order_id=order.id,
                status=order.status,
                actor_name=actor.name,
                reason=reason,
            )
        )
    details = {"version": order.version, "status": order.status, "total": str(order.total)}
    if reason:
        details["reason"] = reason
    await audit(db, actor, action, "order", order.id, details)
    title = {
        "order.created": "Новый заказ",
        "order.assigned": "Назначен исполнитель",
        "rental.extended": "Аренда продлена",
        "rental.returned": "Возврат оборудования",
        "order.status": "Изменён статус заказа",
    }.get(action, "Заказ обновлён")
    body = f"{order.number} · {order.start_date:%d.%m.%Y} – {order.end_date:%d.%m.%Y}"
    key = f"{action}:{order.id}:{order.version}"
    link = f"/orders/{order.id}"
    await notify_managers(db, actor.org_id, action, title, body, key, link)
    customer_member = await db.scalar(
        select(Membership.id).where(
            Membership.org_id == order.org_id,
            Membership.customer_id == order.customer_id,
            Membership.active,
        )
    )
    for member_id in {customer_member, order.assignee_id}:
        if member_id:
            await notify(db, actor.org_id, member_id, action, title, body, key, link)
    if actor.org.features.get("crm"):
        from app.modules.crm.service import on_order_change

        await on_order_change(db, actor, order)
