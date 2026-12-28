"""Telegram-shaped updates through the real Dispatcher, with no network-capable transport."""

from base64 import b64decode
from binascii import Error as Base64Error
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from secrets import token_urlsafe
from typing import Any, Self, cast, override
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import AnswerCallbackQuery, GetFile, SendMessage, TelegramMethod
from aiogram.methods.base import TelegramType
from aiogram.types import File, InlineKeyboardMarkup, Message, Update
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.bot.engine import Route
from app.bot.transport import dispatcher
from app.core.access import Actor
from app.core.errors import DomainError

MAX_IMAGE = 2 * 1024 * 1024


class SimulationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str | None = Field(default=None, min_length=1, max_length=4096)
    callback_data: str | None = Field(default=None, min_length=1, max_length=64)
    photo: str | None = Field(default=None, min_length=20, max_length=2_800_000)
    update_id: UUID = Field(default_factory=uuid4)
    as_customer: bool = False

    @model_validator(mode="after")
    def only_one(self) -> Self:
        if sum(item is not None for item in (self.text, self.callback_data, self.photo)) != 1:
            raise ValueError("Send one message, callback or photo per update")
        if self.callback_data and len(self.callback_data.encode()) > 64:
            raise ValueError("Callbacks cannot exceed 64 bytes")
        return self

    def image(self) -> bytes:
        if self.photo is None:
            return b""
        prefix, _, data = self.photo.partition(",")
        try:
            image = b64decode(data, validate=True)
        except (Base64Error, ValueError):
            image = b""
        if (
            prefix not in {"data:image/jpeg;base64", "data:image/png;base64"}
            or not 0 < len(image) <= MAX_IMAGE
        ):
            raise DomainError("invalid_photo", "Нужна фотография JPEG или PNG до 2 МБ.", 422)
        return image


class Button(BaseModel):
    text: str
    callback_data: str | None = None
    url: str | None = None


class ChatMessage(BaseModel):
    text: str
    keyboard: list[list[Button]]


class SimulationOutput(BaseModel):
    messages: list[ChatMessage]
    role: str


class RecordingSession(BaseSession):
    """Implement only the bot methods used in a conversation. Every other call fails closed."""

    def __init__(self, photo: bytes = b"") -> None:
        super().__init__()
        self.photo = photo
        self.messages: list[ChatMessage] = []
        self.acknowledgements: list[str] = []

    @override
    async def close(self) -> None:
        self.photo = b""

    @override
    async def make_request(
        self, bot: Bot, method: TelegramMethod[TelegramType], timeout: int | None = None
    ) -> TelegramType:
        if isinstance(method, AnswerCallbackQuery):
            self.acknowledgements.append(method.callback_query_id)
            return cast(TelegramType, True)
        if isinstance(method, GetFile) and self.photo:
            return cast(
                TelegramType,
                File(
                    file_id=method.file_id,
                    file_unique_id="simulated",
                    file_size=len(self.photo),
                    file_path="simulated/photo.jpg",
                ),
            )
        if not isinstance(method, SendMessage):
            raise RuntimeError("Unsupported simulator method")
        markup = method.reply_markup
        rows = markup.inline_keyboard if isinstance(markup, InlineKeyboardMarkup) else []
        keyboard = [
            [Button(text=b.text, callback_data=b.callback_data, url=b.url) for b in row]
            for row in rows
        ]
        self.messages.append(ChatMessage(text=method.text, keyboard=keyboard))
        message = Message.model_validate(
            {
                "message_id": len(self.messages),
                "date": datetime.now(UTC),
                "chat": {"type": "private", "id": method.chat_id},
                "text": method.text,
            },
            context={"bot": bot},
        )
        return cast(TelegramType, message)

    @override
    async def stream_content(
        self,
        url: str,
        headers: dict[str, Any] | None = None,
        timeout: int = 30,
        chunk_size: int = 65536,
        raise_for_status: bool = True,
    ) -> AsyncGenerator[bytes, None]:
        for offset in range(0, len(self.photo), chunk_size):
            yield self.photo[offset : offset + chunk_size]


def synthetic_id(actor: Actor, customer: bool) -> int:
    # Telegram IDs occupy at most 52 bits. Keep synthetic identities in a disjoint range.
    key = f"orderflow:{actor.org_id}:{actor.member_id}:{customer}"
    return 2**52 + 1 + uuid5(NAMESPACE_URL, key).int % (2**52 - 1)


def incoming(bot: Bot, sender_id: int, data: SimulationInput, photo_size: int) -> Update:
    sender = {"id": sender_id, "is_bot": False, "first_name": "Demo"}
    stamp = datetime.now(UTC)
    serial = data.update_id.int % (2**31 - 1)
    raw: dict[str, Any] = {"update_id": serial}
    message: dict[str, Any] = {
        "message_id": serial,
        "date": stamp,
        "chat": {"id": sender_id, "type": "private"},
        "from": sender,
    }
    if data.callback_data:
        message["from"] = {"id": bot.id, "is_bot": True, "first_name": "OrderFlow"}
        raw["callback_query"] = {
            "id": str(data.update_id),
            "from": sender,
            "message": message,
            "chat_instance": str(sender_id),
            "data": data.callback_data,
        }
    else:
        if data.photo:
            message["photo"] = [
                {
                    "file_id": "simulated",
                    "file_unique_id": "simulated",
                    "file_size": photo_size,
                    "width": 1,
                    "height": 1,
                }
            ]
        else:
            message["text"] = data.text
        raw["message"] = message
    return Update.model_validate(raw, context={"bot": bot})


async def simulate(actor: Actor, data: SimulationInput) -> SimulationOutput:
    route = Route(actor.org_id, actor.member_id, data.as_customer, data.update_id)
    session = RecordingSession(data.image())
    dp = dispatcher(route)
    try:
        # Bot expects a syntactically valid token even when no network transport exists.
        async with Bot(f"1:{token_urlsafe(24)}", session=session) as bot:
            update = incoming(bot, synthetic_id(actor, data.as_customer), data, len(session.photo))
            role = await dp.feed_update(bot, update)
            return SimulationOutput(messages=session.messages, role=role)
    finally:
        await dp.storage.close()
