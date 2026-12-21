"""Demo data so a new StrongApe site doesn't look empty.

Adds example gyms, example athletes (who can't sign in), communities with members,
challenges with participants and a few feed posts. Safe to run on every start: each
item is only added when it is missing, and nothing a real user made is changed.

Turn it off with SEED_DEMO_DATA=false. Remove every demo item with
`python -m scripts.demo_data remove` (run from backend/).
"""
import logging
import secrets
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import delete, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.security import get_password_hash
from app.models.challenge import Challenge, UserChallenge
from app.models.community import Community, CommunityMember
from app.models.gym import Gym
from app.models.post import Post
from app.models.user import User
from app.services.xp import XP_PER_LEVEL

logger = logging.getLogger(__name__)

# Demo accounts use the reserved example.com domain, so no real person can own them.
from app.schemas.user import DEMO_EMAIL_DOMAIN  # noqa: E402  (reserved: registration refuses it)
DEMO_SETTING = "demo"

# (name, area, city, latitude, longitude). Made-up gym names at rough neighbourhood centres.
DEMO_GYMS = [
    ("Iron Temple Fitness", "Koramangala", "Bengaluru", 12.9352, 77.6245),
    ("Ape Strength Lab", "Indiranagar", "Bengaluru", 12.9719, 77.6412),
    ("Pulse Fitness Studio", "HSR Layout", "Bengaluru", 12.9116, 77.6474),
    ("Barbell Brothers", "Whitefield", "Bengaluru", 12.9698, 77.7500),
    ("Northside Strength Club", "Hauz Khas", "Delhi", 28.5494, 77.2001),
    ("Grind House Gym", "Rajouri Garden", "Delhi", 28.6492, 77.1229),
    ("Steel City Fitness", "Sector 29", "Gurugram", 28.4682, 77.0638),
    ("Tidal Fitness", "Bandra West", "Mumbai", 19.0596, 72.8295),
    ("Heavy Metal Gym", "Andheri West", "Mumbai", 19.1364, 72.8296),
    ("Peak Performance Hub", "Koregaon Park", "Pune", 18.5362, 73.8940),
    ("Forge Athletics", "Baner", "Pune", 18.5590, 73.7868),
    ("Coastline CrossFit", "Gachibowli", "Hyderabad", 17.4401, 78.3489),
]

# (username, full name, gym index or None, xp, streak, last check-in days ago)
DEMO_USERS = [
    ("aarav_lifts", "Aarav Mehta", 0, 9850, 41, 0),
    ("priya_runs", "Priya Nair", 2, 8720, 33, 0),
    ("kabir_deadlifts", "Kabir Singh", 4, 7930, 28, 1),
    ("ananya_yoga", "Ananya Iyer", 1, 7410, 25, 0),
    ("rohan_benchpress", "Rohan Gupta", 0, 6880, 19, 0),
    ("meera_cardio", "Meera Joshi", 9, 6320, 22, 1),
    ("vikram_beast", "Vikram Rao", 3, 5990, 14, 0),
    ("isha_squats", "Isha Kapoor", 7, 5470, 17, 0),
    ("arjun_crossfit", "Arjun Reddy", 11, 5020, 12, 1),
    ("sneha_strong", "Sneha Patil", 10, 4680, 9, 0),
    ("dev_hypertrophy", "Dev Malhotra", 5, 4310, 11, 0),
    ("tara_marathon", "Tara Menon", 2, 3990, 8, 1),
    ("nikhil_gains", "Nikhil Verma", 8, 3640, 6, 0),
    ("zoya_pilates", "Zoya Khan", 7, 3280, 10, 0),
    ("aditya_iron", "Aditya Sharma", 6, 2950, 5, 1),
    ("kavya_kettlebell", "Kavya Pillai", 1, 2610, 7, 0),
    ("siddharth_sprint", "Siddharth Bose", 4, 2240, 4, 0),
    ("riya_mobility", "Riya Desai", 9, 1890, 3, 1),
    ("farhan_fit", "Farhan Ali", 0, 1530, 2, 0),
    ("pooja_powerlifts", "Pooja Hegde", 3, 1180, 3, 0),
    ("yash_calisthenics", "Yash Thakur", 10, 860, 1, 0),
    ("nisha_newbie", "Nisha Agarwal", 2, 420, 1, 0),
    ("manav_morningrun", "Manav Chopra", None, 310, 0, 5),
    ("lata_lunges", "Lata Krishnan", 11, 150, 0, 9),
]

# (name, category, description, member usernames by index into DEMO_USERS)
DEMO_COMMUNITIES = [
    ("Bengaluru Barbell Club", "Powerlifting",
     "Squat, bench and deadlift crew in Bengaluru. Share PRs, form checks and meet plans.",
     [0, 4, 6, 18, 19, 15]),
    ("Sunrise Runners", "Running",
     "Early morning runs, weekend long runs and race training. All paces welcome.",
     [1, 11, 16, 22, 5]),
    ("WOD Warriors", "CrossFit",
     "Daily WODs, benchmark workouts and scaling tips. Post your times and cheer each other on.",
     [8, 13, 9, 23, 6]),
    ("Desk to Deadlift", "General Fitness",
     "For people with desk jobs getting strong after work. Short, effective workouts and habit tips.",
     [10, 12, 14, 20, 21, 3, 0]),
    ("Mobility Mondays", "Yoga & Mobility",
     "Weekly mobility routines, yoga flows and stretching for better lifts and fewer aches.",
     [3, 13, 17, 15, 1]),
    ("Plant-Powered Apes", "General Fitness",
     "Vegetarian and vegan athletes sharing high-protein meals, recipes and progress.",
     [3, 5, 17, 21]),
    ("Delhi Deadlift Society", "Powerlifting",
     "Delhi NCR lifters training heavy. Meet-ups at member gyms and monthly PR days.",
     [2, 10, 14, 16]),
    ("Couch to 5K", "Running",
     "Brand new to running? Follow a 9-week plan with people starting at the same point.",
     [21, 22, 11, 7]),
]

# (title, description, days, xp reward, participants as (user index, days done))
DEMO_CHALLENGES = [
    ("10K Steps Daily", "Walk at least 10,000 steps every day. Log each day with a check-in.", 21, 300,
     [(1, 15), (11, 12), (21, 4), (22, 2), (5, 18)]),
    ("Push-up Ladder", "Add one push-up a day, starting at 10. Finish at 40 in a row.", 30, 450,
     [(0, 22), (6, 14), (20, 9), (12, 6)]),
    ("No Added Sugar Month", "Cut added sugar for 30 days. Check in each day you stay clean.", 30, 400,
     [(3, 27), (5, 19), (17, 11), (13, 8), (9, 24)]),
    ("Squat Every Day", "Do at least one set of squats every day, any weight, any variation.", 14, 220,
     [(4, 10), (19, 7), (18, 3), (7, 12)]),
    ("Morning Mobility", "Ten minutes of mobility before breakfast, every day for two weeks.", 14, 180,
     [(17, 13), (15, 9), (3, 14), (23, 1)]),
]

_DEMO_CHALLENGE_TEXT = {c[0]: c[1] for c in DEMO_CHALLENGES}

DEFAULT_CHALLENGE_PARTICIPANTS = {
    "7-Day Kickstart": [(21, 5), (22, 3), (20, 6), (23, 1)],
    "14-Day Momentum": [(12, 9), (14, 11), (16, 4)],
    "30-Day Consistency": [(0, 27), (2, 21), (8, 16), (10, 12)],
}

# (author index, hours ago, text, check-in metadata or None)
DEMO_POSTS = [
    (0, 3, "New deadlift PR today: 200 kg for a single. Six months ago 160 felt heavy. Keep showing up!", None),
    (1, 6, "Easy 8 km recovery run along the lake this morning. Legs finally feel fresh again.", None),
    (3, 10, "Mobility tip: 2 minutes in a deep squat hold before every leg day. Your hips will thank you.", None),
    (6, 20, "Checked in: heavy back day, 60 minutes.", {"streak": 14, "xp": 50}),
    (8, 26, "Fran in 4:12. Thrusters still hurt as much as the first time.", None),
    (11, 30, "Signed up for my first half marathon in February. Who else is racing?", None),
    (4, 44, "Bench finally moved past 100 kg. Paused reps and patience did it.", None),
    (21, 52, "Week 2 of Couch to 5K done. Ran 90 seconds without stopping, which felt impossible last week.", None),
    (13, 70, "Pilates plus lifting has fixed my lower back pain. Highly recommend mixing them.", None),
    (9, 96, "Meal prep Sunday: paneer bhurji, dal and rice for the week. 140 g protein a day sorted.", None),
]


def _demo_email(username: str) -> str:
    return f"{username}@{DEMO_EMAIL_DOMAIN}"


def _is_demo(user: Optional[User]) -> bool:
    """A demo athlete has the reserved email domain AND the demo flag the seed sets.
    Registration refuses that domain, so a real account can't be mistaken for one."""
    return (
        user is not None
        and user.email.endswith(f"@{DEMO_EMAIL_DOMAIN}")
        and (user.settings or {}).get(DEMO_SETTING) is True
    )


async def _demo_user_ids(db: AsyncSession) -> list:
    rows = (await db.execute(
        select(User).where(User.email.like(f"%@{DEMO_EMAIL_DOMAIN}"))
    )).scalars().all()
    return [u.id for u in rows if _is_demo(u)]


def _seeded_challenge(challenge: Challenge) -> bool:
    """True only for a challenge the seed itself made (same text, no creator)."""
    return challenge.creator_id is None and challenge.description == _DEMO_CHALLENGE_TEXT.get(challenge.title)


async def _seed_gyms(db: AsyncSession) -> list:
    gyms = []
    for name, area, city, lat, lon in DEMO_GYMS:
        name_key, city_key = name.lower(), city.lower()
        gym = (await db.execute(
            select(Gym).where((Gym.name_key == name_key) & (Gym.city_key == city_key))
        )).scalars().first()
        if gym is None:
            gym = Gym(name=name, area=area, city=city, latitude=lat, longitude=lon,
                      name_key=name_key, city_key=city_key)
            db.add(gym)
            await db.flush()
        gyms.append(gym)
    return gyms


async def _seed_users(db: AsyncSession, gyms: list) -> list:
    """Returns one entry per DEMO_USERS row: the demo User, or None if the username is taken."""
    usernames = [u[0] for u in DEMO_USERS]
    existing = {
        u.username: u for u in
        (await db.execute(select(User).where(User.username.in_(usernames)))).scalars().all()
    }
    # One unguessable password shared by every demo account: nobody can sign in as them.
    locked_hash = None
    users = []
    today = date.today()
    for username, full_name, gym_index, xp, streak, days_ago in DEMO_USERS:
        user = existing.get(username)
        if user is not None:
            # A real person already has this username: leave them alone.
            users.append(user if _is_demo(user) else None)
            continue
        if locked_hash is None:
            locked_hash = get_password_hash(secrets.token_urlsafe(32))
        gym = gyms[gym_index] if gym_index is not None else None
        user = User(
            email=_demo_email(username),
            username=username,
            full_name=full_name,
            hashed_password=locked_hash,
            xp=xp,
            level=xp // XP_PER_LEVEL + 1,
            current_streak=streak,
            last_checkin=today - timedelta(days=days_ago) if streak or days_ago else None,
            gym_id=gym.id if gym else None,
            gym_name=f"{gym.name}, {gym.area}" if gym else None,
            settings={"notifications": False, "privacy": False, DEMO_SETTING: True},
        )
        db.add(user)
        users.append(user)
    await db.flush()
    return users


async def _seed_communities(db: AsyncSession, users: list) -> None:
    for name, category, description, member_idx in DEMO_COMMUNITIES:
        community = (await db.execute(select(Community).where(Community.name == name))).scalars().first()
        if community is not None:
            continue  # exists already (maybe edited by an admin); don't touch it
        community = Community(name=name, category=category, description=description)
        db.add(community)
        await db.flush()
        for pos, idx in enumerate(member_idx):
            if users[idx] is None:
                continue
            db.add(CommunityMember(
                community_id=community.id, user_id=users[idx].id,
                role="admin" if pos == 0 else "member",
            ))


async def _add_participants(db: AsyncSession, challenge: Challenge, users: list, rows) -> None:
    joined = set((await db.execute(
        select(UserChallenge.user_id).where(UserChallenge.challenge_id == challenge.id)
    )).scalars().all())
    for idx, days_done in rows:
        user = users[idx]
        if user is None or user.id in joined:
            continue
        db.add(UserChallenge(
            user_id=user.id, challenge_id=challenge.id,
            progress_days=min(days_done, challenge.total_days),
            is_completed=days_done >= challenge.total_days,
        ))


async def _seed_challenges(db: AsyncSession, users: list) -> None:
    for title, description, days, xp, participants in DEMO_CHALLENGES:
        challenge = (await db.execute(select(Challenge).where(Challenge.title == title))).scalars().first()
        if challenge is None:
            challenge = Challenge(title=title, description=description, total_days=days,
                                  xp_reward=xp, is_global=True)
            db.add(challenge)
            await db.flush()
        elif not _seeded_challenge(challenge):
            continue  # a real user's challenge with the same title: leave it alone
        await _add_participants(db, challenge, users, participants)

    for title, participants in DEFAULT_CHALLENGE_PARTICIPANTS.items():
        challenge = (await db.execute(select(Challenge).where(Challenge.title == title))).scalars().first()
        if challenge is not None:
            await _add_participants(db, challenge, users, participants)


async def _seed_posts(db: AsyncSession, users: list) -> None:
    demo_ids = [u.id for u in users if _is_demo(u)]
    if not demo_ids:
        return
    has_posts = (await db.execute(select(Post.id).where(Post.user_id.in_(demo_ids)).limit(1))).first()
    if has_posts:
        return
    now = datetime.now(timezone.utc)
    for idx, hours_ago, text, checkin in DEMO_POSTS:
        user = users[idx]
        if user is None or user.id not in demo_ids:
            continue
        when = now - timedelta(hours=hours_ago)
        db.add(Post(
            user_id=user.id, content=text,
            post_type="check_in" if checkin else "regular",
            post_metadata=checkin, created_at=when, updated_at=when,
        ))


async def seed_demo_data(db: AsyncSession) -> None:
    """Add any missing demo data. Never fails start-up: errors are logged and rolled back."""
    try:
        gyms = await _seed_gyms(db)
        users = await _seed_users(db, gyms)
        await _seed_communities(db, users)
        await _seed_challenges(db, users)
        await _seed_posts(db, users)
        await db.commit()
    except IntegrityError:
        # Usually another worker seeding at the same moment. Logged in case it's
        # something else (like a demo username clash) that would repeat every start.
        await db.rollback()
        logger.info("Demo data not added (already being added, or a name clash)", exc_info=True)
    except Exception:
        await db.rollback()
        logger.exception("Could not add demo data")


async def remove_demo_data(db: AsyncSession) -> dict:
    """Delete demo athletes (their posts, memberships and challenge progress go with them),
    and the demo communities, challenges and gyms that no real user is part of."""
    removed = {}
    demo_ids = await _demo_user_ids(db)
    if demo_ids:
        for model in (Post, CommunityMember, UserChallenge):
            await db.execute(delete(model).where(model.user_id.in_(demo_ids)))
        await db.execute(delete(User).where(User.id.in_(demo_ids)))
    removed["users"] = len(demo_ids)

    # Only what the seed itself made: same name AND same text, and nobody left in it.
    # A real community or challenge that happens to share a name is never deleted.
    empty_communities = select(Community.id).where(
        or_(*[(Community.name == c[0]) & (Community.description == c[2]) for c in DEMO_COMMUNITIES])
        & ~Community.id.in_(select(CommunityMember.community_id))
    )
    res = await db.execute(delete(Community).where(Community.id.in_(empty_communities)))
    removed["communities"] = res.rowcount or 0

    empty_challenges = select(Challenge.id).where(
        or_(*[(Challenge.title == c[0]) & (Challenge.description == c[1]) for c in DEMO_CHALLENGES])
        & Challenge.creator_id.is_(None)
        & ~Challenge.id.in_(select(UserChallenge.challenge_id))
    )
    res = await db.execute(delete(Challenge).where(Challenge.id.in_(empty_challenges)))
    removed["challenges"] = res.rowcount or 0

    # Seeded gyms carry the seed's exact area and coordinates and no address.
    used = select(User.gym_id).where(User.gym_id.isnot(None))
    res = await db.execute(delete(Gym).where(
        or_(*[
            (Gym.name_key == name.lower()) & (Gym.city_key == city.lower()) & (Gym.area == area)
            & (Gym.latitude == lat) & (Gym.longitude == lon)
            for name, area, city, lat, lon in DEMO_GYMS
        ])
        & Gym.address.is_(None) & ~Gym.id.in_(used)
    ))
    removed["gyms"] = res.rowcount or 0
    await db.commit()
    return removed
