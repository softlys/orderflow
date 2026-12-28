from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Query, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import undefer

from app.api.deps import DB, Current
from app.core.errors import missing
from app.core.schemas import Data, Filters, Input, Text, fields
from app.db.models import Attachment, AuditLog
from app.db.query import ordered, page, search
from app.modules.activity import service


class NewComment(Input):
    body: Text
    internal: bool = False


router = APIRouter(tags=["Activity"])


@router.get("/activity/{entity}/{entity_id}")
async def activity(db: DB, actor: Current, entity: str, entity_id: UUID) -> Data:
    return await service.activity(db, actor, entity, entity_id)


@router.post("/activity/{entity}/{entity_id}/comments", status_code=201)
async def comment(db: DB, actor: Current, entity: str, entity_id: UUID, data: NewComment) -> Data:
    row = await service.comment(db, actor, entity, entity_id, data.body, data.internal)
    return fields(row, "id author created_at body internal")


@router.post("/activity/{entity}/{entity_id}/attachments", status_code=201)
async def attach(db: DB, actor: Current, entity: str, entity_id: UUID, file: UploadFile) -> Data:
    row = await service.attach(
        db, actor, entity, entity_id, file.filename or "", await file.read(service.MAX_FILE + 1)
    )
    return fields(row, "id filename size created_at")


@router.get("/attachments/{file_id}")
async def download(db: DB, actor: Current, file_id: UUID) -> Response:
    row = await db.scalar(
        select(Attachment)
        .where(Attachment.id == file_id, Attachment.org_id == actor.org_id)
        .options(undefer(Attachment.content))
    )
    if not row:
        raise missing()
    await service.target(db, actor, row.entity, row.entity_id)
    return Response(
        content=row.content,
        media_type=row.mime,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(row.filename, safe='')}",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


@router.get("/audit")
async def audit(db: DB, actor: Current, f: Annotated[Filters, Query()]) -> Data:
    actor.require("audit")
    stmt = select(AuditLog).where(AuditLog.org_id == actor.org_id)
    if f.q:
        stmt = stmt.where(search(f.q, AuditLog.actor_name, AuditLog.action, AuditLog.entity))
    if f.status:
        stmt = stmt.where(AuditLog.entity == f.status)
    rows, total = await page(db, ordered(stmt, AuditLog, f, "created_at action entity"), f)
    return f.result([fields(r, service.AUDIT_FIELDS) for r in rows], total)
