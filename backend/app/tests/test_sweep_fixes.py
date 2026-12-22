"""Fixes from the 2026-12-21 bug sweep."""
import pytest
from httpx import AsyncClient

from app.core.security import _DUMMY_HASH, verify_password
from app.services.demo_seed import DEMO_USERS, seed_demo_data
from app.tests.test_security import _register_and_login

pytestmark = pytest.mark.asyncio


async def test_leaderboard_can_leave_out_example_athletes(db, client: AsyncClient):
    await seed_demo_data(db)
    _, headers = await _register_and_login(client, "lb")

    everyone = (await client.get("/api/users/leaderboard?limit=10", headers=headers)).json()
    assert everyone, "demo athletes should be on the normal leaderboard"

    real_only = await client.get("/api/users/leaderboard?limit=10&exclude_demo=true", headers=headers)
    assert real_only.status_code == 200
    demo_names = {row[0] for row in DEMO_USERS}
    names = {u["username"] for u in real_only.json()}
    assert names and not (names & demo_names)


async def test_double_like_does_not_error(client: AsyncClient):
    _, headers = await _register_and_login(client, "lk")
    post = await client.post("/api/posts", json={"content": "leg day", "post_type": "regular"}, headers=headers)
    assert post.status_code == 200, post.text
    post_id = post.json()["id"]
    first = await client.post(f"/api/posts/{post_id}/like", headers=headers)
    second = await client.post(f"/api/posts/{post_id}/like", headers=headers)
    assert (first.status_code, second.status_code) == (200, 200)
    assert first.json()["liked"] is True and second.json()["liked"] is False


async def test_precomputed_dummy_hash_is_a_real_bcrypt_hash():
    assert _DUMMY_HASH.startswith("$2b$12$")
    assert verify_password("timing-equaliser", _DUMMY_HASH)


async def test_community_creation_is_rate_limited(client: AsyncClient):
    _, headers = await _register_and_login(client, "cm")
    codes = []
    for i in range(6):
        res = await client.post(
            "/api/communities",
            json={"name": f"Squad{i}x", "description": "Lifting friends", "category": "general"},
            headers=headers,
        )
        codes.append(res.status_code)
    assert codes[-1] == 429, codes
