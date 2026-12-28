import json
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError, conflict
from app.core.security import digest
from app.db.models import IdempotencyKey


def fingerprint(data: object) -> str:
    return digest(
        json.dumps(data, sort_keys=True, default=str, ensure_ascii=False, separators=(",", ":"))
    )


async def claim(
    db: AsyncSession, org_id: UUID, scope: str, key: str, payload: object
) -> tuple[UUID, bool]:
    """The unique index waits for concurrent writers. Failed transactions release their claim."""
    if not key.strip() or len(key) > 220:
        raise DomainError("invalid_key", "Некорректный ключ идемпотентности", 422)
    value = fingerprint(payload)
    resource = uuid4()
    taken = await db.scalar(
        insert(IdempotencyKey)
        .values(org_id=org_id, scope=scope, key=key, fingerprint=value, resource_id=resource)
        .on_conflict_do_nothing(index_elements=["org_id", "scope", "key"])
        .returning(IdempotencyKey.resource_id)
    )
    if taken:
        return resource, True
    existing = (
        await db.scalars(
            select(IdempotencyKey).where(
                IdempotencyKey.org_id == org_id,
                IdempotencyKey.scope == scope,
                IdempotencyKey.key == key,
            )
        )
    ).one()
    if existing.fingerprint != value:
        raise conflict("Ключ запроса уже использован для других данных")
    return existing.resource_id, False
