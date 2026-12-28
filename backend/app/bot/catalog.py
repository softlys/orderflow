"""Customer catalog and cart. Availability always covers the entire rental."""

from datetime import date, datetime, timedelta
from uuid import UUID

from sqlalchemy import select

from app.bot.context import PAGE_SIZE, Chat, InvalidInput
from app.bot.locale import short
from app.bot.state import Stage, View
from app.db.models import Category, Equipment
from app.modules.inventory.service import availability


def read_date(value: str) -> date | None:
    for pattern in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, pattern).date()
        except ValueError:
            continue
    return None


async def equipment(c: Chat, key: UUID) -> Equipment:
    item = await c.db.scalar(
        select(Equipment).where(
            Equipment.org_id == c.org.id, Equipment.id == key, Equipment.status == "available"
        )
    )
    if item is None:
        raise InvalidInput(c.t("Позиция больше не доступна.", "Item no longer available."))
    return item


async def _free(c: Chat, item: Equipment) -> int:
    cart = c.d.cart
    start = cart.start or c.today
    end = cart.end or start + timedelta(days=1)
    return await availability(c.db, c.org.id, item.id, start, end)


async def _categories(c: Chat) -> View:
    t = c.t
    rows = (
        await c.db.scalars(
            select(Category)
            .where(
                Category.org_id == c.org.id,
                select(Equipment.id)
                .where(
                    Equipment.org_id == c.org.id,
                    Equipment.category_id == Category.id,
                    Equipment.status == "available",
                )
                .exists(),
            )
            .order_by(Category.name, Category.id)
            .limit(PAGE_SIZE + 1)
            .offset(c.offset)
        )
    ).all()
    view = View(
        c.d,
        t("Каталог · выберите категорию", "Catalog · Choose a category")
        if rows
        else t("Доступных позиций пока нет.", "No items available yet."),
    )
    for category in rows[:PAGE_SIZE]:
        view.row((short(category.name), f"category:{category.id}"))
    view.pagination(len(rows) > PAGE_SIZE)
    if c.d.cart.lines:
        view.row((t("К корзине", "View cart"), "cart"))
    return view


async def _products(c: Chat) -> View:
    t = c.t
    rows = (
        await c.db.scalars(
            select(Equipment)
            .where(
                Equipment.org_id == c.org.id,
                Equipment.category_id == c.d.screen.id,
                Equipment.status == "available",
            )
            .order_by(Equipment.name, Equipment.id)
            .limit(PAGE_SIZE + 1)
            .offset(c.offset)
        )
    ).all()
    view = View(
        c.d,
        t("Выберите оборудование", "Select equipment")
        if rows
        else t("Категория пуста.", "This category is empty."),
    )
    for item in rows[:PAGE_SIZE]:
        view.row(
            (
                short(item.name, 24) + " · " + t.money(item.daily_rate, c.org.currency),
                f"product:{item.id}",
            )
        )
    view.pagination(len(rows) > PAGE_SIZE)
    return view


async def _product(c: Chat) -> View:
    item = await equipment(c, c.d.screen.id)
    t = c.t
    cart = c.d.cart
    free = await _free(c, item)
    if c.d.screen.stage == Stage.QUANTITY:
        if free <= 0:
            view = View(
                c.d, t("На эти даты нет свободных единиц.", "No units available for this period.")
            )
            view.row((t("Другие даты", "Other dates"), f"period:{item.id}"))
            return view
        view = View(
            c.d,
            f"{item.name}\n"
            + t(
                f"Сколько единиц нужно? Введите число от 1 до {free}.",
                f"How many units? Enter a number between 1 and {free}.",
            ),
        )
        view.row(*[(str(i), f"qty:{i}") for i in range(1, min(5, free) + 1)])
        return view

    period = (
        f"{t.date(cart.start)} → {t.date(cart.end)}"
        if cart.start and cart.end
        else t("сегодня", "today")
    )
    lines = [
        f"{item.name} · {item.sku}",
        short(item.description or "", 400),
        "",
        t("Сутки", "Per day") + " · " + t.money(item.daily_rate, c.org.currency),
        t("Неделя", "Per week") + " · " + t.money(item.weekly_rate, c.org.currency),
        t("Залог", "Deposit") + " · " + t.money(item.deposit, c.org.currency),
        t("Доступно", "Available") + f" ({period}) · {free}",
    ]
    for key, value in list((item.specs or {}).items())[:4]:
        lines.append(short(f"{key} · {value}", 100))
    view = View(c.d, "\n".join(lines))
    if free > 0 and cart.start and cart.end:
        view.row((t("Выбрать количество", "Select quantity"), f"quantity:{item.id}"))
    view.row((t("Выбрать даты аренды", "Choose dates"), f"period:{item.id}"))
    if cart.lines:
        view.row((t("К корзине", "View cart"), "cart"))
    return view


def _dates(c: Chat) -> View:
    t = c.t
    sample = t.date(c.today + timedelta(days=2))
    if c.d.screen.stage == Stage.START:
        view = View(
            c.d,
            t(
                f"Когда начнётся аренда? Выберите день или пришлите дату, например {sample}.",
                f"When does your rental begin? Choose a day or send a date, e.g. {sample}.",
            ),
        )
        view.row((t("Сегодня", "Today"), "start:0"), (t("Завтра", "Tomorrow"), "start:1"))
        return view

    start = c.d.screen.draft_date
    if start is None:
        raise InvalidInput(t("Выберите дату начала.", "Choose a start date."))
    view = View(
        c.d,
        t(
            f"Начало · {t.date(start)}\nВыберите срок или пришлите дату возврата. "
            f"День возврата не оплачивается. Максимум {c.org.max_rental_days} сут.",
            f"Starts · {t.date(start)}\nChoose a duration or enter the return date. "
            f"The return day is excluded. Maximum {c.org.max_rental_days} days.",
        ),
    )
    view.row(
        *[
            (t(f"{days} сут.", f"{days} d"), f"end:{days}")
            for days in (1, 3, 5, 7)
            if days <= c.org.max_rental_days
        ]
    )
    return view


async def catalog(c: Chat) -> View:
    match c.d.screen.stage:
        case Stage.CATEGORIES:
            return await _categories(c)
        case Stage.PRODUCTS:
            return await _products(c)
        case Stage.PRODUCT | Stage.QUANTITY:
            return await _product(c)
        case _:
            return _dates(c)


def choose_date(c: Chat, action: str, arg: str) -> None:
    d, t = c.d, c.t
    if d.screen.stage == Stage.START:
        day = (
            c.today + timedelta(days=int(arg))
            if action == "start"
            else read_date(c.event.text.strip())
        )
        if day is None or day < c.today or day == date.max:
            raise InvalidInput(
                t("Укажите дату начала не раньше сегодняшней.", "Choose today or a later date.")
            )
        d.go(Stage.END, d.screen.key)
        d.screen.draft_date = day
        return

    start = d.screen.draft_date
    if start is None or start < c.today:
        raise InvalidInput(t("Выберите новую дату начала.", "Please select a new start date."))
    try:
        day = (
            start + timedelta(days=int(arg)) if action == "end" else read_date(c.event.text.strip())
        )
    except OverflowError:
        day = None
    if day is None or not 1 <= (day - start).days <= c.org.max_rental_days:
        raise InvalidInput(
            t("Проверьте срок и дату возврата.", "Check the duration and return date.")
        )
    d.cart.start, d.cart.end = start, day
    if d.screen.key:
        d.go(Stage.QUANTITY, d.screen.key)
    else:
        d.go(Stage.CART if d.cart.lines else Stage.CATEGORIES)


async def choose_quantity(c: Chat, action: str, arg: str) -> None:
    d, t = c.d, c.t
    raw = arg if action == "qty" else c.event.text.strip()
    item = await equipment(c, d.screen.id)
    free = await _free(c, item)
    if (
        not raw.isascii()
        or not raw.isdecimal()
        or len(raw) > 7
        or not 1 <= int(raw) <= min(free, 1_000_000)
    ):
        raise InvalidInput(
            t(
                f"Недопустимое количество. Доступно · {free}.",
                f"Invalid quantity. Available · {free}.",
            )
        )
    if item.id not in d.cart.lines and len(d.cart.lines) >= 100:
        raise InvalidInput(t("В одном заказе до 100 позиций.", "A cart supports up to 100 items."))
    d.cart.lines[item.id] = int(raw)
    d.home()
    d.go(Stage.CART)
