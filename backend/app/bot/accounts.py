"""Registration always creates a customer. Staff roles come from a one-time web link."""

import re

from sqlalchemy import select

from app.bot.context import Chat, InvalidInput, identity
from app.bot.state import Stage, View
from app.db.models import Customer
from app.modules.auth.service import link_telegram, register_telegram
from app.modules.customers.schemas import normalize_phone


def menu(c: Chat) -> View:
    d, t = c.d, c.t
    if c.actor is None:
        view = View(
            d,
            c.org.name
            + "\n"
            + t(
                "Создайте профиль клиента для аренды. Сотрудники могут привязать аккаунт из веб-панели.",
                "Create a rental customer profile. Team members can link their account from the web app.",
            ),
        )
        view.row((t("Создать профиль клиента", "Create customer profile"), "register"))
    else:
        member = c.member
        view = View(
            d,
            f"{c.org.name} · {t.label(member.role)}\n"
            + t(
                f"Здравствуйте, {member.name}!",
                f"Hello, {member.name}!",
            ),
        )
        if member.role == "customer":
            view.row((t("Оформить заказ", "Place an order"), "new"))
            view.row((t("Каталог оборудования", "Equipment catalog"), "catalog"))
            if d.cart.lines:
                view.row((t("Корзина", "Cart") + f" · {len(d.cart.lines)}", "cart"))
            view.row(
                (t("Мои заказы", "My orders"), "orders"),
                (t("Статус заказа", "Track order"), "search"),
            )
            if c.org.features.get("leads"):
                view.row((t("Заявка текстом", "Describe your request"), "lead"))
            view.row((t("Связаться с менеджером", "Contact manager"), "support"))
        elif c.manager:
            view.row(
                (t("Новые заявки", "New requests"), "orders:new"),
                (t("Без исполнителя", "Unassigned"), "orders:open"),
            )
            view.row(
                (t("Дедлайны", "Deadlines"), "orders:deadlines"),
                (t("Просроченные", "Overdue"), "orders:late"),
            )
            view.row(
                (t("Все заказы", "All orders"), "orders"), (t("Мои задачи", "My tasks"), "tasks")
            )
            view.row(
                (t("На проверке", "Awaiting review"), "tasks:review"),
                (t("Сводка за день", "Daily brief"), "summary"),
            )
        else:
            view.row(
                (t("Мои задачи", "My tasks"), "tasks"),
                (t("Новые задачи", "New tasks"), "tasks:new"),
            )
            view.row(
                (t("На сегодня", "Today"), "tasks:today"),
                (t("Просроченные", "Overdue"), "tasks:late"),
            )
            view.row((t("Моя статистика", "My statistics"), "stats"))
        view.row((t("Мой профиль", "My profile"), "profile"))
    view.row((t("Помощь", "Help"), "help"), (t("English", "Русский"), "lang"))
    return view


async def profile(c: Chat) -> View:
    t = c.t
    lines = [c.org.name, c.member.name, t.label(c.member.role)]
    if c.member.role == "customer":
        customer = await c.db.scalar(
            select(Customer).where(Customer.org_id == c.org.id, Customer.id == c.customer_id)
        )
        if customer:
            lines += [customer.phone or "", customer.email or ""]
    lines.append(c.org.timezone)
    return View(c.d, "\n".join(line for line in lines if line))


async def register(c: Chat) -> None:
    d, t = c.d, c.t
    if d.screen.stage == Stage.NAME:
        d.name = " ".join(c.text(2, 100).split())
        if len(d.name) < 2:
            raise InvalidInput(t("Укажите имя.", "Please enter your name."))
        d.go(Stage.PHONE)
        return
    if c.event.contact_phone and c.event.contact_owner != c.sender.id:
        raise InvalidInput(
            t("Можно отправить только собственный контакт.", "Please send only your own contact.")
        )
    try:
        phone = normalize_phone(c.event.contact_phone or c.text(6, 32))
    except ValueError:
        raise InvalidInput(
            t("Проверьте номер вместе с кодом страны.", "Check the number and country code.")
        ) from None
    c.actor = await register_telegram(c.db, c.org.id, c.sender.id, d.name, phone, c.sender.username)
    d.identity = identity(c.actor)
    d.home(discard=True)
    c.notice = t("Профиль клиента создан.", "Customer profile created.")


async def start(c: Chat, token: str) -> None:
    d, t = c.d, c.t
    d.home()
    if not token:
        return
    if c.simulated or not re.fullmatch(r"[A-Za-z0-9_-]{16,64}", token):
        raise InvalidInput(
            t(
                "Привязка доступна по одноразовой ссылке в Telegram.",
                "Use your one-time link in Telegram.",
            )
        )
    c.actor = await link_telegram(c.db, token, c.org.id, c.sender.id)
    d.identity = identity(c.actor)
    d.home(discard=True)
    c.notice = t("Аккаунт Telegram привязан.", "Telegram account linked.")
