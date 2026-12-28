import asyncio
import hashlib
import secrets

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError
from redis.asyncio import Redis

from app.core.config import settings
from app.core.errors import DomainError

hasher = PasswordHasher(type=Type.ID, memory_cost=32768, time_cost=3, parallelism=2)
DUMMY = hasher.hash(secrets.token_urlsafe(32))


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def random_token() -> str:
    return secrets.token_urlsafe(32)


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(hasher.hash, password)


async def verify_password(encoded: str | None, password: str) -> bool:
    try:
        valid = await asyncio.to_thread(hasher.verify, encoded or DUMMY, password)
        return bool(encoded and valid)
    except (VerificationError, InvalidHashError):
        return False


async def throttle(bucket: str, identity: str, limit: int, period: int = 60) -> None:
    key = f"of:{settings.app_env}:rate:{bucket}:{digest(identity)}"
    async with Redis.from_url(settings.redis_url, socket_timeout=3) as client:
        result = await client.execute_command(
            "EVAL",
            """
           local count = redis.call('INCR', KEYS[1])
           if count == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
           return count
        """,
            1,
            key,
            period,
        )
    if result > limit:
        raise DomainError("rate_limit", "Слишком много запросов. Повторите позже", 429)
