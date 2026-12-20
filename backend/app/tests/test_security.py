"""Regression tests for the December 2026 security fixes."""
import io
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from httpx import AsyncClient

from app.core.config import Settings, settings


PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


async def _register_and_login(client: AsyncClient, prefix: str = "sec") -> tuple[dict, dict]:
    name = f"{prefix}{uuid.uuid4().hex[:8]}"
    payload = {
        "email": f"{name}@example.com",
        "username": name,
        "full_name": "Security Tester",
        "password": "correct-horse-battery",
    }
    res = await client.post("/api/auth/register", json=payload)
    assert res.status_code == 201, res.text
    res = await client.post(
        "/api/auth/login",
        json={"username_or_email": name, "password": payload["password"]},
    )
    assert res.status_code == 200, res.text
    return payload, {"Authorization": f"Bearer {res.json()['access_token']}"}


# ── Configuration ─────────────────────────────────────────────────────────────

def test_production_refuses_placeholder_jwt_secret():
    for bad in ["", "super_secret_development_key", "short"]:
        with pytest.raises(ValueError):
            Settings(ENVIRONMENT="production", JWT_SECRET_KEY=bad, _env_file=None)


def test_production_refuses_wildcard_cors():
    with pytest.raises(ValueError):
        Settings(ENVIRONMENT="production", JWT_SECRET_KEY="x" * 40, CORS_ORIGINS="*", _env_file=None)


def test_development_replaces_missing_secret_with_random_one():
    s = Settings(ENVIRONMENT="development", JWT_SECRET_KEY="", _env_file=None)
    assert len(s.JWT_SECRET_KEY) >= 32
    assert s.JWT_SECRET_KEY != "super_secret_development_key"


_PROD_DB = "postgresql://user:pass@db.example.com:5432/app"


def test_debug_and_sql_echo_default_off():
    s = Settings(
        ENVIRONMENT="production", JWT_SECRET_KEY="x" * 40,
        CORS_ORIGINS="https://app.example.com", DATABASE_URL=_PROD_DB, _env_file=None,
    )
    assert s.DEBUG is False
    assert s.DB_ECHO is False


def test_production_requires_cors_origins(monkeypatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        Settings(ENVIRONMENT="production", JWT_SECRET_KEY="x" * 40, DATABASE_URL=_PROD_DB, _env_file=None)


def test_production_requires_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValueError, match="DATABASE_URL"):
        Settings(
            ENVIRONMENT="production", JWT_SECRET_KEY="x" * 40,
            CORS_ORIGINS="https://app.example.com", _env_file=None,
        )


@pytest.mark.asyncio
async def test_production_starts_without_redis(monkeypatch):
    from app.services import presence
    monkeypatch.setattr(presence.settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(presence.settings, "REDIS_URL", None)
    monkeypatch.setattr(presence, "redis_client", None)
    await presence.init_redis()  # must not raise
    assert presence.redis_client is None


# ── Registration and login ────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_username_cannot_look_like_an_email(client: AsyncClient):
    res = await client.post("/api/auth/register", json={
        "email": "someone@example.com",
        "username": "victim@example.com",
        "full_name": "Squatter",
        "password": "correct-horse-battery",
    })
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_short_password_rejected(client: AsyncClient):
    res = await client.post("/api/auth/register", json={
        "email": f"{uuid.uuid4().hex[:8]}@example.com",
        "username": f"pw{uuid.uuid4().hex[:8]}",
        "full_name": "Short Pw",
        "password": "1234567",
    })
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_login_is_rate_limited_per_account(client: AsyncClient):
    payload, _ = await _register_and_login(client, "rl")
    codes = []
    for _ in range(12):
        res = await client.post(
            "/api/auth/login",
            json={"username_or_email": payload["username"], "password": "wrong-password"},
        )
        codes.append(res.status_code)
    assert 429 in codes


@pytest.mark.asyncio
async def test_duplicate_register_message_does_not_reveal_which_field(client: AsyncClient):
    payload, _ = await _register_and_login(client, "dup")
    res = await client.post("/api/auth/register", json={**payload, "username": f"other{uuid.uuid4().hex[:6]}"})
    assert res.status_code == 400
    assert "email" in res.json()["error"]["message"] and "username" in res.json()["error"]["message"]


# ── Google sign-in ────────────────────────────────────────────────────────────

def _google_response(**overrides):
    info = {
        "aud": "mock_client_id",
        "iss": "https://accounts.google.com",
        "sub": "google-sub-1",
        "email_verified": "true",
        "email": "g@example.com",
        "name": "G User",
    }
    info.update(overrides)
    res = MagicMock()
    res.status_code = 200
    res.json.return_value = info
    return res


@pytest.mark.asyncio
async def test_google_requires_configured_client_id(client: AsyncClient):
    original = settings.GOOGLE_CLIENT_ID
    settings.GOOGLE_CLIENT_ID = ""
    try:
        with patch("httpx.AsyncClient.get", return_value=_google_response()):
            res = await client.post("/api/auth/google", json={"credential": "x" * 20})
        assert res.status_code == 400
    finally:
        settings.GOOGLE_CLIENT_ID = original


@pytest.mark.parametrize("overrides", [
    {"aud": "someone-elses-app"},
    {"email_verified": "false"},
    {"iss": "https://evil.example.com"},
])
@pytest.mark.asyncio
async def test_google_rejects_bad_tokens(client: AsyncClient, overrides):
    original = settings.GOOGLE_CLIENT_ID
    settings.GOOGLE_CLIENT_ID = "mock_client_id"
    try:
        with patch("httpx.AsyncClient.get", return_value=_google_response(**overrides)):
            res = await client.post("/api/auth/google", json={"credential": "x" * 20})
        assert res.status_code == 401
    finally:
        settings.GOOGLE_CLIENT_ID = original


@pytest.mark.asyncio
async def test_google_link_locks_out_preregistered_password(client: AsyncClient):
    """Someone registered the victim's email first; the victim's Google sign-in must evict them."""
    payload, attacker_headers = await _register_and_login(client, "pre")
    original = settings.GOOGLE_CLIENT_ID
    settings.GOOGLE_CLIENT_ID = "mock_client_id"
    try:
        resp = _google_response(email=payload["email"], sub=f"sub-{uuid.uuid4().hex}")
        with patch("httpx.AsyncClient.get", return_value=resp):
            res = await client.post("/api/auth/google", json={"credential": "x" * 20})
        assert res.status_code == 200
        victim_headers = {"Authorization": f"Bearer {res.json()['access_token']}"}
    finally:
        settings.GOOGLE_CLIENT_ID = original

    # The pre-registered password and the earlier session no longer work
    res = await client.post(
        "/api/auth/login",
        json={"username_or_email": payload["username"], "password": payload["password"]},
    )
    assert res.status_code == 401
    assert (await client.get("/api/users/me", headers=attacker_headers)).status_code == 401
    assert (await client.get("/api/users/me", headers=victim_headers)).status_code == 200


# ── Profile, leaderboard and nearby ───────────────────────────────────────────

@pytest.mark.asyncio
async def test_profile_cannot_write_server_owned_settings(client: AsyncClient):
    _, headers = await _register_and_login(client, "set")
    res = await client.patch(
        "/api/users/me/profile",
        json={"settings": {"google_sub": "attacker"}},
        headers=headers,
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_profile_rejects_out_of_range_location(client: AsyncClient):
    _, headers = await _register_and_login(client, "loc")
    res = await client.patch("/api/users/me/profile", json={"location_lat": 999}, headers=headers)
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_leaderboard_hides_private_fields(client: AsyncClient):
    _, headers = await _register_and_login(client, "lb")
    res = await client.get("/api/users/leaderboard", headers=headers)
    assert res.status_code == 200
    for entry in res.json():
        for private in ("email", "location_lat", "location_lon", "settings", "last_checkin"):
            assert private not in entry
        assert "xp" in entry


@pytest.mark.asyncio
async def test_nearby_radius_is_capped(client: AsyncClient):
    _, headers = await _register_and_login(client, "nb")
    res = await client.get("/api/users/nearby?max_distance_km=20000", headers=headers)
    assert res.status_code == 422


# ── Uploads ───────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_upload_requires_login(client: AsyncClient):
    files = {"file": ("a.png", io.BytesIO(PNG_BYTES), "image/png")}
    res = await client.post("/api/posts/attach-media", files=files)
    assert res.status_code in (401, 403)


@pytest.mark.asyncio
async def test_upload_checks_real_file_type(client: AsyncClient):
    _, headers = await _register_and_login(client, "up")
    files = {"file": ("evil.png", io.BytesIO(b"<html><script>alert(1)</script>"), "image/png")}
    res = await client.post("/api/posts/attach-media", files=files, headers=headers)
    assert res.status_code == 400


@pytest.mark.asyncio
async def test_upload_size_is_capped(client: AsyncClient):
    _, headers = await _register_and_login(client, "big")
    big = PNG_BYTES + b"\x00" * (5 * 1024 * 1024 + 1)
    files = {"file": ("big.png", io.BytesIO(big), "image/png")}
    res = await client.post("/api/posts/attach-media", files=files, headers=headers)
    assert res.status_code == 413


@pytest.mark.asyncio
async def test_upload_accepts_png(client: AsyncClient, tmp_path):
    _, headers = await _register_and_login(client, "ok")
    original = settings.STATIC_DIR
    settings.STATIC_DIR = str(tmp_path)
    try:
        files = {"file": ("x.png", io.BytesIO(PNG_BYTES), "image/png")}
        res = await client.post("/api/posts/attach-media", files=files, headers=headers)
    finally:
        settings.STATIC_DIR = original
    assert res.status_code == 200
    assert res.json()["image_url"].startswith("/static/uploads/")
    assert res.json()["image_url"].endswith(".png")


# ── Posts, challenges and check-ins ───────────────────────────────────────────

@pytest.mark.asyncio
async def test_users_cannot_forge_achievement_posts(client: AsyncClient):
    _, headers = await _register_and_login(client, "forge")
    res = await client.post(
        "/api/posts",
        json={"content": "fake", "post_type": "badge_unlocked", "post_metadata": {"xp_reward": 10**9}},
        headers=headers,
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_post_media_url_must_be_an_upload(client: AsyncClient):
    _, headers = await _register_and_login(client, "media")
    res = await client.post(
        "/api/posts",
        json={"content": "hi", "media_url": "https://tracker.example.com/pixel.gif"},
        headers=headers,
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_challenge_reward_is_capped(client: AsyncClient):
    _, headers = await _register_and_login(client, "ch")
    res = await client.post("/api/challenges", json={
        "title": f"Mint {uuid.uuid4().hex[:6]}",
        "description": "Free XP for everyone, forever.",
        "total_days": 7,
        "xp_reward": 2_000_000_000,
    }, headers=headers)
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_challenge_progress_ignores_client_days(client: AsyncClient):
    _, headers = await _register_and_login(client, "prog")
    res = await client.post("/api/challenges", json={
        "title": f"Week {uuid.uuid4().hex[:6]}",
        "description": "Train every day for a week.",
        "total_days": 7,
        "xp_reward": 100,
    }, headers=headers)
    assert res.status_code == 201
    ch_id = res.json()["id"]
    await client.post(f"/api/challenges/{ch_id}/join", headers=headers)
    res = await client.post(f"/api/challenges/{ch_id}/progress?days=30", headers=headers)
    assert res.status_code == 200
    assert res.json()["progress_days"] == 0
    assert res.json()["is_completed"] is False
    me = (await client.get("/api/users/me", headers=headers)).json()
    assert me["xp"] == 0


@pytest.mark.asyncio
async def test_second_checkin_same_day_rejected(client: AsyncClient):
    _, headers = await _register_and_login(client, "ci")
    body = {"duration_minutes": 30, "intensity": "Medium"}
    first = await client.post("/api/checkin", json=body, headers=headers)
    assert first.status_code in (200, 201), first.text
    second = await client.post("/api/checkin", json=body, headers=headers)
    assert second.status_code == 400
    me = (await client.get("/api/users/me", headers=headers)).json()
    assert me["xp"] == 200


# ── Errors and headers ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_security_headers_present(client: AsyncClient):
    res = await client.get("/")
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("x-frame-options") == "DENY"


@pytest.mark.asyncio
async def test_cors_does_not_allow_unknown_origins(client: AsyncClient):
    res = await client.options(
        "/api/auth/login",
        headers={"Origin": "https://evil.example.com", "Access-Control-Request-Method": "POST"},
    )
    assert res.headers.get("access-control-allow-origin") != "https://evil.example.com"


# ── WebSocket helpers ─────────────────────────────────────────────────────────

def _fake_ws(headers: dict):
    return SimpleNamespace(headers=headers)


def test_ws_token_read_from_subprotocol_only():
    from app.routes.ws_chats import _token_from_subprotocols
    ws = _fake_ws({"sec-websocket-protocol": "strongape.v1, auth.abc.def.ghi"})
    assert _token_from_subprotocols(ws) == "abc.def.ghi"
    assert _token_from_subprotocols(_fake_ws({})) is None
    assert _token_from_subprotocols(_fake_ws({"sec-websocket-protocol": "auth.abc"})) is None


def test_ws_origin_allowlist():
    from app.routes.ws_chats import _origin_allowed
    assert _origin_allowed(_fake_ws({"origin": "http://localhost:5173"}))
    assert not _origin_allowed(_fake_ws({"origin": "https://evil.example.com"}))
