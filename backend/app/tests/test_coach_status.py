"""The homepage coach character: mood rules and the status endpoint."""
from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.future import select

from app.core.dates import resolve_checkin_date
from app.models.user import User
from app.services import gemini_client
from app.services.coach_status import pick_mood
from app.tests.test_coach import FakeGemini, _call, _signup, _text


@pytest.mark.parametrize(
    "days_since, streak, hour, pending, mood",
    [
        (None, 0, 10, False, "welcome"),
        (0, 4, 10, False, "happy"),
        (0, 7, 10, False, "celebrate"),
        (0, 4, 23, False, "sleepy"),
        (1, 4, 9, False, "nudge"),
        (1, 4, 20, False, "worried"),
        (1, 4, None, False, "nudge"),
        (5, 0, 12, False, "sad"),
        (0, 4, 10, True, "excited"),
    ],
)
def test_pick_mood(days_since, streak, hour, pending, mood):
    assert pick_mood(days_since, streak, hour, pending) == mood


@pytest.mark.asyncio
async def test_status_follows_check_ins(client: AsyncClient):
    headers = await _signup(client, "moodape")
    today = resolve_checkin_date(None)

    r = await client.get("/api/coach/status", headers=headers, params={"local_hour": 10})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mood"] == "welcome"
    assert body["streak"] == 0 and body["logged_today"] is False
    assert len(body["week"]) == 7 and not any(d["worked_out"] for d in body["week"])
    assert body["quick_replies"]

    r = await client.post("/api/checkin", headers=headers, json={"duration_minutes": 30, "intensity": "Medium"})
    assert r.status_code in (200, 201), r.text

    body = (await client.get("/api/coach/status", headers=headers, params={"local_hour": 10})).json()
    assert body["mood"] == "happy"
    assert body["logged_today"] is True and body["streak"] == 1
    assert body["week"][-1] == {"date": today.isoformat(), "worked_out": True}
    assert body["line"]

    # Late at night after training, the coach is sleepy.
    body = (await client.get("/api/coach/status", headers=headers, params={"local_hour": 23})).json()
    assert body["mood"] == "sleepy"


@pytest.mark.asyncio
async def test_status_streak_at_risk_and_lost(client: AsyncClient, db):
    headers = await _signup(client, "riskape")
    user = (await db.execute(select(User).where(User.username == "riskape"))).scalars().first()
    today = resolve_checkin_date(None)

    user.last_checkin, user.current_streak = today - timedelta(days=1), 6
    await db.commit()
    body = (await client.get("/api/coach/status", headers=headers, params={"local_hour": 20})).json()
    assert body["mood"] == "worried"
    assert body["streak"] == 6
    assert "6-day" in body["line"]

    user.last_checkin = today - timedelta(days=4)
    await db.commit()
    body = (await client.get("/api/coach/status", headers=headers, params={"local_hour": 20})).json()
    assert body["mood"] == "sad"
    assert body["streak"] == 0


@pytest.mark.asyncio
async def test_status_shows_waiting_suggestion_until_handled(client: AsyncClient, monkeypatch):
    headers = await _signup(client, "pendingape")
    fake = FakeGemini(
        _call("propose_log_workout", duration_minutes=20, intensity="Low", summary="Log a 20-minute easy walk"),
        _text("Tap Confirm to log it."),
    )
    monkeypatch.setattr(gemini_client, "generate_content", fake)
    reply = (await client.post("/api/coach/chat", headers=headers, json={"message": "I walked 20 min"})).json()["reply"]

    body = (await client.get("/api/coach/status", headers=headers)).json()
    assert body["mood"] == "excited"
    assert body["pending_message"]["id"] == reply["id"]
    assert body["pending_message"]["actions"][0]["status"] == "pending"

    r = await client.post(f"/api/coach/messages/{reply['id']}/actions/0", headers=headers, json={"decision": "confirm"})
    assert r.json()["actions"][0]["status"] == "done"

    body = (await client.get("/api/coach/status", headers=headers)).json()
    assert body["pending_message"] is None
    assert body["mood"] in ("happy", "sleepy", "celebrate")
    assert body["logged_today"] is True


@pytest.mark.asyncio
async def test_status_is_per_user(client: AsyncClient, monkeypatch):
    a = await _signup(client, "statusa")
    b = await _signup(client, "statusb")
    fake = FakeGemini(
        _call("propose_log_workout", duration_minutes=20, intensity="Low", summary="Log it"),
        _text("Tap Confirm."),
    )
    monkeypatch.setattr(gemini_client, "generate_content", fake)
    await client.post("/api/coach/chat", headers=a, json={"message": "I walked"})
    assert (await client.get("/api/coach/status", headers=b)).json()["pending_message"] is None
    assert (await client.get("/api/coach/status")).status_code == 401


@pytest.mark.asyncio
async def test_status_rejects_bad_hour(client: AsyncClient):
    headers = await _signup(client, "hourape")
    assert (await client.get("/api/coach/status", headers=headers, params={"local_hour": 30})).status_code == 422
