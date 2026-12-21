"""AI coach: tool-calling loop, confirm-before-change, and per-user isolation.

Gemini is replaced by a scripted fake, so these tests make no network calls.
"""
import io

import pytest
from google.genai import types
from httpx import AsyncClient

from app.schemas.food_scanner import FoodAnalysis, NutritionInfo
from app.services import coach_data, gemini_client


async def _signup(client: AsyncClient, name: str) -> dict:
    payload = {"email": f"{name}@strongcoach.com", "username": name, "full_name": name.title(), "password": "strongpassword123"}
    assert (await client.post("/api/auth/register", json=payload)).status_code == 201
    r = await client.post("/api/auth/login", json={"username_or_email": name, "password": "strongpassword123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def _make_challenge(client: AsyncClient, headers: dict, title: str) -> None:
    r = await client.post("/api/challenges", headers=headers, json={
        "title": title, "description": "Walk every day to build the habit.", "total_days": 7, "xp_reward": 50})
    assert r.status_code == 201, r.text


def _call(name: str, **args) -> types.GenerateContentResponse:
    return types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(
        role="model", parts=[types.Part(function_call=types.FunctionCall(name=name, args=args))],
    ))])


def _text(text: str) -> types.GenerateContentResponse:
    return types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(
        role="model", parts=[types.Part.from_text(text=text)],
    ))])


class FakeGemini:
    """Plays back scripted responses and records what the coach sent each step."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.seen: list[list[types.Content]] = []

    def __call__(self, contents, config):
        self.seen.append(list(contents))
        assert config.automatic_function_calling.disable is True
        return self.responses.pop(0)

    def tool_result(self, step: int) -> dict:
        part = self.seen[step][-1].parts[0]
        return part.function_response.response


def _analysis(protein: float) -> FoodAnalysis:
    return FoodAnalysis(
        food_items=["Paneer bowl"], health_benefits=[], concerns=[],
        nutrition=NutritionInfo(calories=500, protein=protein, carbs=40, fat=20),
    )


@pytest.mark.asyncio
async def test_coach_reads_meals_saved_by_food_scanner(client: AsyncClient, monkeypatch):
    headers = await _signup(client, "coachmeals")

    async def fake_scan(self, content, mime):
        return _analysis(30)
    monkeypatch.setattr("app.services.food_scanner.FoodScannerService.analyze_food_image", fake_scan)
    monkeypatch.setattr("app.routes.food_scanner.read_image_upload", _fake_upload)
    for _ in range(2):
        r = await client.post("/api/food-scanner", headers=headers,
                              files={"image": ("a.png", io.BytesIO(b"x"), "image/png")})
        assert r.json()["success"] is True

    fake = FakeGemini(_call("get_meals", days=1), _text("You've had 60 g of protein today."))
    monkeypatch.setattr(gemini_client, "generate_content", fake)
    r = await client.post("/api/coach/chat", headers=headers, json={"message": "Did I eat enough protein?"})
    assert r.status_code == 200, r.text
    assert r.json()["reply"]["content"] == "You've had 60 g of protein today."

    days = fake.tool_result(1)["result"]["days"]
    (today,) = days.values()
    assert today["total"]["protein_g"] == 60
    assert len(today["meals"]) == 2

    history = (await client.get("/api/coach/messages", headers=headers)).json()
    assert [m["role"] for m in history] == ["user", "coach"]


async def _fake_upload(image, allowed):
    return b"x", "image/png"


@pytest.mark.asyncio
async def test_plan_change_waits_for_confirm(client: AsyncClient, monkeypatch, db):
    headers = await _signup(client, "coachplan")
    me = (await client.get("/api/users/me", headers=headers)).json()
    original = coach_data.build_plan_days(None, [
        {"day_number": 1, "focus": "Lower Body", "warm_up": ["Leg swings"],
         "main_routine": [{"name": "Squats", "sets": 4, "reps": "8", "rest": "90s"}], "cool_down": ["Stretch"]},
        {"day_number": 2, "focus": "Upper Body", "warm_up": ["Arm circles"],
         "main_routine": [{"name": "Push-ups", "sets": 3, "reps": "12", "rest": "60s"}], "cool_down": ["Stretch"]},
    ])
    await coach_data.save_plan(db, me["id"], original, source="generated")

    new_day = {"day_number": 1, "focus": "Knee-friendly Lower Body", "warm_up": ["Glute bridges"],
               "main_routine": [{"name": "Hip thrusts", "sets": 3, "reps": "12", "rest": "60s"}],
               "cool_down": ["Hamstring stretch"]}
    fake = FakeGemini(
        _call("get_workout_plan"),
        _call("propose_plan_change", days=[new_day], summary="Swap squats for knee-friendly moves on Day 1"),
        _text("I've suggested a knee-friendly Day 1. Tap Confirm to save it."),
    )
    monkeypatch.setattr(gemini_client, "generate_content", fake)
    r = await client.post("/api/coach/chat", headers=headers, json={"message": "My knee hurts"})
    reply = r.json()["reply"]
    assert reply["actions"][0]["status"] == "pending"
    assert fake.tool_result(1)["result"]["days"][0]["main_routine"][0]["name"] == "Squats"

    # Nothing changes until the user confirms.
    latest = (await client.get("/api/workout-routines/latest", headers=headers)).json()
    assert latest["workout_plan"][0]["main_routine"]["exercises"][0]["name"] == "Squats"

    url = f"/api/coach/messages/{reply['id']}/actions/0"
    r = await client.post(url, headers=headers, json={"decision": "confirm"})
    assert r.status_code == 200, r.text
    assert r.json()["actions"][0]["status"] == "done"

    latest = (await client.get("/api/workout-routines/latest", headers=headers)).json()
    assert latest["source"] == "coach"
    assert latest["workout_plan"][0]["main_routine"]["exercises"][0]["name"] == "Hip thrusts"
    assert latest["workout_plan"][1]["focus"] == "Upper Body"  # untouched day stays

    # A second tap does nothing.
    r = await client.post(url, headers=headers, json={"decision": "confirm"})
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_join_and_log_workout_suggestions(client: AsyncClient, monkeypatch):
    headers = await _signup(client, "coachjoin")
    await _make_challenge(client, await _signup(client, "coachmaker"), "Coach Walk Week")
    browse = (await client.get("/api/challenges/browse", headers=headers)).json()
    target = browse[0]

    fake = FakeGemini(
        _call("get_challenges"),
        _call("propose_join_challenge", challenge_id=target["id"], summary="Join " + target["title"]),
        _call("propose_log_workout", duration_minutes=30, intensity="Medium", summary="Log today's run"),
        _text("Two suggestions below."),
    )
    monkeypatch.setattr(gemini_client, "generate_content", fake)
    reply = (await client.post("/api/coach/chat", headers=headers, json={"message": "I ran 30 min, find me a challenge"})).json()["reply"]
    assert [a["type"] for a in reply["actions"]] == ["join_challenge", "log_workout"]

    base = f"/api/coach/messages/{reply['id']}/actions"
    assert (await client.post(f"{base}/0", headers=headers, json={"decision": "confirm"})).json()["actions"][0]["status"] == "done"
    active = (await client.get("/api/challenges/active", headers=headers)).json()
    assert target["id"] in [a["challenge_id"] for a in active]

    r = await client.post(f"{base}/1", headers=headers, json={"decision": "confirm"})
    assert r.json()["actions"][1]["status"] == "done"
    me = (await client.get("/api/users/me", headers=headers)).json()
    assert me["current_streak"] == 1


@pytest.mark.asyncio
async def test_bad_proposal_is_refused_to_the_model(client: AsyncClient, monkeypatch):
    headers = await _signup(client, "coachbad")
    fake = FakeGemini(
        _call("propose_join_challenge", challenge_id=999999, summary="Join a fake one"),
        _text("Sorry, I couldn't find that challenge."),
    )
    monkeypatch.setattr(gemini_client, "generate_content", fake)
    reply = (await client.post("/api/coach/chat", headers=headers, json={"message": "join it"})).json()["reply"]
    assert reply["actions"] is None
    assert "error" in fake.tool_result(1)["result"]


@pytest.mark.asyncio
async def test_users_cannot_touch_each_others_coach(client: AsyncClient, monkeypatch):
    alice = await _signup(client, "coachalice")
    bob = await _signup(client, "coachbob")
    await _make_challenge(client, bob, "Coach Bob Week")
    browse = (await client.get("/api/challenges/browse", headers=alice)).json()
    fake = FakeGemini(
        _call("propose_join_challenge", challenge_id=browse[0]["id"], summary="Join it"),
        _text("Tap Confirm."),
    )
    monkeypatch.setattr(gemini_client, "generate_content", fake)
    reply = (await client.post("/api/coach/chat", headers=alice, json={"message": "challenge?"})).json()["reply"]

    assert (await client.get("/api/coach/messages", headers=bob)).json() == []
    r = await client.post(f"/api/coach/messages/{reply['id']}/actions/0", headers=bob, json={"decision": "confirm"})
    assert r.status_code == 404

    r = await client.post(f"/api/coach/messages/{reply['id']}/actions/0", headers=alice, json={"decision": "dismiss"})
    assert r.json()["actions"][0]["status"] == "dismissed"


def test_build_plan_days_rejects_bad_days():
    with pytest.raises(ValueError):
        coach_data.build_plan_days(None, [{"day_number": 3, "main_routine": [{"name": "x"}]}])
    with pytest.raises(ValueError):
        coach_data.build_plan_days(None, [{"day_number": 1, "main_routine": []}])
    days = coach_data.build_plan_days(None, [{"day_number": 1, "focus": "Easy", "main_routine": [{"name": "Walk", "sets": 99}]}])
    assert days[0]["main_routine"]["exercises"][0]["sets"] == 10
