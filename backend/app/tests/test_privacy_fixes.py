"""Login lockout, rate-limit expiry, per-user chat delete, challenge creator, Nearby privacy."""
import uuid

import pytest
from httpx import AsyncClient

from app.core import rate_limit
from app.tests.test_security import _register_and_login

pytestmark = pytest.mark.asyncio


async def _login(client: AsyncClient, username: str, password: str, ip: str = "1.1.1.1"):
    return await client.post(
        "/api/auth/login",
        json={"username_or_email": username, "password": password},
        headers={"X-Test-Client": ip},
    )


# ── Login lockout ─────────────────────────────────────────────────────────────

async def test_failed_logins_from_one_address_are_limited(client: AsyncClient):
    payload, _ = await _register_and_login(client, "lk")
    codes = [(await _login(client, payload["username"], "wrong-password")).status_code for _ in range(12)]
    assert codes[:10] == [401] * 10
    assert codes[10:] == [429, 429]


async def test_owner_can_still_log_in_from_another_address(client: AsyncClient, monkeypatch):
    payload, _ = await _register_and_login(client, "lk2")
    address = {"ip": "6.6.6.6"}
    monkeypatch.setattr("app.routes.auth.client_ip", lambda request: address["ip"])
    for _ in range(12):
        await _login(client, payload["username"], "wrong-password")
    assert (await _login(client, payload["username"], "wrong-password")).status_code == 429

    address["ip"] = "7.7.7.7"
    res = await _login(client, payload["username"], payload["password"])
    assert res.status_code == 200


async def test_successful_login_resets_the_failure_count(client: AsyncClient):
    payload, _ = await _register_and_login(client, "lk3")
    for _ in range(9):
        await _login(client, payload["username"], "wrong-password")
    assert (await _login(client, payload["username"], payload["password"])).status_code == 200
    for _ in range(9):
        assert (await _login(client, payload["username"], "wrong-password")).status_code == 401


# ── Rate-limit expiry ─────────────────────────────────────────────────────────

class _FakeRedis:
    """Just enough of redis.asyncio for the limiter, run the Lua logic in Python."""

    def __init__(self):
        self.values: dict[str, int] = {}
        self.ttl: dict[str, int] = {}

    async def eval(self, script, numkeys, key, window):
        self.values[key] = self.values.get(key, 0) + 1
        if self.values[key] == 1 or key not in self.ttl:
            self.ttl[key] = int(window)
        return self.values[key]

    async def get(self, key):
        return self.values.get(key)

    async def delete(self, key):
        self.values.pop(key, None)
        self.ttl.pop(key, None)


async def test_redis_keys_always_get_an_expiry(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr("app.services.presence.redis_client", fake)
    fake.values["ratelimit:k"] = 5  # a key that lost its TTL earlier
    assert await rate_limit.increment("k", 60) == 6
    assert fake.ttl["ratelimit:k"] == 60
    assert "redis.call('EXPIRE'" in rate_limit._INCR_WITH_EXPIRY


# ── Per-user chat delete ──────────────────────────────────────────────────────

async def _user_id(client: AsyncClient, headers: dict) -> int:
    return (await client.get("/api/users/me", headers=headers)).json()["id"]


async def test_deleting_a_chat_only_removes_it_for_me(client: AsyncClient):
    _, h1 = await _register_and_login(client, "ca")
    _, h2 = await _register_and_login(client, "cb")
    uid2 = await _user_id(client, h2)

    thread = (await client.post(f"/api/chats/threads?recipient_id={uid2}", headers=h1)).json()
    tid = thread["id"]
    await client.post(f"/api/chats/threads/{tid}/messages", json={"content": "hello"}, headers=h1)

    res = await client.delete(f"/api/chats/threads/{tid}", headers=h1)
    assert res.status_code == 200 and res.json()["removed_for_everyone"] is False

    # Gone for me, still there for the other person.
    assert all(t["id"] != tid for t in (await client.get("/api/chats/threads", headers=h1)).json())
    theirs = (await client.get(f"/api/chats/threads/{tid}/messages", headers=h2)).json()
    assert [m["content"] for m in theirs] == ["hello"]

    # They reply: the chat comes back for me, without the old messages.
    await client.post(f"/api/chats/threads/{tid}/messages", json={"content": "you there?"}, headers=h2)
    mine = (await client.get("/api/chats/threads", headers=h1)).json()
    entry = next(t for t in mine if t["id"] == tid)
    assert entry["last_message"]["content"] == "you there?"
    assert entry["unread_count"] == 1
    msgs = (await client.get(f"/api/chats/threads/{tid}/messages", headers=h1)).json()
    assert [m["content"] for m in msgs] == ["you there?"]


async def test_chat_is_removed_once_both_people_delete_it(client: AsyncClient):
    _, h1 = await _register_and_login(client, "cc")
    _, h2 = await _register_and_login(client, "cd")
    uid2 = await _user_id(client, h2)
    tid = (await client.post(f"/api/chats/threads?recipient_id={uid2}", headers=h1)).json()["id"]

    assert (await client.delete(f"/api/chats/threads/{tid}", headers=h1)).json()["removed_for_everyone"] is False
    assert (await client.delete(f"/api/chats/threads/{tid}", headers=h2)).json()["removed_for_everyone"] is True
    res = await client.get(f"/api/chats/threads/{tid}/messages", headers=h2)
    assert res.status_code == 403


async def test_reopening_a_deleted_chat_shows_it_again_empty(client: AsyncClient):
    _, h1 = await _register_and_login(client, "ce")
    _, h2 = await _register_and_login(client, "cf")
    uid2 = await _user_id(client, h2)
    tid = (await client.post(f"/api/chats/threads?recipient_id={uid2}", headers=h1)).json()["id"]
    await client.post(f"/api/chats/threads/{tid}/messages", json={"content": "old"}, headers=h1)
    await client.delete(f"/api/chats/threads/{tid}", headers=h1)

    again = (await client.post(f"/api/chats/threads?recipient_id={uid2}", headers=h1)).json()
    assert again["id"] == tid
    assert any(t["id"] == tid for t in (await client.get("/api/chats/threads", headers=h1)).json())
    assert (await client.get(f"/api/chats/threads/{tid}/messages", headers=h1)).json() == []


# ── Challenge creator ─────────────────────────────────────────────────────────

def _challenge(title: str) -> dict:
    return {"title": title, "description": "Ten pushups every single day.", "total_days": 14, "xp_reward": 100}


async def test_challenge_records_creator_and_only_creator_can_delete(client: AsyncClient):
    _, h1 = await _register_and_login(client, "ch1")
    _, h2 = await _register_and_login(client, "ch2")
    uid1 = await _user_id(client, h1)

    created = (await client.post("/api/challenges", json=_challenge(f"Pushups {uuid.uuid4().hex[:6]}"), headers=h1)).json()
    assert created["creator_id"] == uid1

    assert (await client.delete(f"/api/challenges/{created['id']}", headers=h2)).status_code == 403
    assert (await client.delete(f"/api/challenges/{created['id']}", headers=h1)).status_code == 200


async def test_challenge_cannot_be_deleted_after_others_join(client: AsyncClient):
    _, h1 = await _register_and_login(client, "ch3")
    _, h2 = await _register_and_login(client, "ch4")
    created = (await client.post("/api/challenges", json=_challenge(f"Squats {uuid.uuid4().hex[:6]}"), headers=h1)).json()
    assert (await client.post(f"/api/challenges/{created['id']}/join", headers=h2)).status_code == 200
    assert (await client.delete(f"/api/challenges/{created['id']}", headers=h1)).status_code == 400


async def test_builtin_challenges_cannot_be_deleted(client: AsyncClient, db):
    from app.models.challenge import Challenge
    builtin = Challenge(title=f"Official {uuid.uuid4().hex[:6]}", description="Built in.", is_global=True)
    db.add(builtin)
    await db.commit()
    _, h1 = await _register_and_login(client, "ch5")
    assert (await client.delete(f"/api/challenges/{builtin.id}", headers=h1)).status_code == 403


# ── Nearby ────────────────────────────────────────────────────────────────────

async def _place(client, headers, lat, lon, visible=True):
    return await client.patch(
        "/api/users/me/profile",
        json={"location_lat": lat, "location_lon": lon, "settings": {"nearby_visible": visible}},
        headers=headers,
    )


async def test_nearby_is_opt_in_and_reciprocal(client: AsyncClient):
    _, h1 = await _register_and_login(client, "nb1")
    _, h2 = await _register_and_login(client, "nb2")
    uid2 = await _user_id(client, h2)

    # Saving a location without opting in keeps nothing.
    res = await _place(client, h1, 40.0, -3.0, visible=False)
    assert res.json()["location_lat"] is None

    await _place(client, h2, 40.001, -3.001)
    # Not opted in: can't search.
    assert (await client.get("/api/users/nearby", headers=h1)).json() == []

    await _place(client, h1, 40.0, -3.0)
    found = (await client.get("/api/users/nearby", headers=h1)).json()
    assert [u["id"] for u in found] == [uid2]
    for private in ("location_lat", "location_lon", "email", "settings"):
        assert private not in found[0]

    # Turning it off deletes the location and hides them.
    off = await client.patch("/api/users/me/profile", json={"settings": {"nearby_visible": False}}, headers=h2)
    assert off.json()["location_lat"] is None
    assert (await client.get("/api/users/nearby", headers=h1)).json() == []


async def test_nearby_shows_ranges_and_caps_radius(client: AsyncClient):
    _, h1 = await _register_and_login(client, "nb3")
    _, h2 = await _register_and_login(client, "nb4")
    await _place(client, h1, 10.0, 20.0)
    await _place(client, h2, 10.03, 20.0)  # about 3 km away

    found = (await client.get("/api/users/nearby?max_distance_km=10", headers=h1)).json()
    assert found and found[0]["distance_label"] == "1-5 km" and found[0]["distance_km"] == 5
    assert (await client.get("/api/users/nearby?max_distance_km=51", headers=h1)).status_code == 422


async def test_nearby_snapping_hides_small_moves(client: AsyncClient):
    """Probing from many spoofed spots inside one cell never changes what is shown."""
    _, h1 = await _register_and_login(client, "nb5")
    _, h2 = await _register_and_login(client, "nb6")
    await _place(client, h2, 30.0, 30.0)
    labels = set()
    for dlat in (0.0, 0.002, 0.004):
        await _place(client, h1, 30.0 + dlat, 30.0)
        labels.add(tuple(u["distance_label"] for u in (await client.get("/api/users/nearby", headers=h1)).json()))
    assert labels == {("<1 km",)}


async def test_location_requires_both_coordinates(client: AsyncClient):
    _, h1 = await _register_and_login(client, "nb7")
    res = await client.patch("/api/users/me/profile", json={"location_lat": 10.0}, headers=h1)
    assert res.status_code == 400


async def test_location_updates_are_rate_limited(client: AsyncClient):
    _, h1 = await _register_and_login(client, "nb8")
    codes = [(await _place(client, h1, 10.0 + i * 0.01, 20.0)).status_code for i in range(11)]
    assert codes[:10] == [200] * 10 and codes[10] == 429
