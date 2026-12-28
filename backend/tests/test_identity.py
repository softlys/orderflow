from uuid import UUID, uuid4

import pytest
from conftest import cleanup, register
from httpx import AsyncClient
from pydantic import ValidationError

from app.core.config import Settings
from app.core.errors import DomainError
from app.core.security import throttle
from app.modules.auth import service

AUTH = "/api/v1/auth/"


async def test_authentication_rotation_csrf_and_sessions(client: AsyncClient) -> None:
    assert (await client.get(AUTH + "me")).status_code == 401
    me = await register(client)
    try:
        assert me["role"] == "owner"
        assert (await client.get(AUTH + "config")).json()["authenticated"]
        assert (
            await client.post(AUTH + "logout", headers={"X-CSRF-Token": "wrong"})
        ).status_code == 403
        assert (await client.get(AUTH + "me", headers={"X-Org-ID": str(uuid4())})).json()["error"][
            "code"
        ] == "org_changed"
        previous = client.cookies["of_session"]
        assert (await client.post(AUTH + "refresh")).status_code == 200
        assert previous != client.cookies["of_session"]
        client.headers["X-CSRF-Token"] = client.cookies["of_csrf"]
        assert (
            await client.get(AUTH + "me", headers={"Cookie": f"of_session={previous}"})
        ).status_code == 401
        assert (await client.post(AUTH + "logout")).is_success
        assert (await client.get(AUTH + "me")).status_code == 401
        data = {"email": me["email"], "password": me["password"]}
        assert (
            await client.post(AUTH + "login", json={**data, "password": "wrong"})
        ).status_code == 401
        assert (await client.post(AUTH + "login", json=data)).is_success
        client.headers["X-CSRF-Token"] = client.cookies["of_csrf"]
        assert [x["success"] for x in (await client.get(AUTH + "logins")).json()] == [True, False]
        sessions = (await client.get(AUTH + "sessions")).json()
        assert len(sessions) == 1 and sessions[0]["current"]
        assert (await client.delete(AUTH + "sessions/" + sessions[0]["id"])).is_success
        assert (await client.get(AUTH + "me")).status_code == 401
    finally:
        await cleanup(UUID(me["org_id"]))


async def test_invite_once_and_profile(
    auth: AsyncClient, other: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    messages = []

    async def mail(email: str, subject: str, body: str) -> None:
        messages.append(body)

    monkeypatch.setattr(service, "send_mail", mail)
    user = (await other.get(AUTH + "me")).json()
    assert (await auth.post(AUTH + "switch", json={"org_id": user["org_id"]})).status_code == 403
    invitation = {"role": "employee", "email": f"test-{uuid4().hex}@example.com"}
    assert (await auth.post(AUTH + "invitations", json=invitation)).status_code == 201
    token = messages[0].split("token=")[1]
    accept = {"name": "Test", "password": uuid4().hex, "token": token}
    assert (await other.post(AUTH + "accept", json=accept)).json()["role"] == "employee"
    assert (await other.post(AUTH + "accept", json=accept)).status_code == 400
    other.headers["X-CSRF-Token"] = other.cookies["of_csrf"]
    other.headers["X-Org-ID"] = auth.headers["X-Org-ID"]
    assert (await other.post(AUTH + "invitations", json=invitation)).status_code == 403
    response = await other.patch("/api/v1/users/me", json={"name": "Member"})
    assert response.json()["name"] == "Member"


async def test_health_and_guardrails(client: AsyncClient) -> None:
    assert (await client.get("/health/ready")).json()["redis"] == "ok"
    assert "orderflow_http_requests" in (await client.get("/metrics")).text
    response = await client.post(AUTH + "login", json={"email": "bad", "password": "do-not-echo"})
    assert response.status_code == 422 and "do-not-echo" not in response.text
    assert response.headers["x-request-id"] == response.json()["request_id"]
    assert (
        await client.post(AUTH + "login", json={}, headers={"Origin": "https://evil.example"})
    ).status_code == 403
    assert (await client.post(AUTH + "register", content="{}")).status_code == 415
    assert (await client.post(AUTH + "demo", json={"role": "owner"})).status_code == 404
    nonce = uuid4().hex
    await throttle("qa", nonce, 1)
    with pytest.raises(DomainError, match="Слишком много"):
        await throttle("qa", nonce, 1)


def test_no_unsafe_production_or_demo() -> None:
    with pytest.raises(ValidationError):
        Settings(app_env="production")
    with pytest.raises(ValidationError):
        Settings(app_env="demo")
    with pytest.raises(ValidationError):
        Settings(
            app_env="demo",
            database_url="postgresql+asyncpg://localhost/x_demo",
            ai_provider="openai",
        )
