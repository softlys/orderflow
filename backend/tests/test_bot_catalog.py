"""Inventory and checkout edge cases against actual shared services and transaction rules."""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import Mock
from uuid import uuid4

import pytest
from aiogram import Bot
from aiogram.types import User
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.catalog import catalog, choose_date, choose_quantity, equipment
from app.bot.checkout import checkout, submit
from app.bot.context import Chat, InvalidInput, identity
from app.bot.state import Cart, Dialog, Input, Stage
from app.core.access import Actor
from app.db.models import Category, Equipment, Order, Organization
from app.modules.auth.service import register_telegram
from app.modules.inventory.schemas import EquipmentInput
from app.modules.inventory.service import create_equipment
from app.modules.orders.service import transition


async def shopper(db: AsyncSession, owner: Actor) -> Chat:
    sender = User(id=202600104, first_name="Тест", is_bot=False)
    actor = await register_telegram(db, owner.org_id, sender.id, "Тест", "+1 202 555 0146", None)
    return Chat(
        db,
        owner.org,
        actor,
        Dialog(identity=identity(actor)),
        Input(),
        Mock(spec=Bot),
        sender,
        str(uuid4()),
        True,
    )


async def test_catalog_is_tenant_scoped_even_with_known_ids(db: AsyncSession, owner: Actor) -> None:
    chat = await shopper(db, owner)
    foreign = Organization(name="Чужой каталог")
    db.add(foreign)
    await db.flush()
    category = Category(org_id=foreign.id, name="Скрытая категория")
    db.add(category)
    await db.flush()
    item = Equipment(
        org_id=foreign.id, category_id=category.id, name="Чужой SKU", sku="AC", quantity=2
    )
    db.add(item)
    await db.flush()
    chat.d.go(Stage.CATEGORIES)
    view = await catalog(chat)
    assert "нет" in view.text and not view.rows
    chat.d.go(Stage.PRODUCTS, str(category.id))
    assert "пуста" in (await catalog(chat)).text
    with pytest.raises(InvalidInput, match="не доступна"):
        await equipment(chat, item.id)


async def test_paged_cart_rechecks_every_line_before_submission(
    db: AsyncSession,
    owner: Actor,
) -> None:
    chat = await shopper(db, owner)
    items = [
        await create_equipment(
            db,
            owner,
            EquipmentInput(
                name=f"Кабель {i}",
                sku=f"TEST-{i}",
                category="Свет",
                quantity=1,
                daily_rate=Decimal("100.01"),
            ),
        )
        for i in range(8)
    ]
    chat.d.cart = Cart(
        lines={item.id: 1 for item in items}, start=chat.today, end=chat.today + timedelta(days=1)
    )
    chat.d.go(Stage.CART)
    await checkout(chat)
    assert "next" in chat.d.actions.values()
    chat.d.screen.page = 1
    await checkout(chat)
    assert "prev" in chat.d.actions.values() and "next" not in chat.d.actions.values()
    chat.d.go(Stage.REVIEW)
    preview = await checkout(chat)
    assert "800,08 RUB" in preview.text and "Кабель 7" not in preview.text
    original = chat.d.cart.reviewed
    items[-1].daily_rate = Decimal("200.02")
    await db.flush()
    await submit(chat)
    assert "изменились" in chat.notice
    assert not await db.scalar(select(Order.id).where(Order.org_id == owner.org_id))
    chat.d.screen.page = 1
    updated = await checkout(chat)
    assert original != chat.d.cart.reviewed
    assert "900,09 RUB" in updated.text and "Кабель 7" in updated.text
    items[-1].status = "maintenance"
    await db.flush()
    chat.d.go(Stage.CART)
    assert "Проверьте даты" in (await checkout(chat)).text
    assert "delivery" not in chat.d.actions.values()


async def test_wide_period_detects_middle_booking_then_suggests_other_dates(
    db: AsyncSession,
    owner: Actor,
) -> None:
    # This organization intentionally operates without CRM.
    owner.org.features = {**owner.org.features, "crm": False}
    await db.flush()
    chat = await shopper(db, owner)
    product = await create_equipment(
        db,
        owner,
        EquipmentInput(
            name="Генератор",
            sku="TEST-GEN",
            category="Питание",
            quantity=1,
            daily_rate=Decimal("300"),
        ),
    )
    chat.d.cart = Cart(
        lines={product.id: 1},
        start=chat.today + timedelta(days=2),
        end=chat.today + timedelta(days=3),
    )
    chat.d.go(Stage.REVIEW)
    await checkout(chat)
    await submit(chat)
    order = await db.get_one(Order, chat.d.screen.id)
    assert order.source == "telegram"
    await transition(db, owner, order.id, "confirmed", order.version)
    chat.d.go(Stage.START, str(product.id))
    choose_date(chat, "start", "0")
    choose_date(chat, "end", "5")
    view = await catalog(chat)
    assert chat.d.screen.stage == Stage.QUANTITY and "нет свободных" in view.text
    assert f"period:{product.id}" in chat.d.actions.values()
    with pytest.raises(InvalidInput, match="Доступно · 0"):
        await choose_quantity(chat, "qty", "1")
    chat.d.go(Stage.START, str(product.id))
    choose_date(chat, "start", "0")
    choose_date(chat, "end", "2")
    await choose_quantity(chat, "qty", "1")
    assert chat.d.cart.lines == {product.id: 1}
