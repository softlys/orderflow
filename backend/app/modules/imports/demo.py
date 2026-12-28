"""Exercise both input formats with reserved synthetic contacts and one correctable error."""

from io import BytesIO

from openpyxl import Workbook
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.config import settings
from app.core.errors import forbidden
from app.db.models import Customer, Equipment, Order

from .schemas import TemplateInput, ValidationInput
from .service import confirm, preview, run_import, save_template, validate


def _xlsx() -> bytes:
    book = Workbook()
    sheet = book.active
    assert sheet
    sheet.title = "Заявители"
    sheet.append(["Имя", "Email", "Компания"])
    sheet.append(["Лада Орлова", "sample-import-a@example.com", "Демо Север"])
    sheet.append(["Лев Майский", "sample-import-b@example.com", "Демо Юг"])
    sheet.append(["Мария Полевая", "исправить адрес", "Демо Запад"])
    output = BytesIO()
    book.save(output)
    book.close()
    return output.getvalue()


async def seed(
    db: AsyncSession,
    actor: Actor,
    orders: list[Order],
    customers: list[Customer],
    equipment: list[Equipment],
) -> None:
    if settings.app_env not in {"test", "demo"} or not actor.org.demo:
        raise forbidden()
    csv_data = (
        "Client Name;Email;Company\n"
        "Вера Мостова;sample-import-c@example.com;Демо Мастерская\n"
        "Роман Лучевой;sample-import-d@example.com;Демо Сцена\n"
        "Ирина Белова;sample-import-e@example.com;Демо Монтаж\n"
    ).encode()
    for filename, body in (("rentora_partners.csv", csv_data), ("rentora_clients.xlsx", _xlsx())):
        proposal = await preview(db, actor, filename, body, "customers")
        await save_template(
            db,
            actor,
            TemplateInput(
                name=f"Rentora · {proposal.sheet}",
                entity="customers",
                mapping=proposal.mapping,
            ),
        )
        await validate(
            db, actor, proposal.id, ValidationInput(mapping=proposal.mapping, mode="create")
        )
        job = await confirm(db, actor, proposal.id)
        await run_import(
            db,
            actor.org_id,
            {
                "job_id": str(job.id),
                "step": "apply",
                "revision": job.revision,
                "offset": job.processed,
            },
        )
