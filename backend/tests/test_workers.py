"""Exercise real PostgreSQL locking and checkpoints. Only external delivery is replaced."""

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.config import settings
from app.core.errors import DomainError
from app.core.events import enqueue, notify
from app.db.base import utcnow
from app.db.models import (
    Customer,
    Invitation,
    Membership,
    Notification,
    Order,
    OutboxEvent,
    Payment,
    Task,
    User,
)
from app.db.session import Session
from app.modules.crm.configuration import configure
from app.modules.crm.models import CRMDeal
from app.modules.crm.schemas import ConnectionUpdate
from app.modules.crm.service import on_order_change
from app.modules.imports import service as imports
from app.modules.imports.schemas import ValidationInput
from app.workers import delivery, runtime, scheduler, worker


async def test_real_reset_flow_retries_without_persisting_plain_tokens(
    auth: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent: list[str] = []
    me = (await auth.get("/api/v1/auth/me")).json()
    org_id = UUID(me["org_id"])

    async def mail(recipient: str, subject: str, body: str) -> None:
        assert recipient == me["email"]
        sent.append(body)
        if len(sent) == 1:
            raise DomainError("smtp", "private transport error", 503)

    monkeypatch.setattr(delivery, "send_mail", mail)
    forgot = await auth.post("/api/v1/auth/forgot", json={"email": me["email"]})
    assert forgot.status_code == 202
    assert await worker.run_once(org_id=org_id)
    async with Session.begin() as db:
        event = await db.scalar(select(OutboxEvent).where(OutboxEvent.org_id == org_id))
        assert event and event.status == "pending" and event.attempts == 1
        assert event.available_at > event.created_at and event.error == "DomainError"
        assert event.payload == {"member_id": me["member_id"]}
        assert not await db.scalar(select(Invitation.id).where(Invitation.org_id == org_id))
        event.available_at = utcnow() - timedelta(seconds=1)
    results = await asyncio.gather(worker.run_once(org_id=org_id), worker.run_once(org_id=org_id))
    assert sorted(results) == [False, True] and len(sent) == 2
    token = sent[-1].split("/reset?token=")[1].splitlines()[0]
    async with Session() as db:
        receipt = await db.get_one(OutboxEvent, event.id)
        assert receipt.status == "done" and receipt.attempts == 2 and not receipt.error
        invite = await db.scalar(select(Invitation).where(Invitation.org_id == org_id))
        assert invite and invite.token_hash != token and token not in str(receipt.payload)
    data = {"token": token, "password": uuid4().hex}
    assert (await auth.post("/api/v1/auth/reset", json=data)).status_code == 200
    assert (await auth.post("/api/v1/auth/reset", json=data)).status_code == 400
    assert (await auth.get("/api/v1/auth/me")).status_code == 401


async def test_external_channels_check_membership_org_and_current_preferences(
    db: AsyncSession,
    owner: Actor,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    member = await db.get_one(Membership, owner.member_id)
    member.telegram_id = 1234567
    member.preferences = {"telegram": True, "email": True, "web": True}
    monkeypatch.setattr(settings, "telegram_org_id", owner.org_id)
    sent: list[tuple[str, str]] = []

    async def mail(recipient: str, subject: str, body: str) -> None:
        sent.append(("email", body))

    async def telegram(recipient: int, message: str) -> None:
        assert recipient == member.telegram_id
        sent.append(("telegram", message))

    monkeypatch.setattr(delivery, "send_mail", mail)
    monkeypatch.setattr(delivery, "send_message", telegram)
    for _ in range(2):
        await notify(
            db, owner.org_id, member.id, "digest", "Сводка", "Новых заказов 2", "same", "/analytics"
        )
    assert await worker.process_one(db, org_id=owner.org_id)
    assert await worker.process_one(db, org_id=owner.org_id)
    assert not await worker.process_one(db, org_id=owner.org_id)
    assert sorted(channel for channel, _ in sent) == ["email", "telegram"]
    assert all("/analytics" in message for _, message in sent)
    await notify(db, owner.org_id, member.id, "digest", "Сводка", "Не отправлять", "cancelled")
    member.preferences = {"telegram": True, "email": False, "web": True}
    monkeypatch.setattr(settings, "telegram_org_id", uuid4())
    assert await worker.process_one(db, org_id=owner.org_id)
    assert await worker.process_one(db, org_id=owner.org_id)
    assert len(sent) == 2
    assert (
        await db.scalar(
            select(func.count())
            .select_from(OutboxEvent)
            .where(OutboxEvent.org_id == owner.org_id, OutboxEvent.status == "skipped")
        )
        == 2
    )


async def test_outbox_limits_attempts_and_reports_lost_import_permissions(
    db: AsyncSession,
    owner: Actor,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    preview = await imports.preview(
        db, owner, "a.csv", b"Name,Email\nDemo,demo@example.com", "customers"
    )
    job = await imports.validate(
        db, owner, preview.id, ValidationInput(mapping=preview.mapping, mode="create")
    )
    await imports.confirm(db, owner, job.id)
    member = await db.get_one(Membership, owner.member_id)
    member.active = False
    assert await worker.process_one(db, org_id=owner.org_id)
    assert job.status == "failed"
    assert not await db.scalar(select(Customer.id).where(Customer.org_id == owner.org_id))
    monkeypatch.setattr(settings, "worker_attempts", 2)
    await enqueue(db, owner.org_id, "notify.email", {"notification_id": "invalid"}, "malformed")
    assert await worker.process_one(db, org_id=owner.org_id)
    assert not await worker.process_one(db, org_id=owner.org_id)
    assert await worker.process_one(db, org_id=owner.org_id, now=utcnow() + timedelta(days=1))
    failed = await db.scalar(
        select(OutboxEvent).where(
            OutboxEvent.org_id == owner.org_id, OutboxEvent.key == "malformed"
        )
    )
    assert failed and failed.status == "failed" and failed.attempts == 2
    await enqueue(db, owner.org_id, "invalid", {}, "unknown")
    assert await worker.process_one(db, org_id=owner.org_id)
    assert not await worker.process_one(db, org_id=owner.org_id)


async def test_worker_applies_import_then_crm_without_double_effects(
    db: AsyncSession, owner: Actor
) -> None:
    proposal = await imports.preview(
        db, owner, "a.csv", b"Name,Email\nDemo,demo@example.com", "customers"
    )
    await imports.validate(
        db, owner, proposal.id, ValidationInput(mapping=proposal.mapping, mode="create")
    )
    job = await imports.confirm(db, owner, proposal.id)
    assert await worker.process_one(db, org_id=owner.org_id)
    assert job.status == "completed" and job.created == 1
    customer = await db.scalar(select(Customer).where(Customer.org_id == owner.org_id))
    assert customer
    await configure(db, owner, ConnectionUpdate(auto_sync=True))
    order = Order(
        org_id=owner.org_id,
        customer_id=customer.id,
        number="ORD-2026-000001",
        start_date=owner.today,
        end_date=owner.today + timedelta(days=1),
        currency="RUB",
    )
    db.add(order)
    await db.flush()
    await on_order_change(db, owner, order)
    await on_order_change(db, owner, order)
    assert await worker.process_one(db, org_id=owner.org_id)
    assert not await worker.process_one(db, org_id=owner.org_id)
    assert (
        await db.scalar(select(func.count(CRMDeal.id)).where(CRMDeal.org_id == owner.org_id)) == 1
    )


async def test_scheduler_uses_local_day_escalates_and_deduplicates(
    db: AsyncSession, owner: Actor
) -> None:
    now = datetime(2026, 8, 10, 14, 50, tzinfo=UTC)
    owner.org.timezone = "Europe/Moscow"
    owner.org.reminder_minutes = 30
    customer = Customer(org_id=owner.org_id, name="Демо", email="scheduler@example.com")
    manager_user = User(name="Менеджер", email=f"qa-{uuid4().hex}@example.com")
    db.add_all([customer, manager_user])
    await db.flush()
    manager = Membership(
        org_id=owner.org_id,
        user_id=manager_user.id,
        role="manager",
        preferences={"web": True, "digest": False},
    )
    db.add(manager)
    await db.flush()
    order = Order(
        org_id=owner.org_id,
        customer_id=customer.id,
        manager_id=manager.id,
        created_at=now - timedelta(hours=3),
        number="ORD-2026-000001",
        currency="RUB",
        status="issued",
        start_date=now.date() - timedelta(days=2),
        end_date=now.date(),
        deadline=now + timedelta(minutes=10),
    )
    db.add(order)
    db.add_all(
        [
            Task(
                org_id=owner.org_id,
                title="Проверить",
                assignee_id=manager.id,
                deadline=now - timedelta(hours=1),
            ),
            Task(
                org_id=owner.org_id,
                title="Позднее",
                assignee_id=manager.id,
                deadline=now + timedelta(hours=1),
            ),
            Task(
                org_id=owner.org_id,
                title="Готово",
                assignee_id=manager.id,
                deadline=now,
                status="done",
            ),
        ]
    )
    await db.flush()
    for kind, amount in (("payment", 200), ("refund", 50), ("deposit", 999)):
        db.add(
            Payment(
                org_id=owner.org_id,
                order_id=order.id,
                created_at=now,
                kind=kind,
                amount=Decimal(amount),
            )
        )
    assert await scheduler.schedule_org(db, owner.org, now) == 4
    assert await scheduler.schedule_org(db, owner.org, now) == 0
    before = (
        await db.scalars(select(Notification).where(Notification.org_id == owner.org_id))
    ).all()
    assert sorted(n.kind for n in before) == [
        "order.due",
        "rental.return_due",
        "task.overdue",
        "task.overdue",
    ]
    assert {n.member_id for n in before if n.kind == "task.overdue"} == {
        manager.id,
        owner.member_id,
    }
    later = now + timedelta(minutes=20)
    assert await scheduler.schedule_org(db, owner.org, later) == 3
    assert await scheduler.schedule_org(db, owner.org, later) == 0
    digest = await db.scalar(
        select(Notification).where(
            Notification.org_id == owner.org_id, Notification.kind == "digest"
        )
    )
    assert digest and digest.member_id == owner.member_id and "150.00 RUB" in digest.body
    assert await scheduler.schedule_org(db, owner.org, later + timedelta(days=1)) > 0
    assert await db.scalar(
        select(Notification.id).where(
            Notification.org_id == owner.org_id, Notification.kind == "rental.overdue"
        )
    )


async def test_scheduler_concurrent_processes_and_health(auth: httpx.AsyncClient) -> None:
    org_id = UUID(auth.headers["X-Org-ID"])
    now = datetime(2026, 8, 10, 17, tzinfo=UTC)
    results = await asyncio.gather(
        scheduler.run_once(now, org_id=org_id), scheduler.run_once(now, org_id=org_id)
    )
    assert sorted(results) == [0, 1]
    assert (await auth.get("/api/v1/notifications")).json()["total"] == 1
    assert await runtime.heartbeat("worker-test")
    assert await runtime.heartbeat("worker-test", check=True)
    with pytest.raises(ValueError):
        await scheduler.run_once(datetime(2026, 8, 10), org_id=org_id)
