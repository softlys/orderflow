"""Transactional Alembic entrypoint. Never echo connection strings."""

import asyncio

from alembic import context
from sqlalchemy import Connection, pool
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import settings
from app.db.registry import Base


def migrate(connection: Connection | None = None) -> None:
    context.configure(
        connection=connection,
        url=settings.database_url if connection is None else None,
        target_metadata=Base.metadata,
        compare_type=True,
        literal_binds=connection is None,
    )
    with context.begin_transaction():
        context.run_migrations()


async def online() -> None:
    engine = create_async_engine(
        settings.database_url, poolclass=pool.NullPool, hide_parameters=True
    )
    async with engine.connect() as conn:
        await conn.run_sync(migrate)
    await engine.dispose()


if context.is_offline_mode():
    migrate()
else:
    asyncio.run(online())
