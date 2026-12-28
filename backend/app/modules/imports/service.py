"""DataBridge orchestration. Each outbox message advances exactly one checkpoint."""

import asyncio
import hashlib
from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import delete, insert, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor, get_actor
from app.core.errors import DomainError, conflict, forbidden, missing
from app.core.events import audit, enqueue, notify
from app.db.base import utcnow

from .apply import apply_batch
from .fields import FIELDS, REQUIRED, EntityName
from .models import ImportIssue, ImportJob, ImportRow, ImportTemplate
from .normalize import check_mapping
from .planning import validate_batch
from .schemas import Preview, TemplateInput, ValidationInput
from .spreadsheet import FileProblem, parse_file

VALIDATE_BATCH = 200
APPLY_BATCH = 40
_PARSERS = asyncio.Semaphore(2)


async def get_job(
    db: AsyncSession,
    actor: Actor,
    job_id: UUID,
    *,
    lock: bool = False,
) -> ImportJob:
    actor.require("imports")
    query = select(ImportJob).where(ImportJob.org_id == actor.org_id, ImportJob.id == job_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    job = await db.scalar(query)
    if not job or (job.status == "preview" and job.author_id != actor.member_id):
        raise missing()
    if lock and job.author_id != actor.member_id:
        raise forbidden()
    return job


async def preview(
    db: AsyncSession,
    actor: Actor,
    filename: str,
    body: bytes,
    entity: EntityName,
    sheet: str | None = None,
    header_row: int | None = None,
) -> Preview:
    actor.require("imports")
    try:
        async with _PARSERS:
            parsed = await asyncio.to_thread(parse_file, filename, body, entity, sheet, header_row)
    except FileProblem as exc:
        raise DomainError("invalid_spreadsheet", str(exc), 422) from exc
    # Expire abandoned previews. Never persist the binary upload or use its name as a path.
    await db.execute(
        delete(ImportJob).where(
            ImportJob.org_id == actor.org_id,
            ImportJob.status == "preview",
            ImportJob.created_at < utcnow() - timedelta(days=1),
        )
    )
    digest = hashlib.sha256(body)
    digest.update(f":{entity}:{parsed.sheet}".encode())
    content_key = digest.hexdigest()
    duplicate_id = await db.scalar(
        select(ImportJob.id).where(
            ImportJob.org_id == actor.org_id,
            ImportJob.confirmed_key == content_key,
        )
    )
    job = ImportJob(
        org_id=actor.org_id,
        author_id=actor.member_id,
        filename=filename,
        entity=entity,
        sheet=parsed.sheet,
        headers=parsed.headers,
        mapping=parsed.mapping,
        content_key=content_key,
        total=len(parsed.rows),
    )
    db.add(job)
    await db.flush()
    for offset in range(0, job.total, 500):
        await db.execute(
            insert(ImportRow),
            [
                {"org_id": actor.org_id, "job_id": job.id, "row_number": number, "raw": values}
                for number, values in parsed.rows[offset : offset + 500]
            ],
        )
    await audit(
        db, actor, "import.preview", "import", job.id, {"entity": entity, "rows": job.total}
    )
    return Preview(
        id=job.id,
        filename=filename,
        entity=entity,
        sheets=parsed.sheets,
        sheet=parsed.sheet,
        header_row=parsed.header_row,
        headers=parsed.headers,
        rows=[raw for _, raw in parsed.rows[:10]],
        total=job.total,
        mapping=job.mapping,
        fields=list(FIELDS[entity]),
        required=list(REQUIRED[entity]),
        encoding=parsed.encoding,
        delimiter=parsed.delimiter,
        duplicate_id=duplicate_id,
    )


async def save_template(db: AsyncSession, actor: Actor, data: TemplateInput) -> ImportTemplate:
    actor.require("imports")
    check_mapping(data.entity, data.mapping)
    query = (
        pg_insert(ImportTemplate)
        .values(org_id=actor.org_id, **data.model_dump())
        .on_conflict_do_update(
            index_elements=[ImportTemplate.org_id, ImportTemplate.entity, ImportTemplate.name],
            set_={"mapping": data.mapping, "updated_at": utcnow()},
        )
        .returning(ImportTemplate)
    )
    record = (await db.scalars(query.execution_options(populate_existing=True))).one()
    await audit(db, actor, "import.template", "template", record.id, {"entity": data.entity})
    return record


async def _schedule(db: AsyncSession, job: ImportJob) -> None:
    step = "validate" if job.status == "validating" else "apply"
    payload = {
        "job_id": str(job.id),
        "step": step,
        "revision": job.revision,
        "offset": job.processed,
    }
    key = f"import:{job.id}:{step}:{job.revision}:{job.processed}"
    await enqueue(db, job.org_id, "imports.run", payload, key)


async def _advance(db: AsyncSession, actor: Actor, job: ImportJob) -> None:
    validating = job.status == "validating"
    rows = (
        await db.scalars(
            select(ImportRow)
            .where(
                ImportRow.org_id == actor.org_id,
                ImportRow.job_id == job.id,
                ImportRow.status == ("pending" if validating else "valid"),
            )
            .order_by(ImportRow.row_number)
            .limit(VALIDATE_BATCH if validating else APPLY_BATCH)
            .with_for_update()
        )
    ).all()
    if not rows:
        raise DomainError("invalid_checkpoint", "Нет ожидаемых строк для обработки.")
    if validating:
        await validate_batch(db, actor, job, list(rows))
        job.processed += len(rows)
    else:
        job.status = "processing"
        await apply_batch(db, actor, job, list(rows))
    if job.processed < job.total:
        await _schedule(db, job)
    elif validating:
        job.status = "ready"
        await audit(
            db,
            actor,
            "import.validated",
            "import",
            job.id,
            {"valid": job.valid, "duplicates": job.duplicates, "invalid": job.invalid},
        )
    else:
        job.status = "completed"
        summary = f"Создано {job.created}, обновлено {job.updated}, пропущено {job.skipped}."
        await notify(
            db,
            job.org_id,
            job.author_id,
            "import.completed",
            "Импорт завершён",
            summary,
            f"import.completed:{job.id}",
            "/imports",
        )
        await audit(
            db,
            actor,
            "import.completed",
            "import",
            job.id,
            {"created": job.created, "updated": job.updated, "skipped": job.skipped},
        )
        # The issue report keeps only erroneous values, and the ledger retains affected UUIDs.
        await db.flush()
        await db.execute(
            update(ImportRow)
            .where(ImportRow.org_id == job.org_id, ImportRow.job_id == job.id)
            .values(raw=[], normalized={}, identity_keys=[])
        )
    await db.flush()


async def validate(
    db: AsyncSession,
    actor: Actor,
    job_id: UUID,
    data: ValidationInput,
) -> ImportJob:
    job = await get_job(db, actor, job_id, lock=True)
    if job.status not in {"preview", "ready"}:
        raise conflict("Файл уже обрабатывается или импортирован.")
    check_mapping(job.entity, data.mapping, job.headers)
    if job.status == "ready":
        await db.execute(
            delete(ImportIssue).where(
                ImportIssue.org_id == actor.org_id, ImportIssue.job_id == job.id
            )
        )
        await db.execute(
            update(ImportRow)
            .where(
                ImportRow.org_id == actor.org_id,
                ImportRow.job_id == job.id,
            )
            .values(status="pending", target_id=None, identity_keys=[], normalized={})
        )
    job.mapping = data.mapping
    job.mode = data.mode
    job.status = "validating"
    job.valid = job.invalid = job.duplicates = job.processed = 0
    job.revision += 1
    if job.total <= VALIDATE_BATCH:
        await _advance(db, actor, job)
    else:
        await _schedule(db, job)
    await db.flush()
    return job


async def confirm(db: AsyncSession, actor: Actor, job_id: UUID) -> ImportJob:
    job = await get_job(db, actor, job_id, lock=True)
    if job.confirmed_key and job.status in {"queued", "processing", "completed"}:
        return job
    if job.status != "ready" or job.mode == "validate":
        raise conflict("Сначала проверьте таблицу в режиме записи.")
    if not job.valid:
        raise conflict("Нет строк, готовых к импорту.")
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k,0))"),
        {"k": f"confirm:{job.org_id}:{job.content_key}"},
    )
    if await db.scalar(
        select(ImportJob.id).where(
            ImportJob.org_id == actor.org_id,
            ImportJob.confirmed_key == job.content_key,
        )
    ):
        raise conflict("Этот лист уже принят. Проверьте журнал импорта.")
    job.confirmed_key = job.content_key
    job.status = "queued"
    job.skipped = job.invalid + job.duplicates
    job.processed = job.skipped
    await _schedule(db, job)
    await audit(db, actor, "import.confirmed", "import", job.id, {"mode": job.mode})
    await db.flush()
    return job


async def _checkpoint(
    db: AsyncSession,
    org_id: UUID,
    payload: dict[str, Any],
) -> ImportJob | None:
    job = await db.scalar(
        select(ImportJob)
        .where(
            ImportJob.org_id == org_id,
            ImportJob.id == UUID(payload["job_id"]),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not job or payload.get("offset") != job.processed or payload.get("revision") != job.revision:
        return None
    if payload.get("step") == "validate" and job.status == "validating":
        return job
    if payload.get("step") == "apply" and job.status in {"queued", "processing"}:
        return job
    return None


async def run_import(db: AsyncSession, org_id: UUID, payload: dict[str, Any]) -> None:
    job = await _checkpoint(db, org_id, payload)
    if not job:
        return
    actor = await get_actor(db, org_id, job.author_id)
    actor.require("imports")
    await _advance(db, actor, job)


async def on_failure(db: AsyncSession, org_id: UUID, payload: dict[str, Any], error: str) -> None:
    job = await _checkpoint(db, org_id, payload)
    if not job:
        return
    job.status = "failed"
    job.message = "Не удалось обработать пакет. Проверьте права и журнал фоновых задач."
    await notify(
        db,
        org_id,
        job.author_id,
        "import.failed",
        "Сбой импорта",
        job.message,
        f"import.failed:{job.id}",
        "/imports",
    )
