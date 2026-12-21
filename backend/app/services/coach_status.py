"""What the coach character on the homepage shows: a mood, a line and quick replies.

Worked out from the user's own data with plain rules, so it costs no AI call and
reloads instantly. Talking to the coach still goes through CoachService.
"""
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.checkin import CheckIn
from app.models.coach import CoachMessage, FoodLog
from app.models.user import User

STREAK_MILESTONES = {3, 7, 14, 21, 30, 50, 75, 100, 150, 200, 365}
EVENING_HOUR = 18
NIGHT_HOURS = set(range(22, 24)) | set(range(0, 5))

# mood -> (lines, quick replies). {name} and {streak} are filled in.
MOODS: dict[str, tuple[list[str], list[str]]] = {
    "welcome": (
        ["Hey {name}! I'm Coach. Log your first workout and we'll start a streak together.",
         "Hi {name}! Tell me your goal and I'll set you up with a plan."],
        ["Make me a beginner plan", "What should I do today?", "How do streaks work?"],
    ),
    "celebrate": (
        ["{streak} days in a row! You're on fire, {name}!",
         "Streak milestone: {streak} days! I'm so proud of you."],
        ["Find me a challenge that suits me", "Make my plan a bit harder", "What should I eat after training?"],
    ),
    "happy": (
        ["Workout done today. Nice one, {name}!",
         "You showed up today. That's how apes get strong!"],
        ["What should I eat after training?", "How was my week?", "Did I eat enough protein today?"],
    ),
    "sleepy": (
        ["You trained today, now go get some sleep. Muscles grow while you rest.",
         "Great work today. Time to recharge, {name}."],
        ["Tips for better recovery sleep", "What's on my plan tomorrow?"],
    ),
    "nudge": (
        ["{streak}-day streak! Ready for today's session?",
         "Let's keep the {streak}-day streak alive today, {name}."],
        ["What's on my plan today?", "Give me a quick 15-minute workout", "I trained today, log it"],
    ),
    "worried": (
        ["Your {streak}-day streak ends tonight! Even 15 minutes counts.",
         "Don't let the {streak}-day streak slip, {name}. A short session is enough."],
        ["Give me a quick 15-minute workout", "I trained today, log it", "I'm tired, what's the easiest option?"],
    ),
    "sad": (
        ["I missed you, {name}! Let's ease back in with something short.",
         "No stress about the break. One easy workout and we're back."],
        ["I missed some days, what now?", "Make my plan easier for a comeback", "Give me a quick 15-minute workout"],
    ),
    "excited": (
        ["I have a suggestion waiting for you. Take a look!"],
        [],
    ),
}


def pick_mood(days_since: Optional[int], streak: int, hour: Optional[int], has_pending: bool) -> str:
    if has_pending:
        return "excited"
    if days_since is None:
        return "welcome"
    if days_since <= 0:
        if streak in STREAK_MILESTONES:
            return "celebrate"
        return "sleepy" if hour in NIGHT_HOURS else "happy"
    if days_since == 1:
        return "worried" if hour is not None and hour >= EVENING_HOUR else "nudge"
    return "sad"


async def coach_status(db: AsyncSession, user: User, today: date, hour: Optional[int]) -> dict[str, Any]:
    last = user.last_checkin
    days_since = (today - last).days if last else None
    # The streak as seen on the user's own calendar: it lives through "yesterday".
    streak = user.current_streak if days_since is not None and days_since <= 1 else 0

    week_start = today - timedelta(days=6)
    week_days = set(
        (
            await db.execute(
                select(CheckIn.logged_at).where(
                    (CheckIn.user_id == user.id) & (CheckIn.logged_at >= week_start) & (CheckIn.logged_at <= today)
                )
            )
        ).scalars().all()
    )
    meals_today, protein_today = (
        await db.execute(
            select(func.count(FoodLog.id), func.coalesce(func.sum(FoodLog.protein), 0.0)).where(
                (FoodLog.user_id == user.id) & (FoodLog.logged_at == today)
            )
        )
    ).one()

    recent = (
        await db.execute(
            select(CoachMessage)
            .where((CoachMessage.user_id == user.id) & (CoachMessage.role == "coach"))
            .order_by(CoachMessage.created_at.desc(), CoachMessage.id.desc())
            .limit(5)
        )
    ).scalars().all()
    pending = next(
        (m for m in recent if any(a.get("status") == "pending" for a in (m.actions or []))), None
    )

    mood = pick_mood(days_since, streak, hour, pending is not None)
    lines, replies = MOODS[mood]
    name = ((user.full_name or user.username or "Ape").split() or ["Ape"])[0][:30]
    # Same line all day, a different one tomorrow.
    line = lines[today.toordinal() % len(lines)].format(name=name, streak=streak)
    if mood == "happy" and not meals_today:
        replies = [r for r in replies if "protein" not in r] + ["What should I eat today?"]

    return {
        "mood": mood,
        "line": line,
        "quick_replies": replies[:3],
        "streak": streak,
        "logged_today": days_since == 0,
        "days_since_last_workout": days_since,
        "week": [
            {"date": (week_start + timedelta(days=i)).isoformat(), "worked_out": (week_start + timedelta(days=i)) in week_days}
            for i in range(7)
        ],
        "meals_today": int(meals_today or 0),
        "protein_today_g": round(float(protein_today or 0), 1),
        "pending_message": pending,
    }
