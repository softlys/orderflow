"""End-to-end bot role flows with Redis FSM, PostgreSQL and an offline Telegram session."""

import asyncio
from base64 import b64encode
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from typing import Any
from uuid import UUID, uuid4

import pytest
from conftest import cleanup
from PIL import Image
from sqlalchemy import func, select

from app.bot.models import TelegramReceipt
from app.bot.simulator import ChatMessage, SimulationInput, SimulationOutput, simulate, synthetic_id
from app.core.access import Actor, get_actor
from app.db.base import utcnow
from app.db.models import (
    Attachment,
    Category,
    Comment,
    Customer,
    Equipment,
    Membership,
    Notification,
    Order,
    Organization,
    Task,
    User,
)
from app.db.session import Session
from app.modules.leads.models import Lead


@dataclass
class Studio:
    owner: Actor
    employee: Actor
    item_id: UUID


@pytest.fixture
async def studio() -> AsyncIterator[Studio]:
    # The dispatcher opens its own transactions. This fixture owns one disposable tenant.
    async with Session.begin() as db:
        org = Organization(name="Тест · Сценарии", delivery_fee=Decimal("25.50"))
        user = User(name="Тест Владелец", email=f"owner-{uuid4().hex}@example.test")
        worker = User(name="Тест Сотрудник", email=f"staff-{uuid4().hex}@example.test")
        db.add_all([org, user, worker])
        await db.flush()
        primary = Membership(org_id=org.id, user_id=user.id, role="owner")
        employee = Membership(org_id=org.id, user_id=worker.id, role="employee")
        category = Category(org_id=org.id, name="Компрессоры")
        db.add_all([primary, employee, category])
        await db.flush()
        item = Equipment(
            org_id=org.id,
            category_id=category.id,
            sku="TEST-AC",
            name="Компрессор 24 л",
            quantity=4,
            daily_rate=Decimal("100.50"),
            weekly_rate=Decimal("500.00"),
            deposit=Decimal("150.00"),
            specs={"Питание": "220 В"},
        )
        db.add(item)
        await db.flush()
        owner = await get_actor(db, org.id, primary.id)
        staff = await get_actor(db, org.id, employee.id)
    try:
        yield Studio(owner, staff, item.id)
    finally:
        await cleanup(org.id)


class Dialogue:
    def __init__(self, actor: Actor, *, as_customer: bool = False):
        self.actor = actor
        self.customer = as_customer
        self.page = ChatMessage(text="", keyboard=[])
        self.role = ""

    def button(self, prefix: str) -> str:
        matches = [
            button.callback_data
            for row in self.page.keyboard
            for button in row
            if button.text.startswith(prefix)
        ]
        assert len(matches) == 1 and matches[0], (prefix, self.page)
        return matches[0]

    async def send(self, **payload: Any) -> str:
        data = SimulationInput(as_customer=self.customer, **payload)
        result = await simulate(self.actor, data)
        self.page, self.role = result.messages[-1], result.role
        return self.page.text

    async def click(self, prefix: str) -> str:
        return await self.send(callback_data=self.button(prefix))

    async def say(self, text: str) -> str:
        return await self.send(text=text)

    async def register(self) -> None:
        await self.say("/start")
        await self.click("Создать профиль")
        await self.say("Учебный клиент")
        assert "создан" in await self.say("+1 202 555 0142")
        assert self.role == "customer"

    async def cart(self) -> None:
        await self.click("Оформить заказ")
        await self.click("Сегодня")
        await self.click("3 сут.")
        await self.click("Компрессоры")
        assert "220 В" in await self.click("Компрессор 24")
        await self.click("Выбрать количество")
        assert "Доступно" in await self.say("8")
        assert "603,00 RUB" in await self.click("2")


async def test_guest_registration_navigation_and_manager_inbox(studio: Studio) -> None:
    chat = Dialogue(studio.owner, as_customer=True)
    await chat.say("/start")
    assert chat.role == "guest"
    assert "Привязка" in await chat.say(f"/start {uuid4().hex}")
    assert "Напишите имя" in await chat.click("Создать профиль")
    await chat.say("Синтетический клиент")
    assert "Проверьте номер" in await chat.say("invalid")
    assert "Напишите имя" in await chat.click("‹ Назад")
    await chat.say("Клиент для проверки")
    await chat.say("+1-202-555-0145")
    assert chat.role == "customer"
    assert "+12025550145" in await chat.click("Мой профиль")
    await chat.click("Главное меню")
    assert "Customer" in await chat.click("English")
    assert "Never send passwords" in await chat.click("Help")
    await chat.click("Main menu")
    await chat.click("Русский")
    assert "Неизвестная команда" in await chat.say("/unknown")
    await chat.click("Связаться с менеджером")
    assert "передано" in await chat.say("Уточните правила выдачи")
    await chat.click("Заявка текстом")
    assert "не создан" in await chat.say("Нужны два компрессора на три дня")
    async with Session.begin() as db:
        member = (
            await db.scalars(
                select(Membership).where(
                    Membership.org_id == studio.owner.org_id,
                    Membership.telegram_id == synthetic_id(studio.owner, True),
                )
            )
        ).one()
        assert member.role == "customer"
        customer = await db.get_one(Customer, member.customer_id)
        assert customer.name == "Клиент для проверки"
        assert (
            await db.scalar(
                select(Notification.body).where(
                    Notification.member_id == studio.owner.member_id,
                    Notification.kind == "telegram.contact",
                )
            )
            == "Уточните правила выдачи"
        )
        lead = (await db.scalars(select(Lead).where(Lead.customer_id == customer.id))).one()
        assert lead.source == "telegram" and lead.status == "review"
        assert not await db.scalar(select(Order.id).where(Order.customer_id == customer.id))


async def test_order_price_concurrent_retries_history_repeat_and_cancel(studio: Studio) -> None:
    chat = Dialogue(studio.owner, as_customer=True)
    await chat.register()
    await chat.cart()
    await chat.click("К оформлению")
    await chat.click("Доставка")
    review = await chat.say("Тестовая ул., 25")
    assert "628,50 RUB" in review and "300,00 RUB" in review
    final = SimulationInput(as_customer=True, callback_data=chat.button("Подтвердить заказ"))

    replies: list[SimulationOutput] = list(
        await asyncio.gather(simulate(studio.owner, final), simulate(studio.owner, final))
    )
    assert replies[0] == replies[1]
    assert "создан" in replies[0].messages[-1].text
    assert "устарела" in await chat.send(callback_data=final.callback_data)
    async with Session.begin() as db:
        order = (await db.scalars(select(Order).where(Order.org_id == studio.owner.org_id))).one()
        assert order.total == Decimal("628.50") and order.deposit == Decimal("300.00")
        assert order.source == "telegram" and order.address == "Тестовая ул., 25"
        assert (
            await db.scalar(
                select(func.count(TelegramReceipt.id)).where(
                    TelegramReceipt.org_id == studio.owner.org_id,
                    TelegramReceipt.event_id.endswith(str(final.update_id)),
                )
            )
            == 1
        )

    await chat.click("Связаться с менеджером")
    assert "добавлено" in await chat.say("Позвоните заранее")
    await chat.click("Статус заказа")
    assert "не найден" in await chat.say("ORD-0000-000000")
    assert "Этапы заказа" in await chat.say(order.number.lower())
    await chat.click("Отменить заказ")
    await chat.click("‹ Назад")
    await chat.click("Отменить заказ")
    assert "отменён" in await chat.say("Изменились планы")
    await chat.click("Главное меню")
    await chat.click("Мои заказы")
    assert "Изменились планы" in await chat.click(order.number)
    await chat.click("Повторить заказ")
    await chat.click("Завтра")
    await chat.click("1 сут.")
    await chat.click("К оформлению")
    assert "201,00 RUB" in await chat.click("Самовывоз")
    assert "создан" in await chat.click("Подтвердить заказ")
    async with Session.begin() as db:
        orders = (
            await db.scalars(
                select(Order).where(Order.org_id == studio.owner.org_id).order_by(Order.created_at)
            )
        ).all()
        assert [o.status for o in orders] == ["cancelled", "new"]
        assert orders[0].number != orders[1].number
        assert orders[1].delivery_fee == 0 and not orders[1].address
        assert (
            await db.scalar(select(Comment.body).where(Comment.entity_id == order.id))
            == "Позвоните заранее"
        )


async def test_catalog_period_stock_and_price_changes_require_review(studio: Studio) -> None:
    chat = Dialogue(studio.owner, as_customer=True)
    await chat.register()
    await chat.click("Каталог оборудования")
    await chat.click("Компрессоры")
    assert "сегодня" in await chat.click("Компрессор 24")
    await chat.click("Выбрать даты")
    assert "не раньше" in await chat.say("01.01.2000")
    start = studio.owner.today + timedelta(days=8)
    await chat.say(start.strftime("%d.%m.%Y"))
    assert "возврата" in await chat.say(start.isoformat())
    await chat.say((start + timedelta(days=7)).isoformat())
    await chat.say("4")
    await chat.click("Убрать")
    await chat.click("В каталог")
    await chat.click("Компрессоры")
    await chat.click("Компрессор 24")
    await chat.click("Выбрать количество")
    await chat.say("1")
    await chat.click("К оформлению")
    assert "500,00 RUB" in await chat.click("Самовывоз")

    async with Session.begin() as db:
        item = await db.get_one(Equipment, studio.item_id)
        item.weekly_rate = Decimal("510.00")
    changed = await chat.click("Подтвердить заказ")
    assert "изменились" in changed and "510,00 RUB" in changed
    async with Session.begin() as db:
        assert not await db.scalar(select(Order.id).where(Order.org_id == studio.owner.org_id))
        item = await db.get_one(Equipment, studio.item_id)
        item.quantity = 0
    assert "Проверьте даты" in await chat.click("Подтвердить заказ")
    await chat.click("Отмена")
    assert not any(b.text.startswith("Корзина") for row in chat.page.keyboard for b in row)
    async with Session.begin() as db:
        assert not await db.scalar(select(Order.id).where(Order.org_id == studio.owner.org_id))


async def test_manual_assignment_summary_permissions_and_stale_callbacks(studio: Studio) -> None:
    customer = Dialogue(studio.owner, as_customer=True)
    await customer.register()
    await customer.cart()
    await customer.click("К оформлению")
    await customer.click("Самовывоз")
    await customer.click("Подтвердить заказ")
    async with Session.begin() as db:
        order = (await db.scalars(select(Order).where(Order.org_id == studio.owner.org_id))).one()
        order.deadline = utcnow() - timedelta(hours=4)
        number = order.number
    owner = Dialogue(studio.owner)
    await owner.say("/start")
    assert "Заявки · 1" in await owner.click("Сводка за день")
    assert any(b.url for row in owner.page.keyboard for b in row)
    await owner.click("Главное меню")
    await owner.click("Просроченные")
    assert number in await owner.click(number)
    await owner.click("Изменить статус")
    stolen_button = owner.button("Подтверждён")
    assert "устарела" in await customer.send(callback_data=stolen_button)
    async with Session.begin() as db:
        current = await db.get_one(Order, order.id)
        assert current.status == "new"
        current.version += 1
    assert "изменен" in (await owner.click("Подтверждён")).replace("ё", "е")
    async with Session.begin() as db:
        assert (await db.get_one(Order, order.id)).status == "new"
    await owner.say("/start")
    await owner.click("Новые заявки")
    await owner.click(number)
    await owner.click("Изменить статус")
    assert "Статус изменён" in await owner.click("Подтверждён")
    await owner.click("Назначить исполнителя")
    assert "Исполнитель назначен" in await owner.click(studio.employee.name)
    await owner.click("Написать клиенту")
    assert "опубликован" in await owner.say("Доставка согласована")
    async with Session.begin() as db:
        current = await db.get_one(Order, order.id)
        assert current.assignee_id == studio.employee.member_id
        assert (
            await db.scalar(
                select(Comment.body).where(
                    Comment.entity_id == order.id, Comment.internal.is_(False)
                )
            )
            == "Доставка согласована"
        )


async def test_employee_task_checklist_comment_photo_and_completion(studio: Studio) -> None:
    async with Session.begin() as db:
        task = Task(
            title="Проверить компрессор",
            description="Подготовить к выдаче",
            org_id=studio.owner.org_id,
            assignee_id=studio.employee.member_id,
            deadline=utcnow(),
            priority="high",
            checklist=[{"text": "Кабель", "done": False}],
        )
        db.add(task)
        await db.flush()
    employee = Dialogue(studio.employee)
    await employee.say("/start")
    assert employee.role == "employee"
    assert "Назначено · 1" in await employee.click("Моя статистика")
    await employee.click("Главное меню")
    await employee.click("На сегодня")
    await employee.click(task.title)
    await employee.click("Главное меню")
    await employee.click("Просроченные")
    await employee.click(task.title)
    await employee.click("Главное меню")
    await employee.click("Новые задачи")
    assert "Подготовить к выдаче" in await employee.click(task.title)
    await employee.click("Принять задачу")
    await employee.click("Начать выполнение")
    await employee.click("○ Кабель")
    employee.button("✓ Кабель")
    await employee.click("Комментарий")
    assert "добавлен" in await employee.say("Осмотр выполнен")
    await employee.click("Фотоотчёт")
    assert "фотографию" in await employee.say("Описание вместо файла")
    image = BytesIO()
    Image.new("RGB", (4, 4), "white").save(image, format="PNG")
    encoded = b64encode(image.getvalue()).decode()
    assert "прикреплён" in await employee.send(photo="data:image/png;base64," + encoded)
    await employee.click("Завершить")
    async with Session.begin() as db:
        actual = await db.get_one(Task, task.id)
        assert actual.status == "review"
        assert actual.checklist == [{"text": "Кабель", "done": True}]
        assert (
            await db.scalar(select(Comment.body).where(Comment.entity_id == task.id))
            == "Осмотр выполнен"
        )
        attachment = (
            await db.scalars(select(Attachment).where(Attachment.entity_id == task.id))
        ).one()
        assert attachment.mime == "image/png" and attachment.size > 0


async def test_service_rechecks_task_assignee_before_stale_callback(studio: Studio) -> None:
    async with Session.begin() as db:
        task = Task(
            title="Контрольный лист",
            org_id=studio.owner.org_id,
            assignee_id=studio.employee.member_id,
        )
        db.add(task)
    employee = Dialogue(studio.employee)
    await employee.say("/start")
    await employee.click("Мои задачи")
    await employee.click(task.title)
    async with Session.begin() as db:
        actual = await db.get_one(Task, task.id)
        actual.assignee_id = studio.owner.member_id
        actual.version += 1
    response = await employee.click("Принять задачу")
    assert task.title not in response
    async with Session.begin() as db:
        assert (await db.get_one(Task, task.id)).status == "new"


async def test_role_change_disables_old_admin_menu_and_disabled_account(studio: Studio) -> None:
    owner = Dialogue(studio.owner)
    await owner.say("/start")
    old_summary = owner.button("Сводка за день")
    async with Session.begin() as db:
        primary = await db.get_one(Membership, studio.owner.member_id)
        primary.role = "employee"
    assert "устарела" in await owner.send(callback_data=old_summary)
    assert owner.role == "employee" and not any(
        button.text == "Сводка за день" for row in owner.page.keyboard for button in row
    )
    async with Session.begin() as db:
        primary = await db.get_one(Membership, studio.owner.member_id)
        primary.active = False
    assert "Доступ закрыт" in await owner.say("/start")
    assert not owner.page.keyboard


async def test_lead_disabled_has_no_public_button_and_no_mutation(studio: Studio) -> None:
    customer = Dialogue(studio.owner, as_customer=True)
    await customer.register()
    await customer.click("Заявка текстом")
    async with Session.begin() as db:
        org = await db.get_one(Organization, studio.owner.org_id)
        org.features = {**org.features, "leads": False}
    await customer.say("Нужен генератор на 3 дня")
    assert not any(b.text == "Заявка текстом" for row in customer.page.keyboard for b in row)
    async with Session.begin() as db:
        assert not await db.scalar(select(Lead.id).where(Lead.org_id == studio.owner.org_id))
