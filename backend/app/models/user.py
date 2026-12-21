from sqlalchemy import Column, Integer, String, Float, JSON, Date, DateTime, Boolean, ForeignKey
from sqlalchemy.sql import func
from app.core.database import Base
from app.core.dates import streak_is_alive

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    email = Column(String, unique=True, index=True, nullable=False)
    username = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    full_name = Column(String, nullable=False)
    
    avatar_url = Column(String, nullable=True)
    level = Column(Integer, default=1, nullable=False)
    xp = Column(Integer, default=0, nullable=False, index=True)  # leaderboard order
    
    current_streak = Column(Integer, default=0, nullable=False)
    last_checkin = Column(Date, nullable=True)
    
    gym_name = Column(String, nullable=True)  # copy of the chosen gym's name, for display
    gym_id = Column(Integer, ForeignKey("gyms.id", ondelete="SET NULL"), nullable=True, index=True)
    # No longer written or shown: Nearby works from gyms now. Kept so old rows stay readable.
    location_lat = Column(Float, nullable=True)
    location_lon = Column(Float, nullable=True)
    # When the location was last saved; Nearby ignores locations older than a week.
    location_updated_at = Column(DateTime(timezone=True), nullable=True)
    
    settings = Column(JSON, default=dict, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    @property
    def active_streak(self) -> int:
        """The streak as it stands today: 0 once a day has been missed."""
        return self.current_streak if streak_is_alive(self.last_checkin) else 0
