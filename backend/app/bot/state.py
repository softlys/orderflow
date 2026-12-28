"""Serializable conversation state shared by polling, webhooks and simulation."""

from datetime import date
from enum import StrEnum
from secrets import token_urlsafe
from uuid import UUID, uuid4

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from pydantic import BaseModel, Field

from app.bot.locale import Copy, Language


class Stage(StrEnum):
    WELCOME = "welcome"
    NAME = "name"
    PHONE = "phone"
    HOME = "home"
    PROFILE = "profile"
    HELP = "help"
    SUPPORT = "support"
    LEAD = "lead"
    CATEGORIES = "categories"
    PRODUCTS = "products"
    PRODUCT = "product"
    QUANTITY = "quantity"
    START = "start_date"
    END = "end_date"
    CART = "cart"
    DELIVERY = "delivery"
    ADDRESS = "address"
    REVIEW = "review"
    SEARCH = "order_search"
    ORDERS = "orders"
    ORDER = "order"
    DUPLICATE = "duplicate"
    CANCEL = "cancel_order"
    ASSIGN = "assign"
    ORDER_STATUS = "order_status"
    REPLY = "reply"
    TASKS = "tasks"
    TASK = "task"
    TASK_CANCEL = "task_cancel"
    COMMENT = "comment"
    PHOTO = "photo"
    STATS = "stats"
    SUMMARY = "summary"


class Frame(BaseModel):
    stage: Stage = Stage.HOME
    key: str = ""
    page: int = Field(default=0, ge=0)
    version: int = 0
    draft_date: date | None = None

    @property
    def id(self) -> UUID:
        return UUID(self.key)


class Cart(BaseModel):
    lines: dict[UUID, int] = Field(default_factory=dict)
    start: date | None = None
    end: date | None = None
    address: str = ""
    checkout: UUID = Field(default_factory=uuid4)
    reviewed: str | None = None


class Dialog(BaseModel):
    identity: str
    language: Language = "ru"
    screen: Frame = Field(default_factory=Frame)
    history: list[Frame] = Field(default_factory=list)
    name: str = ""
    cart: Cart = Field(default_factory=Cart)
    actions: dict[str, str] = Field(default_factory=dict)

    @property
    def t(self) -> Copy:
        return Copy(self.language)

    def go(self, stage: Stage, key: str = "", *, version: int = 0, replace: bool = False) -> None:
        if not replace:
            self.history = [*self.history[-11:], self.screen]
        self.screen = Frame(stage=stage, key=key, version=version)

    def back(self) -> None:
        self.screen = self.history.pop() if self.history else Frame()
        if self.screen.stage == Stage.HOME:
            self.history.clear()

    def home(self, *, discard: bool = False) -> None:
        self.screen = Frame()
        self.history.clear()
        self.name = ""
        if discard:
            self.cart = Cart()


class View:
    """Only opaque per-screen capabilities travel into Telegram's callback_data."""

    def __init__(self, dialog: Dialog, text: str):
        self.dialog = dialog
        self.text = text
        self.rows: list[list[InlineKeyboardButton]] = []
        self.dialog.actions = {}

    def row(self, *buttons: tuple[str, str]) -> None:
        row: list[InlineKeyboardButton] = []
        for label, action in buttons:
            token = "of:" + token_urlsafe(16)
            self.dialog.actions[token] = action
            row.append(InlineKeyboardButton(text=label, callback_data=token))
        self.rows.append(row)

    def link(self, label: str, url: str) -> None:
        self.rows.append([InlineKeyboardButton(text=label, url=url)])

    def pagination(self, more: bool) -> None:
        buttons = []
        if self.dialog.screen.page:
            buttons.append((self.dialog.t("‹ Ранее", "‹ Previous"), "prev"))
        if more:
            buttons.append((self.dialog.t("Далее ›", "Next ›"), "next"))
        if buttons:
            self.row(*buttons)

    def navigation(self) -> None:
        t = self.dialog.t
        self.row((t("‹ Назад", "‹ Back"), "back"), (t("Отмена", "Cancel"), "cancel"))
        self.row((t("Главное меню", "Main menu"), "home"))

    @property
    def keyboard(self) -> InlineKeyboardMarkup:
        return InlineKeyboardMarkup(inline_keyboard=self.rows)


class Input(BaseModel):
    text: str = ""
    callback: str = ""
    contact_phone: str = ""
    contact_owner: int | None = None
    photo_id: str | None = None
    photo_size: int | None = None
