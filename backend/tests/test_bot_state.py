"""Small contracts independent of the Telegram API, real tokens and company data."""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from app.bot import delivery
from app.bot.locale import Copy, short
from app.bot.state import Dialog, Stage, View
from app.core.config import settings


def test_capabilities_rotate_and_history_does_not_restore_stale_buttons() -> None:
    dialog = Dialog(identity="guest")
    dialog.go(Stage.CATEGORIES)
    dialog.go(Stage.PRODUCTS, str(uuid4()))
    dialog.screen.page = 3
    item_id = uuid4()
    previous = View(dialog, "Catalog")
    previous.row(("Компрессор", f"product:{item_id}"))
    previous.pagination(True)
    previous.navigation()
    old = previous.keyboard.inline_keyboard[0][0].callback_data
    assert old and old.startswith("of:") and len(old.encode()) <= 64
    assert str(item_id) not in old
    assert dialog.actions[old] == f"product:{item_id}"
    assert {"back", "cancel", "home", "next", "prev"} <= set(dialog.actions.values())
    dialog.go(Stage.PRODUCT, str(item_id))
    current = View(dialog, "Компрессор")
    current.row(("Выбрать количество", f"quantity:{item_id}"))
    assert old not in dialog.actions
    dialog.back()
    assert dialog.screen.stage == Stage.PRODUCTS and dialog.screen.page == 3
    assert old not in dialog.actions


def test_serialized_fsm_retains_cart_until_explicit_cancellation() -> None:
    item_id = uuid4()
    dialog = Dialog(identity="customer")
    dialog.cart.lines[item_id] = 4
    dialog.cart.start = date(2026, 12, 31)
    dialog.go(Stage.ADDRESS)
    for _ in range(25):
        dialog.go(Stage.HELP)
    restored = Dialog.model_validate_json(dialog.model_dump_json())
    assert len(restored.history) == 12
    restored.home()
    assert restored.cart.start == date(2026, 12, 31)
    assert restored.cart.lines[item_id] == 4
    assert restored.cart.checkout == dialog.cart.checkout
    restored.home(discard=True)
    assert not restored.cart.lines
    assert restored.cart.checkout != dialog.cart.checkout


def test_dates_and_amounts_follow_organization_timezone_and_locale() -> None:
    ru, en = Copy("ru"), Copy("en")
    due = datetime(2026, 12, 31, 22, 30, tzinfo=UTC)
    assert ru.deadline(due, "Europe/Moscow") == "01.01.2027 01:30"
    assert en.deadline(due.isoformat(), "UTC") == "2026-12-31 22:30"
    assert en.deadline(None, "UTC") == "not set"
    assert ru.date("2027-01-02") == "02.01.2027"
    assert en.date(date(2027, 1, 2)) == "2027-01-02"
    assert ru.money(Decimal("12000000.15"), "RUB") == "12 000 000,15 RUB"
    assert en.money("12000000.15", "USD") == "12,000,000.15 USD"
    assert ru.label("confirmed") == "Подтверждён"
    assert en.task_action("in_progress") == "Start work"
    assert ru.label("custom") == "custom"
    assert short("  Установка\n и обслуживание  ", 12) == "Установка и…"


async def test_notification_transport_refuses_simulated_ids_and_demo_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "app_env", "demo")
    with pytest.raises(ValueError, match="recipient"):
        await delivery.send_message(2**52 + 1, "Test")
    with pytest.raises(RuntimeError, match="not configured"):
        await delivery.send_message(123, "Test")
