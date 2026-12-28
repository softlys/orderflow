"""Tests run against a migrated disposable database, never a production or demo URL."""

from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import delete, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor, get_actor
from app.core.config import settings
from app.db.models import Membership, Organization, User
from app.db.session import Session
from app.main import app


def pytest_sessionstart(session: pytest.Session) -> None:
    if settings.app_env != "test" or not (make_url(settings.database_url).database or "").endswith(
        "_test"
    ):
        raise pytest.UsageError(
            "Set APP_ENV=test and DATABASE_URL to a disposable database ending _test"
        )


@pytest.fixture
async def db() -> AsyncIterator[AsyncSession]:
    async with Session() as session:
        try:
            yield session
        finally:
            await session.rollback()


@pytest.fixture
async def owner(db: AsyncSession) -> Actor:
    org = Organization(name="Rentora QA")
    user = User(name="Тест Владелец", email=f"owner-{uuid4().hex}@example.com")
    db.add_all([org, user])
    await db.flush()
    member = Membership(org_id=org.id, user_id=user.id, role="owner")
    db.add(member)
    await db.flush()
    return await get_actor(db, org.id, member.id)


def test_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=(str(uuid4()), 1234)),
        base_url="http://testserver",
    )


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    async with test_client() as c:
        yield c


async def register(c: httpx.AsyncClient) -> dict:
    body = dict(
        email=f"qa-{uuid4().hex}@example.com",
        password=uuid4().hex,
        name="Владелец",
        organization="Rentora test",
    )
    response = await c.post("/api/v1/auth/register", json=body)
    assert response.status_code == 201, response.text
    me = response.json()
    c.headers["X-CSRF-Token"] = c.cookies["of_csrf"]
    c.headers["X-Org-ID"] = me["org_id"]
    return {**me, "password": body["password"]}


async def cleanup(org_id: UUID) -> None:
    async with Session.begin() as s:
        users = list(await s.scalars(select(Membership.user_id).where(Membership.org_id == org_id)))
        await s.execute(delete(Organization).where(Organization.id == org_id))
        await s.execute(
            delete(User).where(User.id.in_(users), ~User.id.in_(select(Membership.user_id)))
        )


@pytest.fixture
async def auth(client: httpx.AsyncClient) -> AsyncIterator[httpx.AsyncClient]:
    me = await register(client)
    try:
        yield client
    finally:
        await cleanup(UUID(me["org_id"]))


@pytest.fixture
async def other() -> AsyncIterator[httpx.AsyncClient]:
    async with test_client() as c:
        me = await register(c)
        try:
            yield c
        finally:
            await cleanup(UUID(me["org_id"]))
