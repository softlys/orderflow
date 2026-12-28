from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor, get_actor
from app.core.config import settings
from app.core.errors import DomainError, conflict, forbidden
from app.core.events import audit
from app.core.mail import send_mail
from app.core.schemas import Data, fields
from app.core.security import digest, hash_password, random_token, verify_password
from app.db.base import utcnow
from app.db.models import (
    Customer,
    Invitation,
    LoginSession,
    Membership,
    Notification,
    Organization,
    User,
)
from app.modules.auth.schemas import Accept, Invite, Register
from app.modules.customers.schemas import normalize_phone

ORG_FIELDS = "id name currency timezone logo_url accent features reminder_minutes auto_assign delivery_fee max_rental_days"


async def register_organization(db: AsyncSession, data: Register) -> Actor:
    if not settings.registration_enabled or settings.demo:
        raise forbidden()
    if await db.scalar(select(User.id).where(User.email == data.email)):
        raise conflict("Этот адрес уже используется")
    user = User(email=data.email, name=data.name, password_hash=await hash_password(data.password))
    org = Organization(name=data.organization)
    db.add_all([org, user])
    await db.flush()
    member = Membership(org_id=org.id, user_id=user.id, role="owner")
    db.add(member)
    await db.flush()
    actor = await get_actor(db, org.id, member.id)
    await audit(db, actor, "organization.created", "organization", org.id)
    return actor


async def profile(db: AsyncSession, actor: Actor) -> Data:
    user = await db.get_one(User, actor.user_id)
    orgs = (
        await db.execute(
            select(Organization.id, Organization.name, Membership.role)
            .join(Membership, Membership.org_id == Organization.id)
            .where(Membership.user_id == user.id, Membership.active)
            .order_by(Membership.created_at)
        )
    ).mappings()
    unread = await db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(
            Notification.org_id == actor.org_id,
            Notification.member_id == actor.member_id,
            Notification.visible,
            Notification.read.is_(False),
        )
    )
    from app.core.access import GRANTS

    return dict(
        **fields(user, "id name email avatar_url"),
        org_id=actor.org_id,
        member_id=actor.member_id,
        telegram_id=actor.telegram_id,
        customer_id=actor.customer_id,
        role=actor.role,
        organization=fields(actor.org, ORG_FIELDS),
        organizations=[dict(r) for r in orgs],
        demo=settings.demo,
        unread=unread,
        permissions=sorted(p for p in GRANTS[actor.role] if actor.can(p)),
    )


async def issue_token(
    db: AsyncSession, actor: Actor, kind: str, email: str, role: str, minutes: int
) -> tuple[Invitation, str]:
    token = random_token()
    await db.execute(
        update(Invitation)
        .where(
            Invitation.org_id == actor.org_id,
            Invitation.kind == kind,
            Invitation.email == email,
            Invitation.used.is_(False),
        )
        .values(used=True)
    )
    entry = Invitation(
        org_id=actor.org_id,
        member_id=actor.member_id,
        kind=kind,
        email=email,
        role=role,
        token_hash=digest(token),
        expires_at=utcnow() + timedelta(minutes=minutes),
    )
    db.add(entry)
    await db.flush()
    return entry, token


async def consume(db: AsyncSession, kind: str, token: str) -> Invitation:
    entry = await db.scalar(
        select(Invitation)
        .where(
            Invitation.kind == kind,
            Invitation.token_hash == digest(token),
            Invitation.expires_at > utcnow(),
            Invitation.used.is_(False),
        )
        .with_for_update()
    )
    if not entry:
        raise DomainError("invalid_token", "Ссылка неверна или срок её действия истёк", 400)
    entry.used = True
    return entry


async def invite(db: AsyncSession, actor: Actor, data: Invite) -> None:
    actor.require("team")
    if data.role == "administrator" and actor.role != "owner":
        raise forbidden()
    if await db.scalar(
        select(Membership.id)
        .join(User)
        .where(Membership.org_id == actor.org_id, User.email == data.email)
    ):
        raise conflict("Пользователь уже состоит в организации")
    entry, token = await issue_token(db, actor, "invite", data.email, data.role, 48 * 60)
    await send_mail(
        data.email,
        "Приглашение в OrderFlow",
        f"{actor.org.name} приглашает вас присоединиться. Ссылка действует 48 часов.\n{settings.app_url}/invite?token={token}",
    )
    await audit(db, actor, "user.invited", "invitation", entry.id, {"role": data.role})


async def accept(db: AsyncSession, data: Accept) -> Actor:
    entry = await consume(db, "invite", data.token)
    if not entry.member_id:
        raise forbidden()
    creator = await get_actor(db, entry.org_id, entry.member_id)
    creator.require("team")
    if entry.role == "owner" or (entry.role == "administrator" and creator.role != "owner"):
        raise forbidden()
    user = await db.scalar(select(User).where(User.email == entry.email).with_for_update())
    if user:
        if not user.active or not await verify_password(user.password_hash, data.password):
            raise DomainError("credentials", "Укажите действующий пароль учётной записи", 401)
    else:
        user = User(
            email=entry.email,
            name=data.name.strip(),
            password_hash=await hash_password(data.password),
        )
        db.add(user)
        await db.flush()
    member = Membership(org_id=entry.org_id, user_id=user.id, role=entry.role)
    if entry.role == "customer":
        # A mailbox alone does not grant access to existing (possibly ambiguous) records.
        customer = Customer(
            name=user.name, email=user.email, org_id=entry.org_id, source="invitation"
        )
        db.add(customer)
        await db.flush()
        member.customer_id = customer.id
    db.add(member)
    await db.flush()
    actor = await get_actor(db, entry.org_id, member.id)
    await audit(db, actor, "invitation.accepted", "membership", member.id)
    return actor


async def revoke_sessions(db: AsyncSession, user_id: UUID) -> None:
    member_ids = select(Membership.id).where(Membership.user_id == user_id)
    await db.execute(
        update(LoginSession).where(LoginSession.member_id.in_(member_ids)).values(revoked=True)
    )
    await db.execute(
        update(Invitation)
        .where(Invitation.member_id.in_(member_ids), Invitation.kind.in_(["reset", "telegram"]))
        .values(used=True)
    )


async def link_telegram(db: AsyncSession, token: str, org_id: UUID, telegram_id: int) -> Actor:
    entry = await consume(db, "telegram", token)
    if entry.org_id != org_id or not entry.member_id:
        raise forbidden()
    member = await db.scalar(
        select(Membership)
        .where(Membership.id == entry.member_id, Membership.org_id == org_id, Membership.active)
        .with_for_update()
    )
    if not member or member.role != entry.role:
        raise forbidden()
    if await db.scalar(
        select(Membership.id).where(
            Membership.org_id == org_id,
            Membership.telegram_id == telegram_id,
            Membership.id != member.id,
        )
    ):
        raise conflict("Этот аккаунт Telegram уже привязан")
    member.telegram_id = telegram_id
    if member.customer_id:
        await db.execute(
            update(Customer)
            .where(Customer.id == member.customer_id, Customer.org_id == org_id)
            .values(telegram_id=telegram_id)
        )
    await db.flush()
    actor = await get_actor(db, org_id, member.id)
    await audit(db, actor, "telegram.linked", "membership", member.id)
    return actor


async def register_telegram(
    db: AsyncSession, org_id: UUID, telegram_id: int, name: str, phone: str, username: str | None
) -> Actor:
    org = await db.get(Organization, org_id)
    if not org or not org.features.get("telegram"):
        raise forbidden()
    if await db.scalar(
        select(Membership.id).where(
            Membership.org_id == org_id, Membership.telegram_id == telegram_id
        )
    ):
        raise conflict("Этот Telegram уже зарегистрирован")
    try:
        normalized = normalize_phone(phone)
    except ValueError as exc:
        raise DomainError("invalid_phone", "Проверьте номер телефона", 422) from exc
    if not name.strip():
        raise DomainError("invalid_name", "Укажите имя", 422)
    # Never attach to a matching phone without human review.
    user = User(name=name.strip()[:150], email=f"telegram-{uuid4().hex}@users.invalid")
    customer = Customer(
        org_id=org_id,
        name=user.name,
        phone=normalized,
        telegram_id=telegram_id,
        telegram_username=(username or "")[:100],
        source="telegram",
    )
    db.add_all([user, customer])
    await db.flush()
    member = Membership(
        org_id=org_id,
        user_id=user.id,
        customer_id=customer.id,
        role="customer",
        telegram_id=telegram_id,
    )
    db.add(member)
    await db.flush()
    actor = await get_actor(db, org_id, member.id)
    await audit(db, actor, "customer.registered", "customer", customer.id)
    return actor
