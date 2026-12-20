from datetime import timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import case, update
from sqlalchemy.future import select
from app.models.checkin import CheckIn
from app.models.user import User
from app.models.post import Post
from app.schemas.checkin import CheckInCreate
from app.core.errors import BadRequestException
from app.services.xp import award_xp
from app.core.dates import resolve_checkin_date

class CheckInService:
    @staticmethod
    async def log_checkin(db: AsyncSession, user: User, checkin_in: CheckInCreate) -> CheckIn:
        # The user's own calendar day (sent by the browser), not the server's.
        today = resolve_checkin_date(checkin_in.local_date)
        yesterday = today - timedelta(days=1)

        # Claim today's check-in with one conditional UPDATE. Only one request per day can
        # match the WHERE clause, so concurrent requests can't log (or reward) twice.
        claim = await db.execute(
            update(User)
            .where(
                (User.id == user.id)
                # "<" rather than "!=": a date earlier than the last check-in (e.g. after
                # travelling west) must not count as a new day.
                & ((User.last_checkin.is_(None)) | (User.last_checkin < today))
            )
            .values(
                current_streak=case(
                    (User.last_checkin == yesterday, User.current_streak + 1),
                    else_=1,
                ),
                last_checkin=today,
            )
        )
        if claim.rowcount != 1:
            await db.rollback()
            raise BadRequestException("You have already logged a workout check-in today!")

        xp_earned = 200
        old_level = user.level
        await award_xp(db, user.id, xp_earned)
        await db.flush()
        await db.refresh(user)
        level_up = user.level > old_level

        # Create CheckIn log
        db_checkin = CheckIn(
            user_id=user.id,
            logged_at=today,
            duration_minutes=checkin_in.duration_minutes,
            intensity=checkin_in.intensity,
            notes=checkin_in.notes
        )
        db.add(db_checkin)
        
        # Automatically generate a social post about the workout check-in
        post_content = f"Logged a {checkin_in.duration_minutes}-minute {checkin_in.intensity} intensity workout! 💪"
        if checkin_in.notes:
            post_content += f"\nNotes: {checkin_in.notes}"
            
        metadata = {
            "checkin_id": None, # Will fill after saving or just dummy
            "duration": checkin_in.duration_minutes,
            "intensity": checkin_in.intensity,
            "streak": user.current_streak,
            "xp_gained": xp_earned,
            "level_up": level_up
        }
        
        db_post = Post(
            user_id=user.id,
            content=post_content,
            post_type="check_in",
            post_metadata=metadata
        )
        db.add(db_post)
        
        await db.commit()
        await db.refresh(db_checkin)
        await db.refresh(user)
        
        # Link checkin_id in post metadata
        db_post.post_metadata = {**metadata, "checkin_id": db_checkin.id}
        db.add(db_post)
        await db.commit()

        # Joined challenges advance from check-ins, so update them now.
        from app.services.challenge import ChallengeService
        completed = await ChallengeService.refresh_active_challenges(db, user.id)
        await db.refresh(db_checkin)
        await db.refresh(user)
        db_checkin.completed_challenges = completed  # plain attribute, read by CheckInOut
        return db_checkin
