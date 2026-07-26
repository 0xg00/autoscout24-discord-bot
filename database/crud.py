from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from database.models import Filter, CarSeen
from utils.logger import setup_logger

logger = setup_logger("CRUD")


def create_filter(db: Session, user_id: str, channel_id: str, name: str, params: dict):
    db_filter = Filter(
        user_id=user_id,
        channel_id=channel_id,
        name=name,
        brand=params.get("brand"),
        model=params.get("model"),
        price_min=params.get("price_min"),
        price_max=params.get("price_max"),
        year_min=params.get("year_min"),
        year_max=params.get("year_max"),
        km_max=params.get("km_max"),
        raw_url=params.get("url_autoscout"),
        raw_url_mobilede=params.get("url_mobilede"),
        is_active=True
    )
    db.add(db_filter)
    db.commit()
    db.refresh(db_filter)
    return db_filter


def get_active_filters(db: Session):
    return db.query(Filter).filter(Filter.is_active == True).all()


def get_user_filters(db: Session, user_id: str):
    return db.query(Filter).filter(Filter.user_id == user_id).all()


def delete_filter(db: Session, filter_id: int, user_id: str):
    db_filter = db.query(Filter).filter(
        Filter.id == filter_id, Filter.user_id == user_id
    ).first()
    if db_filter:
        channel_id = db_filter.channel_id
        # Limpiar cars_seen asociados para no dejar datos huérfanos
        deleted_count = db.query(CarSeen).filter(
            CarSeen.filter_id == filter_id
        ).delete()
        logger.info(f"Deleted {deleted_count} cars_seen entries for filter {filter_id}")
        db.delete(db_filter)
        db.commit()
        return channel_id
    return None


def pause_filter(db: Session, filter_id: int, user_id: str):
    db_filter = db.query(Filter).filter(
        Filter.id == filter_id, Filter.user_id == user_id
    ).first()
    if db_filter:
        db_filter.is_active = False
        db.commit()
        return True
    return False


def resume_filter(db: Session, filter_id: int, user_id: str):
    db_filter = db.query(Filter).filter(
        Filter.id == filter_id, Filter.user_id == user_id
    ).first()
    if db_filter:
        db_filter.is_active = True
        db.commit()
        return True
    return False


def is_car_seen(db: Session, platform: str, car_id: str, filter_id: int):
    return db.query(CarSeen).filter(
        CarSeen.platform == platform,
        CarSeen.car_id == car_id,
        CarSeen.filter_id == filter_id
    ).first() is not None


def mark_car_seen(db: Session, platform: str, car_id: str, filter_id: int):
    """Mark a car as seen. Handles duplicates gracefully via UniqueConstraint."""
    car = CarSeen(platform=platform, car_id=car_id, filter_id=filter_id)
    try:
        db.add(car)
        db.commit()
    except IntegrityError:
        db.rollback()
        logger.debug(f"Car {car_id} on {platform} already seen for filter {filter_id}")
