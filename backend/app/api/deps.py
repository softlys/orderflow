from collections.abc import AsyncIterator
from hmac import compare_digest
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor, get_actor
from app.core.errors import DomainError, unauthorized
from app.core.security import digest
from app.db.base import utcnow
from app.db.models import LoginSession
from app.db.session import Session


async def transaction() -> AsyncIterator[AsyncSession]:
    async with Session.begin() as db:
        yield db


DB = Annotated[AsyncSession, Depends(transaction, scope="function")]


async def resolve_session(
    db: AsyncSession, request: Request, *, lock: bool = False
) -> LoginSession:
    token = request.cookies.get("of_session")
    if not token:
        raise unauthorized()
    stmt = select(LoginSession).where(
        LoginSession.token_hash == digest(token),
        LoginSession.revoked.is_(False),
        LoginSession.expires_at > utcnow(),
    )
    session = await db.scalar(stmt.with_for_update() if lock else stmt)
    if not session:
        raise unauthorized()
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        csrf = request.headers.get("X-CSRF-Token", "")
        if (
            not csrf
            or not compare_digest(digest(csrf), session.csrf_hash)
            or not compare_digest(digest(request.cookies.get("of_csrf", "")), session.csrf_hash)
        ):
            raise DomainError("csrf", "Обновите страницу для подтверждения запроса", 403)
    org = request.headers.get("X-Org-ID")
    if org and org != str(session.org_id):
        raise DomainError("org_changed", "Организация изменилась в другой вкладке", 409)
    return session


async def current_user(db: DB, request: Request) -> Actor:
    session = await resolve_session(db, request)
    actor = await get_actor(db, session.org_id, session.member_id)
    request.state.session_id = session.id
    request.state.actor = actor
    return actor


Current = Annotated[Actor, Depends(current_user, scope="function")]
