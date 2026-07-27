from sqlalchemy import Column, Integer, String, Boolean, DateTime, UniqueConstraint
from database import Base
import datetime


class Filter(Base):
    __tablename__ = "filters"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String, index=True)
    channel_id = Column(String, index=True)
    name = Column(String)

    # Basic parameters
    brand = Column(String, nullable=True)
    model = Column(String, nullable=True)
    price_min = Column(Integer, nullable=True)
    price_max = Column(Integer, nullable=True)
    year_min = Column(Integer, nullable=True)
    year_max = Column(Integer, nullable=True)
    km_max = Column(Integer, nullable=True)

    # Can be a raw URL instead of individual parameters
    raw_url = Column(String, nullable=True)           # AutoScout24
    raw_url_mobilede = Column(String, nullable=True)  # Mobile.de

    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))


class CarSeen(Base):
    __tablename__ = "cars_seen"
    __table_args__ = (
        UniqueConstraint('platform', 'car_id', 'filter_id', name='uix_car_platform_filter'),
    )
    id = Column(Integer, primary_key=True, index=True)
    platform = Column(String, index=True)  # "autoscout" or "mobilede"
    car_id = Column(String, index=True)
    filter_id = Column(Integer, index=True)
    seen_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))
