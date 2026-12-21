"""Security fixes from the 2026-12-21 backend review."""
import uuid

import pytest
from httpx import AsyncClient
from starlette.requests import Request

from app.core import rate_limit
from app.core.body_limit import UPLOAD_BODY_LIMIT
from app.models.user import User
from app.routes import auth as auth_routes

PASSWORD = "correct-horse-battery"


async def _user(client: AsyncClient, prefix: str = "r3") -> tuple[dict, dict]:
    name = f"{prefix}{uuid.uuid4().hex[:8]}"
    payload = {"email": f"{name}@example.org", "username": name, "full_name": "Round Three", "password": PASSWORD}
    res = await client.post("/api/auth/register", json=payload, headers={"X-Forwarded-For": f"10.1.{uuid.uuid4().int % 250}.1"})
    assert res.status_code == 201, res.text
    me = res.json()
    res = await client.post("/api/auth/login", json={"username_or_email": name, "password": PASSWORD})
    assert res.status_code == 200, res.text
    return {**payload, "id": me["id"]}, {"Authorization": f"Bearer {res.json()['access_token']}"}


def _request(headers: dict, client_host: str = "203.0.113.9") -> Request:
    raw = [(k.lower().encode(), v.encode()) for k, v in headers.items()]
    return Request({"type": "http", "headers": raw, "client": (client_host, 1234)})


# ── Client address for rate limits ────────────────────────────────────────────

def test_client_ip_ignores_entries_the_client_wrote():
    # A client sends its own X-Forwarded-For; the proxy appends the real address.
    assert rate_limit.client_ip(_request({"X-Forwarded-For": "1.1.1.1, 2.2.2.2, 198.51.100.7"})) == "198.51.100.7"
    assert rate_limit.client_ip(_request({"X-Forwarded-For": "198.51.100.7"})) == "198.51.100.7"
    assert rate_limit.client_ip(_request({})) == "203.0.113.9"


def test_client_ip_respects_proxy_hops(monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "TRUSTED_PROXY_HOPS", 2)
    assert rate_limit.client_ip(_request({"X-Forwarded-For": "1.1.1.1, 198.51.100.7, 10.0.0.2"})) == "198.51.100.7"
    monkeypatch.setattr(settings, "TRUSTED_PROXY_HOPS", 0)
    assert rate_limit.client_ip(_request({"X-Forwarded-For": "1.1.1.1"})) == "203.0.113.9"


@pytest.mark.asyncio
async def test_register_limit_cannot_be_dodged_with_fake_forwarded_header(client: AsyncClient):
    codes = []
    for i in range(12):
        name = f"xff{uuid.uuid4().hex[:8]}"
        res = await client.post(
            "/api/auth/register",
            json={"email": f"{name}@example.org", "username": name, "full_name": "X", "password": PASSWORD},
            headers={"X-Forwarded-For": f"192.0.2.{i}, 198.51.100.50"},
        )
        codes.append(res.status_code)
    assert codes[:10] == [201] * 10
    assert 429 in codes[10:]


# ── Upload body limits ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_upload_without_token_is_refused_before_the_body_is_read(client: AsyncClient):
    res = await client.post("/api/posts/attach-media", files={"file": ("a.png", b"\x89PNG\r\n\x1a\n" + b"0" * 100)})
    assert res.status_code == 401
    res = await client.post("/api/food-scanner", files={"image": ("a.png", b"x")},
                            headers={"Authorization": "Bearer not-a-token"})
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_oversized_upload_is_refused_by_declared_length(client: AsyncClient):
    _, headers = await _user(client, "big")
    res = await client.post(
        "/api/posts/attach-media",
        files={"file": ("a.png", b"\x89PNG\r\n\x1a\n" + b"0" * (UPLOAD_BODY_LIMIT + 10))},
        headers=headers,
    )
    assert res.status_code == 413


@pytest.mark.asyncio
async def test_oversized_upload_is_refused_while_streaming(client: AsyncClient):
    _, headers = await _user(client, "stream")
    boundary = "xyzboundary"

    async def body():
        yield (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.png\"\r\n"
               "Content-Type: image/png\r\n\r\n").encode() + b"\x89PNG\r\n\x1a\n"
        for _ in range(UPLOAD_BODY_LIMIT // (256 * 1024) + 2):
            yield b"0" * (256 * 1024)
        yield f"\r\n--{boundary}--\r\n".encode()

    res = await client.post(
        "/api/posts/attach-media",
        content=body(),
        headers={**headers, "Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    assert res.status_code == 413


@pytest.mark.asyncio
async def test_large_json_body_is_refused(client: AsyncClient):
    _, headers = await _user(client, "json")
    res = await client.post("/api/posts", content=b'{"content": "' + b"a" * (1024 * 1024 + 10) + b'"}',
                            headers={**headers, "Content-Type": "application/json"})
    assert res.status_code == 413


# ── Login lockout ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_strangers_cannot_lock_the_owner_out(client: AsyncClient, monkeypatch):
    monkeypatch.setattr(auth_routes, "LOGIN_FAILS_PER_ACCOUNT", 6)
    owner, _ = await _user(client, "lock")
    home = {"X-Forwarded-For": "198.51.100.10"}
    ok = await client.post("/api/auth/login", json={"username_or_email": owner["username"], "password": PASSWORD}, headers=home)
    assert ok.status_code == 200

    # Wrong passwords from many addresses, by username and by email (one account).
    for i in range(8):
        ident = owner["username"] if i % 2 else owner["email"]
        await client.post("/api/auth/login", json={"username_or_email": ident, "password": "wrong-password"},
                          headers={"X-Forwarded-For": f"192.0.2.{i + 1}"})

    # A new address is held back, but the owner's usual address still gets in.
    blocked = await client.post("/api/auth/login", json={"username_or_email": owner["username"], "password": PASSWORD},
                                headers={"X-Forwarded-For": "192.0.2.200"})
    assert blocked.status_code == 429
    ok = await client.post("/api/auth/login", json={"username_or_email": owner["email"], "password": PASSWORD}, headers=home)
    assert ok.status_code == 200


# ── Gym member lists ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_gym_members_only_visible_to_people_at_that_gym(client: AsyncClient):
    a, ha = await _user(client, "gyma")
    _, hb = await _user(client, "gymb")
    gym = await client.post("/api/gyms", json={"name": f"Quiet Gym {uuid.uuid4().hex[:6]}", "city": "Testville"}, headers=ha)
    gym_id = gym.json()["id"]
    assert (await client.put("/api/users/me/gym", json={"gym_id": gym_id}, headers=ha)).status_code == 200

    outsider = (await client.get(f"/api/gyms/{gym_id}", headers=hb)).json()
    assert outsider["members"] == []
    assert outsider["members_hidden"] is True
    assert outsider["member_count"] == 1

    insider = (await client.get(f"/api/gyms/{gym_id}", headers=ha)).json()
    assert a["id"] in {m["id"] for m in insider["members"]}
    assert insider["members_hidden"] is False


# ── Example athletes in chats ─────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_no_messages_into_a_thread_with_an_example_athlete(client: AsyncClient, db):
    _, ha = await _user(client, "cha")
    b, _ = await _user(client, "chb")
    thread = await client.post(f"/api/chats/threads?recipient_id={b['id']}", headers=ha)
    assert thread.status_code == 201, thread.text
    thread_id = thread.json()["id"]

    # The other person is later marked as an example profile.
    user_b = await db.get(User, b["id"])
    user_b.settings = {**(user_b.settings or {}), "demo": True}
    await db.commit()

    res = await client.post(f"/api/chats/threads/{thread_id}/messages", json={"content": "hi"}, headers=ha)
    assert res.status_code == 400
