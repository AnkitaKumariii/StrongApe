from sqlalchemy import Column, DateTime, Float, Integer, String, UniqueConstraint
from sqlalchemy.sql import func

from app.core.database import Base


class Gym(Base):
    """A gym people can say they train at. Nearby Apes is built on gyms, not on user locations.

    The coordinates are the gym's own public address (optional), never a user's position.
    """
    __tablename__ = "gyms"
    __table_args__ = (UniqueConstraint("name_key", "city_key", name="uq_gyms_name_city"),)

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String, nullable=False)
    area = Column(String, nullable=False, default="")
    city = Column(String, nullable=False)
    address = Column(String, nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    # Lower-cased copies, so "Iron Temple" and "iron temple" in one city are the same gym.
    name_key = Column(String, nullable=False)
    city_key = Column(String, nullable=False, index=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
