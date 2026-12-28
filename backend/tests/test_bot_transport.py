"""Telegram-shaped updates, one-time link boundaries and offline process contracts."""

import json
import logging
from secrets import token_urlsafe
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from aiogram import Bot
from aiogram.types import Contact, Update
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import select

from app.bot import api, delivery, runtime
from app.bot.engine import Route
from app.bot.runtime import MAX_UPDATE, WEBHOOK_PATH, SafeLog, validate_webhook, webhook
from app.bot.simulator import RecordingSession, SimulationInput, incoming
from app.bot.transport import dispatcher
from app.core.config import settings
from app.core.errors import DomainError
from app.db.models import Membership
from app.db.session import Session

BASE = "/api/v1/telegram"
HEADER = "X-Telegram-Bot-Api-Secret-Token"


def fake_bot(session: RecordingSession) -> Bot:
    return Bot(f"9:{token_urlsafe(24)}", session=session)


def text(bot: Bot, sender: int, message: str) -> Update:
    return incoming(bot, sender, SimulationInput(text=message), 0)


async def test_simulator_http_requires_auth_csrf_and_demo(
    auth: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert (await auth.get(BASE + "/status")).json() == {
        "configured": True,
        "enabled": True,
        "mode": "simulator",
    }
    assert (await auth.post(BASE + "/test", json={})).json()["ok"]
    body = {"text": "/start"}
    assert (
        await auth.post(BASE + "/simulate", json=body, headers={"X-CSRF-Token": "invalid"})
    ).status_code == 403
    assert (await auth.post(BASE + "/simulate", json={**body, "role": "owner"})).status_code == 422
    result = await auth.post(BASE + "/simulate", json=body)
    assert result.status_code == 200 and result.json()["role"] == "owner"
    assert result.json()["messages"][-1]["keyboard"]
    monkeypatch.setattr(settings, "app_env", "local")
    monkeypatch.setattr(settings, "telegram_token", "")
    assert (await auth.post(BASE + "/simulate", json=body)).status_code == 404
    assert not (await auth.post(BASE + "/test", json={})).json()["ok"]


async def test_one_time_link_only_in_selected_org_and_current_chat(
    auth: AsyncClient, other: AsyncClient
) -> None:
    own_id = UUID(auth.headers["X-Org-ID"])
    foreign_id = UUID(other.headers["X-Org-ID"])
    token = (await auth.post("/api/v1/auth/telegram-link", json={})).json()["token"]
    session = RecordingSession()
    bot = fake_bot(session)
    own, foreign = dispatcher(Route(own_id)), dispatcher(Route(foreign_id))
    sender = 202600101
    try:
        # A wrong tenant cannot consume another tenant's invitation.
        attempted = text(bot, sender, f"/start {token}")
        assert await foreign.feed_update(bot, attempted) == "guest"
        assert await own.feed_update(bot, attempted) == "owner"
        assert "привязан" in session.messages[-1].text
        assert await own.feed_update(bot, text(bot, sender + 1, f"/start {token}")) == "guest"
        assert "Ссылка неверна" in session.messages[-1].text
        profile = (await auth.get("/api/v1/auth/me")).json()
        assert profile["telegram_id"] == sender

        # The same Telegram ID can be a guest in a different organization.
        assert await foreign.feed_update(bot, text(bot, sender, "/start")) == "guest"
        assert await own.feed_update(bot, text(bot, sender, "/start")) == "owner"
        action = session.messages[-1].keyboard[0][0].callback_data
        outsider = incoming(bot, sender + 1, SimulationInput(callback_data=action), 0)
        assert await own.feed_update(bot, outsider) == "guest"
        assert "устарела" in session.messages[-1].text
        assert len(session.acknowledgements) == 1

        # No private business response in groups, inline callbacks, or mismatched private chats.
        group = text(bot, sender, "/start")
        assert group.message
        group_chat = group.message.chat.model_copy(update={"type": "group"})
        group = group.model_copy(
            update={"message": group.message.model_copy(update={"chat": group_chat})}
        )
        count = len(session.messages)
        await own.feed_update(bot, group)
        assert len(session.messages) == count
        forged = incoming(bot, sender, SimulationInput(callback_data=action), 0)
        assert forged.callback_query
        forged_user = forged.callback_query.from_user.model_copy(update={"id": sender + 1})
        forged = forged.model_copy(
            update={
                "callback_query": forged.callback_query.model_copy(
                    update={"from_user": forged_user}
                )
            }
        )
        await own.feed_update(bot, forged)
        assert len(session.messages) == count
    finally:
        await own.storage.close()
        await foreign.storage.close()
        await bot.session.close()


async def test_forwarded_contact_and_delayed_delivery_are_safe(auth: AsyncClient) -> None:
    org_id = UUID(auth.headers["X-Org-ID"])
    session = RecordingSession()
    bot = fake_bot(session)
    dp = dispatcher(Route(org_id))
    sender = 202600102
    try:
        await dp.feed_update(bot, text(bot, sender, "/start"))
        callback = session.messages[-1].keyboard[0][0].callback_data
        await dp.feed_update(bot, incoming(bot, sender, SimulationInput(callback_data=callback), 0))
        await dp.feed_update(bot, text(bot, sender, "Тест Контакт"))
        ctx = dp.fsm.get_context(bot=bot, chat_id=sender, user_id=sender)
        assert await ctx.get_state() == "phone"
        forwarded = text(bot, sender, "contact")
        assert forwarded.message
        forwarded_contact = Contact(
            first_name="Test", phone_number="+12025550144", user_id=sender + 1
        )
        forwarded = forwarded.model_copy(
            update={
                "message": forwarded.message.model_copy(
                    update={"text": None, "contact": forwarded_contact}
                )
            }
        )
        await dp.feed_update(bot, forwarded)
        assert "собственный контакт" in session.messages[-1].text
        assert await ctx.get_state() == "phone"

        correct = text(bot, sender, "contact")
        assert correct.message
        own_contact = Contact(first_name="Test", phone_number="+12025550145", user_id=sender)
        correct = correct.model_copy(
            update={
                "message": correct.message.model_copy(update={"text": None, "contact": own_contact})
            }
        )
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(session, "make_request", AsyncMock(side_effect=TimeoutError))
            with pytest.raises(TimeoutError):
                await dp.feed_update(bot, correct)
        before = len(session.messages)
        assert await dp.feed_update(bot, correct) == "customer"
        assert len(session.messages) == before + 1
        assert "создан" in session.messages[-1].text
        await dp.feed_update(bot, correct)
        assert len(session.messages) == before + 1
        async with Session.begin() as db:
            member = (
                await db.scalars(
                    select(Membership).where(
                        Membership.org_id == org_id,
                        Membership.telegram_id == sender,
                    )
                )
            ).one()
            assert member.role == "customer" and member.customer_id
    finally:
        await dp.storage.close()
        await bot.session.close()


async def test_webhook_secret_size_validation_and_duplicate_updates(auth: AsyncClient) -> None:
    org_id = UUID(auth.headers["X-Org-ID"])
    secret = token_urlsafe(36)
    recording = RecordingSession()
    bot = fake_bot(recording)
    dp = dispatcher(Route(org_id))
    server = webhook(bot, dp, secret)
    raw = text(bot, 202600103, "/start").model_dump(mode="json", by_alias=True, exclude_none=True)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=server), base_url="http://testserver"
        ) as client:
            assert (await client.get("/health/live")).status_code == 204
            assert (await client.post(WEBHOOK_PATH, json=raw)).status_code == 403
            assert (
                await client.post(WEBHOOK_PATH, headers={HEADER: "bad"}, json=raw)
            ).status_code == 403
            assert (
                await client.post(
                    WEBHOOK_PATH, headers=[(HEADER, secret), (HEADER, secret)], json=raw
                )
            ).status_code == 403
            client.headers[HEADER] = secret
            assert (await client.post(WEBHOOK_PATH, content=b"{}")).status_code == 415
            client.headers["Content-Type"] = "application/json"
            assert (await client.post(WEBHOOK_PATH, content=b"bad")).status_code == 400
            assert (
                await client.post(WEBHOOK_PATH, content=b"X" * (MAX_UPDATE + 1))
            ).status_code == 413
            assert not recording.messages
            for _ in range(2):
                response = await client.post(WEBHOOK_PATH, json=raw)
                assert response.status_code == 200 and secret not in response.text
            assert len(recording.messages) == 1
            assert "Создайте профиль" in recording.messages[0].text
    finally:
        await dp.storage.close()
        await bot.session.close()


def test_webhook_config_and_redaction() -> None:
    safe = "https://orders.example.com/telegram/webhook"
    secret = token_urlsafe(36)
    validate_webhook(safe, secret)
    for url in [
        safe.replace("https", "http"),
        safe + "?key=x",
        safe + "/",
        safe + "#token",
        safe.replace("orders.", "user@orders."),
        safe.replace(".com", ".com:1234"),
    ]:
        with pytest.raises(ValueError):
            validate_webhook(url, secret)
    for invalid in ["short", "x" * 36, secret + " "]:
        with pytest.raises(ValueError):
            validate_webhook(safe, invalid)
    raw = logging.LogRecord(
        "aiogram.dispatcher", logging.ERROR, "", 1, "transport error at %s", (secret,), None
    )
    formatted = SafeLog().format(raw)
    assert secret not in formatted and json.loads(formatted)["service"] == "bot"


def test_invalid_simulator_events() -> None:
    with pytest.raises(ValidationError):
        SimulationInput(text="x", callback_data="y")
    with pytest.raises(ValidationError):
        SimulationInput(callback_data="Ж" * 33)
    with pytest.raises(DomainError):
        SimulationInput(photo="data:image/jpeg;base64,Not valid!").image()
    with pytest.raises(DomainError):
        SimulationInput(photo="data:text/html;base64,YQ==").image()


async def test_notification_contract_and_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    record = RecordingSession()
    monkeypatch.setattr(delivery, "live_bot", lambda: fake_bot(record))
    await delivery.send_message(12345, "<customer> " + "✅" * 5000)
    message = record.messages[-1]
    assert message.text.startswith("<customer> ") and not message.keyboard
    assert len(message.text.encode("utf-16-le")) <= 8192
    monkeypatch.setattr(record, "make_request", AsyncMock(side_effect=TimeoutError))
    with pytest.raises(RuntimeError, match="notification delivery failed"):
        await delivery.send_message(12345, "Delivery failure")


async def test_polling_and_webhook_startup_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    session = RecordingSession()
    bot = fake_bot(session)
    org_id = uuid4()
    dp = dispatcher(Route(org_id))
    monkeypatch.setattr(settings, "telegram_org_id", org_id)
    monkeypatch.setattr(settings, "telegram_token", token_urlsafe(24))
    monkeypatch.setattr(settings, "telegram_webhook_url", "")
    monkeypatch.setattr(runtime, "live_bot", lambda: bot)
    monkeypatch.setattr(runtime, "dispatcher", lambda route: dp)
    monkeypatch.setattr(bot, "get_webhook_info", AsyncMock(return_value=SimpleNamespace(url="")))
    poll = AsyncMock()
    monkeypatch.setattr(dp, "start_polling", poll)
    await runtime.run()
    assert poll.await_count == 1 and poll.await_args.kwargs["allowed_updates"] == runtime.ALLOWED

    url = "https://orders.example.com/telegram/webhook"
    monkeypatch.setattr(bot, "get_webhook_info", AsyncMock(return_value=SimpleNamespace(url=url)))
    with pytest.raises(RuntimeError, match="development bot"):
        await runtime.run()
    secret = token_urlsafe(36)
    monkeypatch.setattr(settings, "telegram_webhook_url", url)
    monkeypatch.setattr(settings, "telegram_webhook_secret", secret)
    set_hook, serve = AsyncMock(), AsyncMock()
    monkeypatch.setattr(bot, "set_webhook", set_hook)
    monkeypatch.setattr(runtime.uvicorn.Server, "serve", serve)
    await runtime.run()
    assert serve.await_count == 1
    assert set_hook.await_args.kwargs == {
        "url": url,
        "secret_token": secret,
        "max_connections": 12,
        "drop_pending_updates": False,
        "allowed_updates": runtime.ALLOWED,
    }


async def test_live_check_is_admin_only_and_organization_bound(
    auth: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    org_id = UUID(auth.headers["X-Org-ID"])
    bot = fake_bot(RecordingSession())
    me = AsyncMock()
    monkeypatch.setattr(bot, "get_me", me)
    monkeypatch.setattr(bot, "get_webhook_info", AsyncMock(return_value=SimpleNamespace(url="")))
    monkeypatch.setattr(api, "live_bot", lambda: bot)
    monkeypatch.setattr(settings, "app_env", "local")
    monkeypatch.setattr(settings, "telegram_token", token_urlsafe(24))
    monkeypatch.setattr(settings, "telegram_org_id", uuid4())
    monkeypatch.setattr(settings, "telegram_webhook_url", "")
    assert not (await auth.post(BASE + "/test", json={})).json()["ok"]
    assert not me.await_count
    monkeypatch.setattr(settings, "telegram_org_id", org_id)
    assert (await auth.post(BASE + "/test", json={})).json()["ok"]
    monkeypatch.setattr(
        settings, "telegram_webhook_url", "https://orders.example.com/telegram/webhook"
    )
    assert not (await auth.post(BASE + "/test", json={})).json()["ok"]
    me.side_effect = TimeoutError
    assert not (await auth.post(BASE + "/test", json={})).json()["ok"]
    async with Session.begin() as db:
        member = (await db.scalars(select(Membership).where(Membership.org_id == org_id))).one()
        member.role = "employee"
    assert (await auth.post(BASE + "/test", json={})).status_code == 403
