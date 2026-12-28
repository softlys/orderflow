from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings

# Asyncpg connections belong to an event loop. Test functions may use separate loops.
engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    hide_parameters=True,
    poolclass=NullPool if settings.app_env == "test" else None,
    connect_args={
        "server_settings": {"timezone": "UTC", "statement_timeout": "30000", "lock_timeout": "6000"}
    },
)
Session = async_sessionmaker(engine, expire_on_commit=False)
