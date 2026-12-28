"""Route only commands issued for the last screen in this authenticated chat."""

from uuid import UUID

from app.bot.accounts import menu, profile, register, start
from app.bot.catalog import catalog, choose_date, choose_quantity
from app.bot.checkout import checkout, submit
from app.bot.context import Chat, InvalidInput
from app.bot.orders import handle_order, order_view
from app.bot.staff import handle_staff, staff_view
from app.bot.state import Stage, View
from app.core.errors import forbidden
from app.core.events import notify_managers
from app.modules.activity.service import comment
from app.modules.leads.service import create_lead

_ORDER = {
    Stage.SEARCH,
    Stage.ORDERS,
    Stage.ORDER,
    Stage.DUPLICATE,
    Stage.CANCEL,
    Stage.ASSIGN,
    Stage.ORDER_STATUS,
    Stage.REPLY,
}
_STAFF = {
    Stage.TASKS,
    Stage.TASK,
    Stage.TASK_CANCEL,
    Stage.COMMENT,
    Stage.PHOTO,
    Stage.STATS,
    Stage.SUMMARY,
}
_CATALOG = {Stage.CATEGORIES, Stage.PRODUCTS, Stage.PRODUCT, Stage.QUANTITY, Stage.START, Stage.END}
_CART = {Stage.CART, Stage.DELIVERY, Stage.ADDRESS, Stage.REVIEW}

_NAVIGATION = {
    "register": Stage.NAME,
    "help": Stage.HELP,
    "profile": Stage.PROFILE,
    "search": Stage.SEARCH,
    "orders": Stage.ORDERS,
    "order": Stage.ORDER,
    "catalog": Stage.CATEGORIES,
    "category": Stage.PRODUCTS,
    "product": Stage.PRODUCT,
    "quantity": Stage.QUANTITY,
    "cart": Stage.CART,
    "period": Stage.START,
    "delivery": Stage.DELIVERY,
    "address": Stage.ADDRESS,
    "lead": Stage.LEAD,
    "support": Stage.SUPPORT,
    "tasks": Stage.TASKS,
    "task": Stage.TASK,
    "stats": Stage.STATS,
    "summary": Stage.SUMMARY,
}


async def _message(c: Chat) -> None:
    d, t = c.d, c.t
    body = c.text(2, 4000 if d.screen.stage == Stage.LEAD else 1500)
    if d.screen.stage == Stage.LEAD:
        if not c.org.features.get("leads", False):
            raise forbidden()
        await create_lead(
            c.db,
            c.member,
            body,
            customer_id=c.customer_id,
            source="telegram",
            external_id=f"tg:{c.bot.id}:{c.event_id}",
        )
        c.notice = t(
            "Заявка отправлена менеджеру на проверку. Заказ пока не создан.",
            "Request sent for review. No order has been placed yet.",
        )
    elif d.screen.key:
        await comment(c.db, c.member, "order", d.screen.id, body)
        c.notice = t("Сообщение добавлено к заказу.", "Message added to the order.")
    else:
        await notify_managers(
            c.db,
            c.org.id,
            "telegram.contact",
            f"Telegram · {c.member.name}"[:150],
            body,
            f"tg:{c.bot.id}:{c.event_id}",
            f"/customers/{c.customer_id}",
        )
        c.notice = t("Сообщение передано менеджеру.", "Message sent to the team.")
    d.home()


async def _customer(c: Chat, op: str, arg: str) -> None:
    d, t = c.d, c.t
    stage = d.screen.stage
    if op == "new":
        d.go(Stage.CART if d.cart.lines else Stage.START)
    elif stage in {Stage.SUPPORT, Stage.LEAD}:
        await _message(c)
    elif stage in {Stage.START, Stage.END}:
        choose_date(c, op, arg)
    elif stage == Stage.QUANTITY:
        await choose_quantity(c, op, arg)
    elif op == "remove":
        d.cart.lines.pop(UUID(arg), None)
    elif op == "pickup":
        d.cart.address = ""
        d.go(Stage.REVIEW)
    elif stage == Stage.ADDRESS:
        d.cart.address = " ".join(c.text(5, 400).split())
        d.go(Stage.REVIEW)
    elif op == "checkout":
        await submit(c)
    else:
        raise InvalidInput(t("Выберите действие с помощью кнопок.", "Please use the buttons."))


async def _act(c: Chat) -> None:
    d, t, event = c.d, c.t, c.event
    command, _, params = event.text.strip().partition(" ")
    if command == "/start":
        await start(c, params.strip())
        return
    if command in {"/menu", "/cancel"}:
        d.home(discard=command == "/cancel")
        return
    if command == "/help":
        d.go(Stage.HELP)
        return
    if command.startswith("/"):
        raise InvalidInput(t("Неизвестная команда. Нажмите /help.", "Unknown command. Use /help."))
    action = d.actions.get(event.callback, "")
    if event.callback and not action:
        raise InvalidInput(
            t(
                "Эта кнопка устарела. Используйте новое меню.",
                "That button expired. Use the latest menu.",
            )
        )
    op, _, arg = action.partition(":")
    stage = d.screen.stage
    if op == "back":
        d.back()
    elif op in {"home", "cancel"}:
        d.home(discard=op == "cancel" and stage in _CART | _CATALOG)
    elif op == "lang":
        d.language = "en" if d.language == "ru" else "ru"
    elif op in {"next", "prev"}:
        d.screen.page += 1 if op == "next" else -1
    elif op in _NAVIGATION:
        if op == "support" and stage == Stage.ORDER:
            arg = d.screen.key
        d.go(_NAVIGATION[op], arg)
    elif c.actor is None:
        if stage in {Stage.NAME, Stage.PHONE}:
            await register(c)
        else:
            d.home()
    elif stage in _ORDER:
        await handle_order(c, op, arg)
    elif stage in _STAFF and c.member.role != "customer":
        await handle_staff(c, op, arg)
    elif c.member.role == "customer":
        await _customer(c, op, arg)
    else:
        d.home()


async def _view(c: Chat) -> View:
    d, t = c.d, c.t
    stage = d.screen.stage
    if stage == Stage.HELP:
        return View(
            d,
            t(
                "Нажимайте кнопки в последнем сообщении. «Назад» возвращает на шаг. "
                "«Главное меню» сохраняет корзину.\n\n/menu — меню\n/cancel — выйти и очистить корзину"
                "\n/start — открыть диалог заново\n\nНе отправляйте пароли или реквизиты карт.",
                "Use the buttons in the last message. Back returns one step. "
                "Main menu keeps your cart.\n\n/menu — menu\n/cancel — exit and clear cart"
                "\n/start — restart the conversation\n\nNever send passwords or card details.",
            ),
        )
    if c.actor is None:
        if stage == Stage.NAME:
            return View(d, t("Как к вам обращаться? Напишите имя.", "What is your name?"))
        if stage == Stage.PHONE:
            return View(
                d,
                t(
                    "Укажите свой телефон с кодом страны или отправьте собственный контакт.",
                    "Enter your phone number with country code or send your own contact.",
                ),
            )
        d.screen.stage = Stage.WELCOME
        return menu(c)
    if stage == Stage.HOME:
        return menu(c)
    if stage == Stage.PROFILE:
        return await profile(c)
    if stage in _ORDER:
        return await order_view(c)
    if stage in _STAFF and c.member.role != "customer":
        return await staff_view(c)
    if c.member.role == "customer":
        if stage in _CATALOG:
            return await catalog(c)
        if stage in _CART:
            return await checkout(c)
        if stage == Stage.SUPPORT:
            return View(d, t("Что передать менеджеру?", "What would you like to tell our team?"))
        if stage == Stage.LEAD:
            return View(
                d,
                t(
                    "Опишите, что и на какой срок нужно. Менеджер проверит заявку перед оформлением.",
                    "Describe what you need and for how long. A manager will review your request.",
                ),
            )
    raise forbidden()


async def render(c: Chat) -> View:
    view = await _view(c)
    if c.d.screen.stage not in {Stage.HOME, Stage.WELCOME}:
        view.navigation()
    if c.notice:
        view.text = f"{c.notice}\n\n{view.text}"
    return view


async def converse(c: Chat) -> View:
    await _act(c)
    return await render(c)
