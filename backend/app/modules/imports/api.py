import asyncio
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Form, Query, Response, UploadFile
from sqlalchemy import Select, func, select

from app.api.deps import DB, Current
from app.core.errors import DomainError
from app.db.query import search
from app.modules.leads.analysis import suggest_headers

from . import service
from .fields import EntityName
from .models import ImportIssue, ImportJob, ImportTemplate
from .report import issue_workbook
from .schemas import (
    Job,
    Page,
    Preview,
    Problem,
    SuggestedMapping,
    TemplateInput,
    TemplateView,
    ValidationInput,
)
from .spreadsheet import MAX_BYTES

router = APIRouter(prefix="/imports", tags=["DataBridge"])
type Number = Annotated[int, Query(ge=1, le=1_000_000)]
type Size = Annotated[int, Query(ge=1, le=100)]


def _issues(job: ImportJob) -> Select[ImportIssue]:
    return (
        select(ImportIssue)
        .where(
            ImportIssue.org_id == job.org_id,
            ImportIssue.job_id == job.id,
        )
        .order_by(ImportIssue.row, ImportIssue.id)
    )


async def _view(db: DB, job: ImportJob) -> Job:
    view = Job.model_validate(job)
    if job.invalid or job.duplicates:
        problems = await db.scalars(_issues(job).limit(50))
        view.errors = [Problem.model_validate(p) for p in problems]
    return view


@router.post("/preview")
async def upload(
    db: DB,
    actor: Current,
    file: UploadFile,
    entity: Annotated[EntityName, Form()] = "customers",
    sheet: Annotated[str | None, Form(max_length=256)] = None,
    header_row: Annotated[int | None, Form(ge=1, le=30)] = None,
) -> Preview:
    actor.require("imports")
    body = await file.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise DomainError("file_too_large", "Размер файла превышает 10 МБ.", 413)
    return await service.preview(db, actor, file.filename or "", body, entity, sheet, header_row)


@router.get("/templates")
async def templates(db: DB, actor: Current, entity: EntityName | None = None) -> list[TemplateView]:
    actor.require("imports")
    query = select(ImportTemplate).where(ImportTemplate.org_id == actor.org_id)
    if entity:
        query = query.where(ImportTemplate.entity == entity)
    records = await db.scalars(query.order_by(ImportTemplate.name))
    return [TemplateView.model_validate(r) for r in records]


@router.post("/templates")
async def save_template(db: DB, actor: Current, data: TemplateInput) -> TemplateView:
    return TemplateView.model_validate(await service.save_template(db, actor, data))


@router.post("/preview/{job_id}/suggest")
async def suggest(db: DB, actor: Current, job_id: UUID) -> SuggestedMapping:
    job = await service.get_job(db, actor, job_id)
    result = await suggest_headers(db, actor, job.entity, job.headers, job.mapping)
    return SuggestedMapping(mapping=result.mapping, provider=result.provider)


@router.post("/preview/{job_id}/validate")
async def validate(db: DB, actor: Current, job_id: UUID, data: ValidationInput) -> Job:
    return await _view(db, await service.validate(db, actor, job_id, data))


@router.get("")
async def history(
    db: DB,
    actor: Current,
    page: Number = 1,
    size: Size = 20,
    q: Annotated[str, Query(max_length=150)] = "",
    status: str | None = None,
) -> Page[Job]:
    actor.require("imports")
    query = select(ImportJob).where(ImportJob.org_id == actor.org_id, ImportJob.status != "preview")
    if q:
        query = query.where(search(q, ImportJob.filename))
    if status:
        query = query.where(ImportJob.status == status)
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    records = await db.scalars(
        query.order_by(ImportJob.created_at.desc(), ImportJob.id.desc())
        .offset((page - 1) * size)
        .limit(size)
    )
    return Page[Job](
        items=[Job.model_validate(job) for job in records],
        total=total or 0,
        page=page,
        page_size=size,
    )


@router.get("/{job_id}")
async def detail(db: DB, actor: Current, job_id: UUID) -> Job:
    return await _view(db, await service.get_job(db, actor, job_id))


@router.post("/{job_id}/confirm", status_code=202)
async def confirm(db: DB, actor: Current, job_id: UUID) -> Job:
    return await _view(db, await service.confirm(db, actor, job_id))


@router.get("/{job_id}/errors")
async def errors(
    db: DB,
    actor: Current,
    job_id: UUID,
    page: Number = 1,
    size: Size = 50,
) -> Page[Problem]:
    job = await service.get_job(db, actor, job_id)
    records = await db.scalars(_issues(job).offset((page - 1) * size).limit(size))
    return Page[Problem](
        items=[Problem.model_validate(row) for row in records],
        total=job.invalid + job.duplicates,
        page=page,
        page_size=size,
    )


@router.get("/{job_id}/errors.xlsx", response_class=Response)
async def download(db: DB, actor: Current, job_id: UUID) -> Response:
    job = await service.get_job(db, actor, job_id)
    records = await db.scalars(_issues(job))
    issues = [Problem.model_validate(record) for record in records]
    return Response(
        await asyncio.to_thread(issue_workbook, issues),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="issues-{job_id}.xlsx"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
