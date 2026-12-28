from datetime import timedelta
from uuid import UUID, uuid4

from fastapi import APIRouter, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import DB, Current, resolve_session
from app.core.access import Actor, get_actor
from app.core.config import settings
from app.core.errors import DomainError, forbidden, missing, unauthorized
from app.core.events import audit, enqueue
from app.core.schemas import Data, fields
from app.core.security import digest, hash_password, random_token, throttle, verify_password
from app.db.base import utcnow
from app.db.models import LoginAttempt, LoginSession, Membership, Organization, User
from app.db.session import Session
from app.modules.auth import schemas, service

router = APIRouter(tags=["Identity"])


def agent(request: Request) -> str:
    return request.headers.get("user-agent", "")[:256]


async def establish(db: AsyncSession, actor: Actor, request: Request, response: Response) -> Data:
    token, csrf = random_token(), random_token()
    lifetime = timedelta(hours=settings.session_hours)
    db.add(
        LoginSession(
            member_id=actor.member_id,
            org_id=actor.org_id,
            expires_at=utcnow() + lifetime,
            token_hash=digest(token),
            csrf_hash=digest(csrf),
            agent=agent(request),
        )
    )
    for key, value, private in (("of_session", token, True), ("of_csrf", csrf, False)):
        response.set_cookie(
            key,
            value,
            httponly=private,
            secure=settings.production,
            samesite="lax",
            max_age=int(lifetime.total_seconds()),
            path="/",
        )
    return await service.profile(db, actor)


@router.get("/auth/config")
async def config(db: DB, request: Request) -> Data:
    authenticated = False
    if request.cookies.get("of_session"):
        try:
            session = await resolve_session(db, request)
            await get_actor(db, session.org_id, session.member_id)
            authenticated = True
        except DomainError:
            authenticated = False
    return {
        "demo": settings.demo,
        "registration": settings.registration_enabled and not settings.demo,
        "authenticated": authenticated,
    }


@router.post("/auth/register", status_code=201)
async def register(data: schemas.Register, db: DB, request: Request, response: Response) -> Data:
    await throttle("signup", data.email, 5, 3600)
    actor = await service.register_organization(db, data)
    return await establish(db, actor, request, response)


@router.post("/auth/login")
async def login(data: schemas.Credentials, db: DB, request: Request, response: Response) -> Data:
    await throttle("login", data.email, 12, 300)
    user = await db.scalar(select(User).where(User.email == data.email))
    valid = await verify_password(user.password_hash if user else None, data.password)
    if not valid or not user or not user.active:
        if user:
            # Failed attempts need a separate commit even though the login rolls back.
            async with Session.begin() as audit_db:
                audit_db.add(LoginAttempt(user_id=user.id, success=False, agent=agent(request)))
        raise DomainError("credentials", "Неверный email или пароль", 401)
    member = await db.scalar(
        select(Membership)
        .where(Membership.user_id == user.id, Membership.active)
        .order_by(Membership.created_at, Membership.id)
    )
    if not member:
        raise forbidden()
    db.add(LoginAttempt(user_id=user.id, success=True, agent=agent(request)))
    return await establish(db, await get_actor(db, member.org_id, member.id), request, response)


@router.post("/auth/demo")
async def demo(data: schemas.DemoLogin, db: DB, request: Request, response: Response) -> Data:
    if not settings.demo:
        raise missing()
    member = await db.scalar(
        select(Membership)
        .join(User)
        .join(Organization, Organization.id == Membership.org_id)
        .where(
            Organization.demo,
            User.email == f"{data.role}@rentora.example.com",
            Membership.role == data.role,
        )
    )
    if not member:
        raise DomainError("demo_missing", "Запустите загрузку демоданных", 503)
    db.add(LoginAttempt(user_id=member.user_id, success=True, agent=agent(request)))
    return await establish(db, await get_actor(db, member.org_id, member.id), request, response)


@router.get("/auth/me")
async def me(db: DB, actor: Current) -> Data:
    return await service.profile(db, actor)


@router.patch("/users/me")
async def edit_profile(data: schemas.Profile, db: DB, actor: Current) -> Data:
    user = await db.get_one(User, actor.user_id, with_for_update=True)
    if data.name:
        user.name = data.name
    if "avatar_url" in data.model_fields_set:
        user.avatar_url = data.avatar_url
    await audit(db, actor, "profile.updated", "membership", actor.member_id)
    return await service.profile(db, actor)


@router.post("/auth/refresh")
async def refresh(db: DB, request: Request, response: Response) -> Data:
    current = await resolve_session(db, request, lock=True)
    current.revoked = True
    return await establish(
        db, await get_actor(db, current.org_id, current.member_id), request, response
    )


@router.post("/auth/switch")
async def switch(data: schemas.Switch, db: DB, request: Request, response: Response) -> Data:
    session = await resolve_session(db, request, lock=True)
    old = await get_actor(db, session.org_id, session.member_id)
    member = await db.scalar(
        select(Membership).where(
            Membership.org_id == data.org_id, Membership.user_id == old.user_id, Membership.active
        )
    )
    if not member:
        raise forbidden()
    session.revoked = True
    return await establish(db, await get_actor(db, data.org_id, member.id), request, response)


@router.post("/auth/logout")
async def logout(db: DB, request: Request, response: Response) -> Data:
    session = await resolve_session(db, request, lock=True)
    session.revoked = True
    for name in ("of_session", "of_csrf"):
        response.delete_cookie(name, path="/", secure=settings.production)
    return {"ok": True}


@router.get("/auth/sessions")
async def sessions(db: DB, actor: Current, request: Request) -> list[Data]:
    rows = await db.scalars(
        select(LoginSession)
        .where(
            LoginSession.member_id == actor.member_id,
            LoginSession.org_id == actor.org_id,
            LoginSession.revoked.is_(False),
            LoginSession.expires_at > utcnow(),
        )
        .order_by(LoginSession.created_at.desc())
    )
    return [
        dict(
            **fields(row, "id created_at expires_at agent"),
            current=row.id == request.state.session_id,
        )
        for row in rows
    ]


@router.delete("/auth/sessions/{session_id}")
async def revoke(session_id: UUID, db: DB, actor: Current) -> Data:
    row = await db.scalar(
        select(LoginSession)
        .where(
            LoginSession.member_id == actor.member_id,
            LoginSession.org_id == actor.org_id,
            LoginSession.id == session_id,
        )
        .with_for_update()
    )
    if not row:
        raise missing()
    row.revoked = True
    await audit(db, actor, "session.revoked", "session", row.id)
    return {"ok": True}


@router.get("/auth/logins")
async def logins(db: DB, actor: Current) -> list[Data]:
    rows = await db.scalars(
        select(LoginAttempt)
        .where(LoginAttempt.user_id == actor.user_id)
        .order_by(LoginAttempt.created_at.desc())
        .limit(50)
    )
    return [fields(row, "created_at success agent") for row in rows]


@router.post("/auth/change-password")
async def password(data: schemas.ChangePassword, db: DB, actor: Current) -> Data:
    if settings.demo:
        raise forbidden()
    await throttle("change", str(actor.user_id), 8, 300)
    user = await db.get_one(User, actor.user_id, with_for_update=True)
    if not await verify_password(user.password_hash, data.password):
        raise DomainError("credentials", "Текущий пароль неверен", 400)
    user.password_hash = await hash_password(data.new_password)
    await service.revoke_sessions(db, user.id)
    await audit(db, actor, "password.changed", "membership", actor.member_id)
    return {"ok": True}


@router.post("/auth/forgot", status_code=202)
async def forgot(data: schemas.Forgot, db: DB) -> Data:
    await throttle("forgot", data.email, 4, 900)
    if not settings.demo:
        member = await db.scalar(
            select(Membership)
            .join(User)
            .where(
                Membership.active,
                User.active,
                User.email == data.email,
                User.password_hash.is_not(None),
            )
            .order_by(Membership.created_at)
        )
        if member:
            await enqueue(
                db, member.org_id, "auth.reset", {"member_id": str(member.id)}, f"reset:{uuid4()}"
            )
    return {"ok": True}


@router.post("/auth/reset")
async def reset(data: schemas.Reset, db: DB) -> Data:
    if settings.demo:
        raise forbidden()
    entry = await service.consume(db, "reset", data.token)
    if not entry.member_id:
        raise unauthorized()
    actor = await get_actor(db, entry.org_id, entry.member_id)
    user = await db.get_one(User, actor.user_id, with_for_update=True)
    if user.email != entry.email:
        raise forbidden()
    user.password_hash = await hash_password(data.password)
    await service.revoke_sessions(db, user.id)
    await audit(db, actor, "password.reset", "membership", actor.member_id)
    return {"ok": True}


@router.post("/auth/invitations", status_code=201)
async def invite(data: schemas.Invite, db: DB, actor: Current) -> Data:
    await throttle("invite", str(actor.org_id), 50, 3600)
    await service.invite(db, actor, data)
    return {"ok": True}


@router.post("/auth/accept")
async def accept(data: schemas.Accept, db: DB, request: Request, response: Response) -> Data:
    await throttle("accept", data.token, 8, 900)
    return await establish(db, await service.accept(db, data), request, response)


@router.post("/auth/telegram-link")
async def telegram_link(db: DB, actor: Current) -> Data:
    actor.require("telegram")
    user = await db.get_one(User, actor.user_id)
    entry, token = await service.issue_token(db, actor, "telegram", user.email, actor.role, 10)
    await audit(db, actor, "telegram.invited", "membership", actor.member_id)
    return dict(token=token, expires_at=entry.expires_at)
