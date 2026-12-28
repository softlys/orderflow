import asyncio
import re
from io import BytesIO
from pathlib import PurePath
from uuid import UUID

from PIL import Image, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import MANAGERS, Actor
from app.core.errors import DomainError, forbidden, missing
from app.core.events import audit, notify, notify_managers
from app.core.schemas import Data, fields
from app.db.models import Attachment, AuditLog, Comment, Customer, Membership, Order, Task
from app.db.query import scoped_get
from app.modules.orders.policy import get_order
from app.modules.tasks.service import get_task

MAX_FILE = 5 * 1024 * 1024
AUDIT_FIELDS = "id actor_name action entity entity_id details created_at"
MIMES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".pdf": "application/pdf",
}


async def target(
    db: AsyncSession, actor: Actor, entity: str, entity_id: UUID
) -> Order | Task | Customer:
    if entity == "order":
        return await get_order(db, actor, entity_id)
    if entity == "task":
        return await get_task(db, actor, entity_id)
    if entity == "customer":
        actor.require("customers.read")
        return await scoped_get(db, Customer, actor.org_id, entity_id)
    raise missing()


async def comment(
    db: AsyncSession, actor: Actor, entity: str, entity_id: UUID, body: str, internal: bool = False
) -> Comment:
    obj = await target(db, actor, entity, entity_id)
    if actor.role == "customer" and internal:
        raise forbidden()
    if not body.strip() or len(body) > 4000:
        raise DomainError("invalid_body", "Укажите комментарий до 4000 символов", 422)
    row = Comment(
        org_id=actor.org_id,
        author=actor.name,
        entity=entity,
        entity_id=entity_id,
        body=body.strip(),
        internal=internal,
    )
    db.add(row)
    await db.flush()
    await audit(db, actor, "comment.created", entity, entity_id, {"internal": internal})
    link = f"/{entity}s/{entity_id}"
    key = f"comment:{row.id}"
    await notify_managers(db, actor.org_id, "comment", "Новый комментарий", actor.name, key, link)
    if isinstance(obj, Order) and not internal and actor.role != "customer":
        recipient = await db.scalar(
            select(Membership.id).where(
                Membership.org_id == actor.org_id, Membership.customer_id == obj.customer_id
            )
        )
        if recipient:
            await notify(
                db,
                actor.org_id,
                recipient,
                "comment",
                "Комментарий к заказу",
                obj.number,
                key,
                link,
            )
    if isinstance(obj, (Order, Task)) and obj.assignee_id and obj.assignee_id != actor.member_id:
        await notify(
            db, actor.org_id, obj.assignee_id, "comment", "Новый комментарий", actor.name, key, link
        )
    return row


def validated_file(filename: str, content: bytes) -> str:
    if not content or len(content) > MAX_FILE:
        raise DomainError("file_size", "Допустимый размер файла — до 5 МБ", 413)
    if (
        not 1 <= len(filename) <= 160
        or re.search(r'[\\/<>:"|?*\x00-\x1f\x7f]', filename)
        or ".." in filename
    ):
        raise DomainError("filename", "Проверьте имя файла", 422)
    ext = PurePath(filename).suffix.lower()
    if ext == ".pdf":
        if content.startswith(b"%PDF-") and content.rstrip().endswith(b"%%EOF"):
            return MIMES[ext]
    elif ext in MIMES:
        try:
            with Image.open(BytesIO(content), formats=["JPEG", "PNG"]) as image:
                if image.width * image.height > 20_000_000:
                    raise DomainError("pixels", "Изображение слишком велико", 413)
                image.verify()
                if image.format and Image.MIME[image.format] == MIMES[ext]:
                    return MIMES[ext]
        except (
            UnidentifiedImageError,
            OSError,
            ValueError,
            SyntaxError,
            Image.DecompressionBombError,
        ) as exc:
            raise DomainError("image_content", "Изображение повреждено", 422) from exc
    raise DomainError("file_type", "Загрузите файл PDF, JPEG или PNG", 415)


async def attach(
    db: AsyncSession, actor: Actor, entity: str, entity_id: UUID, filename: str, content: bytes
) -> Attachment:
    await target(db, actor, entity, entity_id)
    mime = await asyncio.to_thread(validated_file, filename, content)
    row = Attachment(
        org_id=actor.org_id,
        entity=entity,
        entity_id=entity_id,
        filename=filename,
        size=len(content),
        mime=mime,
        content=content,
    )
    db.add(row)
    await db.flush()
    await audit(
        db, actor, "attachment.created", entity, entity_id, {"id": str(row.id), "size": row.size}
    )
    return row


async def activity(db: AsyncSession, actor: Actor, entity: str, entity_id: UUID) -> Data:
    await target(db, actor, entity, entity_id)
    org = actor.org_id
    comments = select(Comment).where(
        Comment.org_id == org, Comment.entity == entity, Comment.entity_id == entity_id
    )
    if actor.role == "customer":
        comments = comments.where(Comment.internal.is_(False))
    files = select(Attachment).where(
        Attachment.org_id == org, Attachment.entity == entity, Attachment.entity_id == entity_id
    )
    history: list[Data] = []
    if actor.role in MANAGERS:
        subjects = [entity_id]
        if entity == "customer":
            subjects.extend(
                await db.scalars(
                    select(Customer.id).where(
                        Customer.org_id == org, Customer.merged_into == entity_id
                    )
                )
            )
        events = select(AuditLog).where(
            AuditLog.org_id == org, AuditLog.entity == entity, AuditLog.entity_id.in_(subjects)
        )
        history = [
            fields(r, AUDIT_FIELDS)
            for r in await db.scalars(events.order_by(AuditLog.created_at.desc()).limit(500))
        ]
    return dict(
        history=history,
        comments=[
            fields(c, "id author created_at body internal")
            for c in await db.scalars(comments.order_by(Comment.created_at.desc()).limit(500))
        ],
        attachments=[
            fields(a, "id filename size created_at")
            for a in await db.scalars(files.order_by(Attachment.created_at.desc()).limit(500))
        ],
    )
