"""Gym-based Nearby Apes and demo data."""
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.future import select

from app.models.challenge import Challenge, UserChallenge
from app.models.community import Community
from app.models.gym import Gym
from app.models.user import User
from app.services.demo_seed import DEMO_EMAIL_DOMAIN, remove_demo_data, seed_demo_data


async def _user(client: AsyncClient, prefix: str = "gym") -> tuple[int, dict]:
    name = f"{prefix}{uuid.uuid4().hex[:8]}"
    res = await client.post("/api/auth/register", json={
        "email": f"{name}@example.org", "username": name, "full_name": f"{prefix.title()} Person",
        "password": "correct-horse-battery",
    })
    assert res.status_code == 201, res.text
    res = await client.post("/api/auth/login", json={"username_or_email": name, "password": "correct-horse-battery"})
    headers = {"Authorization": f"Bearer {res.json()['access_token']}"}
    me = (await client.get("/api/users/me", headers=headers)).json()
    return me["id"], headers


async def _gym(client: AsyncClient, headers: dict, name: str, city: str = "Testville") -> int:
    res = await client.post("/api/gyms", json={"name": name, "area": "Centre", "city": city}, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


@pytest.mark.asyncio
async def test_same_gym_name_in_same_city_is_one_gym(client: AsyncClient):
    _, headers = await _user(client)
    first = await _gym(client, headers, "Lift  Club", "Dupecity")
    second = await _gym(client, headers, "lift club", "DUPECITY")
    assert first == second
    other_city = await _gym(client, headers, "Lift Club", "Elsewhere")
    assert other_city != first


@pytest.mark.asyncio
async def test_members_listed_and_private_users_hidden(client: AsyncClient):
    a_id, a = await _user(client, "alpha")
    b_id, b = await _user(client, "bravo")
    c_id, c = await _user(client, "charlie")
    gym_id = await _gym(client, a, f"Members Gym {uuid.uuid4().hex[:6]}")
    for h in (a, b, c):
        assert (await client.put("/api/users/me/gym", json={"gym_id": gym_id}, headers=h)).status_code == 200
    # Charlie hides from Nearby
    await client.patch("/api/users/me/profile", json={"settings": {"privacy": True}}, headers=c)

    detail = (await client.get(f"/api/gyms/{gym_id}", headers=a)).json()
    ids = {m["id"] for m in detail["members"]}
    assert ids == {a_id, b_id}
    assert detail["member_count"] == 2
    assert detail["is_mine"] is True
    assert all("email" not in m and "settings" not in m for m in detail["members"])

    # A private user still sees themselves in their own gym
    own = (await client.get(f"/api/gyms/{gym_id}", headers=c)).json()
    assert c_id in {m["id"] for m in own["members"]}

    nearby = (await client.get("/api/users/nearby", headers=a)).json()
    assert [u["id"] for u in nearby] == [b_id]


@pytest.mark.asyncio
async def test_leave_gym_and_unknown_gym(client: AsyncClient):
    _, a = await _user(client, "leaver")
    gym_id = await _gym(client, a, f"Leave Gym {uuid.uuid4().hex[:6]}")
    await client.put("/api/users/me/gym", json={"gym_id": gym_id}, headers=a)
    res = await client.put("/api/users/me/gym", json={"gym_id": None}, headers=a)
    assert res.status_code == 200
    assert res.json()["gym_id"] is None and res.json()["gym_name"] is None
    assert (await client.get("/api/users/nearby", headers=a)).json() == []
    assert (await client.put("/api/users/me/gym", json={"gym_id": 999999}, headers=a)).status_code == 404


@pytest.mark.asyncio
async def test_gym_search_city_filter_and_distance_sort(client: AsyncClient, db):
    _, a = await _user(client, "search")
    city = f"Sortcity{uuid.uuid4().hex[:6]}"
    db.add_all([
        Gym(name="Far Gym", area="", city=city, latitude=10.0, longitude=10.0, name_key="far gym", city_key=city.lower()),
        Gym(name="Near Gym", area="", city=city, latitude=1.0, longitude=1.0, name_key="near gym", city_key=city.lower()),
    ])
    await db.commit()
    res = await client.get(f"/api/gyms?city={city}&lat=0&lon=0", headers=a)
    gyms = res.json()
    assert [g["name"] for g in gyms] == ["Near Gym", "Far Gym"]
    assert gyms[0]["distance_km"] >= 1
    res = await client.get(f"/api/gyms?city={city}&q=far", headers=a)
    assert [g["name"] for g in res.json()] == ["Far Gym"]
    assert "distance_km" in res.json()[0] and res.json()[0]["distance_km"] is None
    # LIKE wildcards are literal
    assert (await client.get(f"/api/gyms?city={city}&q=%25", headers=a)).json() == []
    assert city in (await client.get("/api/gyms/cities", headers=a)).json()


@pytest.mark.asyncio
async def test_gym_create_validation(client: AsyncClient):
    _, a = await _user(client, "valid")
    res = await client.post("/api/gyms", json={"name": "x", "city": "Testville"}, headers=a)
    assert res.status_code == 422
    res = await client.post("/api/gyms", json={"name": "Ok Gym", "city": "Testville", "owner": 1}, headers=a)
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_demo_seed_is_idempotent_and_removable(db, client: AsyncClient):
    # A real user who already owns a demo username is never touched
    real = User(email="real@example.org", username="aarav_lifts", full_name="Real Aarav",
                hashed_password="x", settings={})
    db.add(real)
    await db.commit()

    await seed_demo_data(db)
    await seed_demo_data(db)

    demo_users = (await db.execute(select(User).where(User.email.like(f"%@{DEMO_EMAIL_DOMAIN}")))).scalars().all()
    assert len(demo_users) == 23
    assert all(u.settings.get("demo") for u in demo_users)
    await db.refresh(real)
    assert real.full_name == "Real Aarav" and real.gym_id is None

    assert (await db.execute(select(Community).where(Community.name == "Sunrise Runners"))).scalars().first()
    ch = (await db.execute(select(Challenge).where(Challenge.title == "Push-up Ladder"))).scalars().one()
    assert len((await db.execute(select(UserChallenge).where(UserChallenge.challenge_id == ch.id))).scalars().all()) == 3

    # Demo accounts can't be signed in to
    res = await client.post("/api/auth/login", json={"username_or_email": "priya_runs", "password": "password123"})
    assert res.status_code == 401

    removed = await remove_demo_data(db)
    assert removed["users"] == 23
    assert (await db.execute(select(User).where(User.email.like(f"%@{DEMO_EMAIL_DOMAIN}")))).scalars().first() is None
    assert (await db.execute(select(Community).where(Community.name == "Sunrise Runners"))).scalars().first() is None
    await db.delete(real)
    await db.commit()


@pytest.mark.asyncio
async def test_demo_athletes_are_marked_and_cannot_be_messaged(client: AsyncClient, db):
    _, a = await _user(client, "msg")
    gym_id = await _gym(client, a, f"Demo Gym {uuid.uuid4().hex[:6]}")
    demo = User(email=f"d{uuid.uuid4().hex[:6]}@{DEMO_EMAIL_DOMAIN}", username=f"demo{uuid.uuid4().hex[:6]}",
                full_name="Demo Person", hashed_password="x", gym_id=gym_id, settings={"demo": True})
    db.add(demo)
    await db.commit()
    await client.put("/api/users/me/gym", json={"gym_id": gym_id}, headers=a)

    members = (await client.get(f"/api/gyms/{gym_id}", headers=a)).json()["members"]
    assert {m["id"]: m["is_demo"] for m in members}[demo.id] is True
    res = await client.post(f"/api/chats/threads?recipient_id={demo.id}", headers=a)
    assert res.status_code == 400
    await db.delete(demo)
    await db.commit()


@pytest.mark.asyncio
async def test_demo_email_domain_cannot_register(client: AsyncClient):
    name = f"dm{uuid.uuid4().hex[:8]}"
    res = await client.post("/api/auth/register", json={
        "email": f"{name}@{DEMO_EMAIL_DOMAIN}", "username": name, "full_name": "Not Demo",
        "password": "correct-horse-battery",
    })
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_demo_seed_never_adopts_or_deletes_real_items(db):
    # A real challenge and community that share a demo title/name, made before the seed runs
    db.add(Challenge(title="Push-up Ladder", description="My own ladder", total_days=10, xp_reward=10))
    db.add(Community(name="Sunrise Runners", category="Cardio", description="Our real club"))
    await db.commit()

    await seed_demo_data(db)
    ch = (await db.execute(select(Challenge).where(Challenge.title == "Push-up Ladder"))).scalars().one()
    joined = (await db.execute(select(UserChallenge).where(UserChallenge.challenge_id == ch.id))).scalars().all()
    assert joined == []  # demo athletes were not added to the real challenge

    await remove_demo_data(db)
    assert (await db.execute(select(Challenge).where(Challenge.title == "Push-up Ladder"))).scalars().first()
    assert (await db.execute(select(Community).where(Community.name == "Sunrise Runners"))).scalars().first()
    for model, cond in ((Challenge, Challenge.title == "Push-up Ladder"), (Community, Community.name == "Sunrise Runners")):
        await db.delete((await db.execute(select(model).where(cond))).scalars().one())
    await db.commit()


@pytest.mark.asyncio
async def test_private_users_gym_is_hidden_elsewhere(client: AsyncClient):
    me_id, me = await _user(client, "hide")
    gym_id = await _gym(client, me, f"Hidden Gym {uuid.uuid4().hex[:6]}")
    await client.put("/api/users/me/gym", json={"gym_id": gym_id}, headers=me)
    board = (await client.get("/api/users/leaderboard?limit=100", headers=me)).json()
    assert next(e for e in board if e["id"] == me_id)["gym_name"]
    await client.patch("/api/users/me/profile", json={"settings": {"privacy": True}}, headers=me)
    board = (await client.get("/api/users/leaderboard?limit=100", headers=me)).json()
    entry = next(e for e in board if e["id"] == me_id)
    assert entry["gym_name"] is None and "settings" not in entry


@pytest.mark.asyncio
async def test_gym_names_must_have_visible_text(client: AsyncClient):
    _, headers = await _user(client)
    for name in ("   ", "\u200b\u200b\u200b", "a\u202e"):
        res = await client.post("/api/gyms", json={"name": name, "city": "Testville"}, headers=headers)
        assert res.status_code == 422, name


@pytest.mark.asyncio
async def test_old_nearby_setting_is_ignored(client: AsyncClient):
    _, headers = await _user(client)
    res = await client.patch("/api/users/me/profile", json={"settings": {"nearby_visible": True}}, headers=headers)
    assert res.status_code == 200
    assert "nearby_visible" not in res.json()["settings"]
