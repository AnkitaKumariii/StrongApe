"""Reads and writes the AI coach's tools use. Everything is scoped to one user id."""
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.models.challenge import Challenge, UserChallenge
from app.models.checkin import CheckIn
from app.models.coach import FoodLog, WorkoutPlan
from app.models.user import User

MAX_PLAN_DAYS = 7
MAX_EXERCISES_PER_SECTION = 12


async def latest_plan(db: AsyncSession, user_id: int) -> Optional[WorkoutPlan]:
    return (
        await db.execute(
            select(WorkoutPlan)
            .where(WorkoutPlan.user_id == user_id)
            .order_by(WorkoutPlan.created_at.desc(), WorkoutPlan.id.desc())
            .limit(1)
        )
    ).scalars().first()


async def save_plan(
    db: AsyncSession, user_id: int, plan: list[dict], *, source: str, note: Optional[str] = None
) -> WorkoutPlan:
    row = WorkoutPlan(user_id=user_id, plan=plan, source=source, note=(note or None) and note[:300])
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


def progress_summary(user: User, today: date) -> dict[str, Any]:
    profile = (user.settings or {}).get("fitness_profile") or {}
    days_since = (today - user.last_checkin).days if user.last_checkin else None
    return {
        "name": user.full_name,
        "today": today.isoformat(),
        "level": user.level,
        "xp": user.xp,
        "current_streak_days": user.active_streak,
        "last_workout_date": user.last_checkin.isoformat() if user.last_checkin else None,
        "days_since_last_workout": days_since,
        "logged_workout_today": user.last_checkin == today,
        "fitness_profile": {
            k: profile.get(k)
            for k in ("primaryGoal", "weight", "height", "eatingStyle", "dietMeat", "dietLactose", "allergies")
            if k in profile
        } or None,
    }


async def recent_checkins(db: AsyncSession, user_id: int, today: date, days: int) -> dict[str, Any]:
    days = max(1, min(int(days or 14), 60))
    since = today - timedelta(days=days - 1)
    rows = (
        await db.execute(
            select(CheckIn)
            .where((CheckIn.user_id == user_id) & (CheckIn.logged_at >= since))
            .order_by(CheckIn.logged_at.desc())
            .limit(60)
        )
    ).scalars().all()
    return {
        "from": since.isoformat(),
        "to": today.isoformat(),
        "workouts": [
            {
                "date": c.logged_at.isoformat(),
                "minutes": c.duration_minutes,
                "intensity": c.intensity,
                "notes": c.notes,
            }
            for c in rows
        ],
    }


async def meals(db: AsyncSession, user_id: int, today: date, days: int) -> dict[str, Any]:
    days = max(1, min(int(days or 1), 7))
    since = today - timedelta(days=days - 1)
    rows = (
        await db.execute(
            select(FoodLog)
            .where((FoodLog.user_id == user_id) & (FoodLog.logged_at >= since) & (FoodLog.logged_at <= today))
            .order_by(FoodLog.logged_at.desc(), FoodLog.id)
            .limit(100)
        )
    ).scalars().all()
    by_day: dict[str, dict[str, Any]] = {}
    for m in rows:
        day = by_day.setdefault(
            m.logged_at.isoformat(),
            {"meals": [], "total": {"calories": 0.0, "protein_g": 0.0, "carbs_g": 0.0, "fat_g": 0.0}},
        )
        day["meals"].append({
            "items": (m.food_items or [])[:5],
            "calories": m.calories, "protein_g": m.protein, "carbs_g": m.carbs, "fat_g": m.fat,
        })
        t = day["total"]
        t["calories"] += m.calories
        t["protein_g"] += m.protein
        t["carbs_g"] += m.carbs
        t["fat_g"] += m.fat
    for day in by_day.values():
        day["total"] = {k: round(v, 1) for k, v in day["total"].items()}
    return {
        "from": since.isoformat(),
        "to": today.isoformat(),
        "note": "Only meals the user scanned with the Food Scanner are here.",
        "days": by_day,
    }


def compact_plan(plan: Optional[WorkoutPlan]) -> dict[str, Any]:
    if plan is None:
        return {"plan": None, "note": "The user has no saved workout plan yet."}
    days = []
    for i, d in enumerate(plan.plan or [], start=1):
        days.append({
            "day_number": i,
            "focus": d.get("focus"),
            "warm_up": [e.get("name") for e in d.get("warm_up", {}).get("exercises", [])],
            "main_routine": [
                {k: e.get(k) for k in ("name", "sets", "reps", "rest")}
                for e in d.get("main_routine", {}).get("exercises", [])
            ],
            "cool_down": [e.get("name") for e in d.get("cool_down", {}).get("exercises", [])],
        })
    return {"saved_at": plan.created_at.isoformat() if plan.created_at else None, "days": days}


async def challenges(db: AsyncSession, user_id: int) -> dict[str, Any]:
    joined = (
        await db.execute(
            select(UserChallenge)
            .where(UserChallenge.user_id == user_id)
            .options(selectinload(UserChallenge.challenge))
        )
    ).scalars().all()
    joined_ids = [uc.challenge_id for uc in joined]
    counts = dict(
        (
            await db.execute(
                select(UserChallenge.challenge_id, func.count()).group_by(UserChallenge.challenge_id)
            )
        ).all()
    )
    query = select(Challenge).order_by(Challenge.is_global.desc(), Challenge.created_at.desc()).limit(15)
    if joined_ids:
        query = query.where(Challenge.id.notin_(joined_ids))
    available = (await db.execute(query)).scalars().all()
    return {
        "active": [
            {"title": uc.challenge.title, "progress_days": uc.progress_days, "total_days": uc.challenge.total_days}
            for uc in joined if not uc.is_completed
        ],
        "completed": [uc.challenge.title for uc in joined if uc.is_completed],
        "available_to_join": [
            {
                "challenge_id": c.id,
                "title": c.title,
                "description": (c.description or "")[:160],
                "total_days": c.total_days,
                "xp_reward": c.xp_reward,
                "participants": int(counts.get(c.id, 0)),
            }
            for c in available
        ],
    }


def _text(value: Any, limit: int) -> str:
    return str(value or "").strip()[:limit]


def _segment(motto: str, duration: str, exercises: list[dict]) -> dict:
    return {"motto": motto, "duration": duration, "exercises": exercises}


def build_plan_days(current: Optional[list[dict]], changes: list[dict]) -> list[dict]:
    """Apply the coach's day changes to the current plan.

    Each change sets one whole day by day_number (1-based). Days it doesn't name
    stay as they are; a day_number one past the end adds a day. Raises ValueError
    on anything malformed, so a bad proposal never reaches the database.
    """
    days = [dict(d) for d in (current or [])]
    if not changes:
        raise ValueError("No days to change")
    for change in sorted(changes, key=lambda c: int(c.get("day_number", 0))):
        n = int(change.get("day_number", 0))
        if n < 1 or n > MAX_PLAN_DAYS or n > len(days) + 1:
            raise ValueError(f"Day {n} is not in the plan")
        main = []
        for e in (change.get("main_routine") or [])[:MAX_EXERCISES_PER_SECTION]:
            name = _text(e.get("name") if isinstance(e, dict) else e, 80)
            if not name:
                continue
            try:
                sets = max(1, min(int((e or {}).get("sets", 3)), 10)) if isinstance(e, dict) else 3
            except (TypeError, ValueError):
                sets = 3
            main.append({
                "name": name,
                "sets": sets,
                "reps": _text((e or {}).get("reps") if isinstance(e, dict) else "", 20) or "10-12",
                "rest": _text((e or {}).get("rest") if isinstance(e, dict) else "", 20) or "60s",
            })
        if not main:
            raise ValueError(f"Day {n} needs at least one main exercise")

        def simple(names: Any) -> list[dict]:
            out = []
            for x in (names or [])[:MAX_EXERCISES_PER_SECTION]:
                name = _text(x.get("name") if isinstance(x, dict) else x, 80)
                if name:
                    out.append({"name": name, "sets": 1, "reps": "As needed", "rest": "None"})
            return out or [{"name": "Easy walk or light mobility", "sets": 1, "reps": "As needed", "rest": "None"}]

        day = {
            "day": f"Day {n}",
            "focus": _text(change.get("focus"), 60) or (days[n - 1].get("focus") if n <= len(days) else "Workout"),
            "warm_up": _segment("Ease in — prepare your body for the work ahead.", "10-15 minutes", simple(change.get("warm_up"))),
            "main_routine": _segment("Stay focused — every rep builds your goal.", "30-45 minutes", main),
            "cool_down": _segment("Recover well — your body grows during rest.", "10-15 minutes", simple(change.get("cool_down"))),
        }
        if n <= len(days):
            days[n - 1] = day
        else:
            days.append(day)
    return days
