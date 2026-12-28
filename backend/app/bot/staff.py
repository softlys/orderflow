"""Task inbox, checklists, photo reports and a local-day manager brief."""

from collections.abc import Buffer
from datetime import datetime, time, timedelta
from io import BytesIO
from zoneinfo import ZoneInfo

from aiogram.exceptions import TelegramAPIError
from aiohttp import ClientError

from app.bot.context import PAGE_SIZE, Chat, InvalidInput
from app.bot.locale import short
from app.bot.state import Stage, View
from app.core.config import settings
from app.core.errors import DomainError
from app.db.base import utcnow
from app.db.models import Task
from app.modules.activity.service import attach, comment
from app.modules.employees.service import employee_detail
from app.modules.tasks.service import (
    TASK_CLOSED,
    change_task,
    task_detail,
    update_checklist,
    visible,
)

MAX_PHOTO = 5 * 1024 * 1024


class _Photo(BytesIO):
    def write(self, data: Buffer, /) -> int:
        if self.tell() + memoryview(data).nbytes > MAX_PHOTO:
            raise OverflowError
        return super().write(data)


async def _photo(c: Chat) -> None:
    event = c.event
    if not event.photo_id:
        raise InvalidInput(c.t("Пришлите фотографию.", "Please send a photo."))
    if event.photo_size and event.photo_size > MAX_PHOTO:
        raise InvalidInput(c.t("Фото больше 5 МБ.", "The photo is over 5 MB."))
    try:
        with _Photo() as buffer:
            await c.bot.download(event.photo_id, destination=buffer, timeout=12)
            image = buffer.getvalue()
    except (TimeoutError, OverflowError, TelegramAPIError, ClientError, ValueError):
        raise InvalidInput(
            c.t("Не удалось получить фото. Попробуйте ещё раз.", "Photo unavailable. Try again.")
        ) from None
    if image.startswith(b"\x89PNG\r\n\x1a\n"):
        ext = "png"
    elif image.startswith(b"\xff\xd8\xff"):
        ext = "jpg"
    else:
        raise InvalidInput(c.t("Нужен файл PNG или JPEG.", "Use a PNG or JPEG file."))
    await attach(c.db, c.member, "task", c.d.screen.id, f"report.{ext}", image)
    c.notice = c.t("Фотоотчёт прикреплён.", "Photo attached.")


async def _tasks(c: Chat) -> View:
    d, t = c.d, c.t
    query = visible(c.member)
    if d.screen.key == "review":
        c.member.require("tasks.write")
        query = query.where(Task.status == "review")
    else:
        query = query.where(Task.assignee_id == c.member.member_id)
    active = Task.status.notin_(TASK_CLOSED)
    if d.screen.key == "new":
        query = query.where(Task.status == "new")
    elif d.screen.key == "today":
        start = datetime.combine(c.today, time.min, tzinfo=ZoneInfo(c.org.timezone))
        query = query.where(
            active, Task.deadline >= start, Task.deadline < start + timedelta(days=1)
        )
    elif d.screen.key == "late":
        query = query.where(active, Task.deadline < utcnow())
    rows = (
        await c.db.scalars(
            query.order_by(Task.deadline.asc().nulls_last(), Task.id)
            .offset(c.offset)
            .limit(PAGE_SIZE + 1)
        )
    ).all()
    title = {
        "new": t("Новые задачи", "New tasks"),
        "review": t("На проверке", "Awaiting review"),
        "today": t("Сегодня", "Due today"),
        "late": t("Просроченные задачи", "Overdue tasks"),
    }.get(d.screen.key, t("Мои задачи", "My tasks"))
    view = View(d, title if rows else title + "\n" + t("Задач пока нет.", "No tasks yet."))
    for task in rows[:PAGE_SIZE]:
        view.row((f"{short(task.title, 28)} · {t.label(task.status)}", f"task:{task.id}"))
    view.pagination(len(rows) > PAGE_SIZE)
    return view


async def _summary(c: Chat) -> View:
    from app.modules.analytics.service import summary

    c.member.require("analytics")
    d, t = c.d, c.t
    data = await summary(c.db, c.member, c.today, c.today)
    metrics = data["metrics"]
    lines = [
        f"{c.org.name} · {t.date(c.today)} ({c.org.timezone})",
        "",
        t("Заявки", "Orders") + f" · {metrics['orders']}",
        t("Из них активны", "Active") + f" · {metrics['active']}",
        t("Просрочены", "Overdue") + f" · {metrics['overdue']}",
        t("Выручка", "Revenue") + " · " + t.money(metrics["revenue"], c.org.currency),
        "",
        t("Загрузка · активных задач", "Workload · active tasks"),
    ]
    employees = sorted(data["employees"], key=lambda e: -e["stats"]["active"])
    for employee in employees[c.offset : c.offset + PAGE_SIZE]:
        lines.append(short(employee["name"]) + f" · {employee['stats']['active']}")
    if not employees:
        lines.append(t("Сотрудников пока нет.", "No employees yet."))
    view = View(d, "\n".join(lines))
    view.pagination(len(employees) > c.offset + PAGE_SIZE)
    if c.simulated or settings.app_url.startswith("https://"):
        view.link(t("Открыть веб-панель", "Open dashboard"), settings.app_url)
    return view


async def _stats(c: Chat) -> View:
    t = c.t
    employee = await employee_detail(c.db, c.member, c.member.member_id)
    stats = employee["stats"]
    return View(
        c.d,
        "\n".join(
            [
                t("Моя статистика", "My statistics"),
                t("Назначено", "Assigned") + f" · {stats['total']}",
                t("Активно", "Active") + f" · {stats['active']}",
                t("Завершено", "Completed") + f" · {stats['completed']}",
                t("Просрочено", "Overdue") + f" · {stats['overdue']}",
                t("Доработки", "Rework") + f" · {stats['rework']}",
                t("В срок", "On time") + f" · {stats['on_time_pct']}%",
                t("В среднем, ч", "Average, h") + f" · {stats['avg_hours']}",
            ]
        ),
    )


async def staff_view(c: Chat) -> View:
    d, t = c.d, c.t
    match d.screen.stage:
        case Stage.SUMMARY:
            return await _summary(c)
        case Stage.STATS:
            return await _stats(c)
        case Stage.TASKS:
            return await _tasks(c)
        case Stage.COMMENT:
            return View(d, t("Напишите комментарий к задаче.", "Enter a task comment."))
        case Stage.PHOTO:
            return View(
                d,
                t("Пришлите фотоотчёт одним изображением.", "Send a single image as your report."),
            )
        case Stage.TASK_CANCEL:
            c.member.require("tasks.write")
            view = View(d, t("Отменить задачу?", "Cancel this task?"))
            view.row((t("Да, отменить задачу", "Yes, cancel task"), "cancel_task"))
            return view

    task = await task_detail(c.db, c.member, d.screen.id)
    d.screen.version = task["version"]
    lines = [
        short(task["title"], 180),
        t.label(task["status"]) + " · " + t.label(task["priority"]),
        task["assignee_name"],
        t("Дедлайн", "Due") + " · " + t.deadline(task["deadline"], c.org.timezone),
        task.get("order_number") or "",
        short(task.get("description") or "", 600),
    ]
    view = View(d, "\n".join(lines))
    checklist = task.get("checklist") or []
    for i, entry in enumerate(checklist[c.offset : c.offset + PAGE_SIZE], start=c.offset):
        mark = "✓" if entry["done"] else "○"
        label = f"{mark} {short(entry['text'])}"
        if task["status"] in TASK_CLOSED or task["status"] == "review":
            view.text += "\n" + label
        else:
            view.row((label, f"check:{i}"))
    view.pagination(len(checklist) > c.offset + PAGE_SIZE)
    if task.get("order_id") and c.manager:
        view.row((t("К заказу", "Open order"), f"order:{task['order_id']}"))
    for status in task["transitions"]:
        if status == "review" and not all(item["done"] for item in checklist):
            continue
        view.row((t.task_action(status), f"task_status:{status}"))
    view.row((t("Комментарий", "Comment"), "comment"), (t("Фотоотчёт", "Photo"), "photo"))
    return view


async def handle_staff(c: Chat, op: str, arg: str) -> None:
    d, t = c.d, c.t
    screen = d.screen
    if screen.stage not in {Stage.TASK, Stage.COMMENT, Stage.PHOTO, Stage.TASK_CANCEL}:
        raise InvalidInput(t("Выберите действие.", "Choose an action."))
    if op in {"comment", "photo"}:
        d.go(Stage.COMMENT if op == "comment" else Stage.PHOTO, screen.key, version=screen.version)
        return

    task = await task_detail(c.db, c.member, screen.id)
    if task["version"] != screen.version:
        raise DomainError("stale_task", "Задача изменилась. Откройте её заново.", 409)
    if op == "task_status" and arg == "cancelled":
        d.go(Stage.TASK_CANCEL, screen.key, version=screen.version)
    elif op == "cancel_task":
        c.member.require("tasks.write")
        await change_task(c.db, c.member, screen.id, "cancelled", screen.version)
        c.notice = t("Задача отменена.", "Task cancelled.")
        d.back()
    elif op == "task_status":
        await change_task(c.db, c.member, screen.id, arg, screen.version)
        c.notice = t("Статус изменён.", "Status changed.")
    elif op == "check":
        checklist = [dict(entry) for entry in task["checklist"]]
        index = int(arg)
        checklist[index]["done"] = not checklist[index]["done"]
        await update_checklist(c.db, c.member, screen.id, checklist, screen.version)
    elif screen.stage == Stage.COMMENT:
        await comment(c.db, c.member, "task", screen.id, c.text(1, 1500))
        c.notice = t("Комментарий добавлен.", "Comment added.")
        d.back()
    elif screen.stage == Stage.PHOTO:
        await _photo(c)
        d.back()
    else:
        raise InvalidInput(t("Выберите действие.", "Choose an action."))
