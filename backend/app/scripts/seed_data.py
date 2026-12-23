"""Reproducible seed script for Twiggy Genie dataset (120 restaurants, 3,000 dishes)."""

import json
from pathlib import Path
from sqlalchemy.orm import Session

from app.config import DATASET_DIR
from app.database import Base, SessionLocal, engine
from app.models.dish import Dish
from app.models.restaurant import Restaurant


def seed_database(db: Session | None = None, dataset_dir: Path = DATASET_DIR, force: bool = False) -> tuple[int, int]:
    """Import restaurants.json and dishes.json into the database, preserving all IDs.

    Returns (restaurants_count, dishes_count).
    """
    Base.metadata.create_all(bind=engine)
    own_session = db is None
    session = db or SessionLocal()
    try:
        existing_restaurants = session.query(Restaurant).count()
        existing_dishes = session.query(Dish).count()
        if existing_restaurants == 120 and existing_dishes == 3000 and not force:
            return existing_restaurants, existing_dishes

        restaurants_path = dataset_dir / "restaurants.json"
        dishes_path = dataset_dir / "dishes.json"

        with restaurants_path.open("r", encoding="utf-8") as f:
            restaurants_data = json.load(f)
        with dishes_path.open("r", encoding="utf-8") as f:
            dishes_data = json.load(f)

        if force:
            session.query(Dish).delete()
            session.query(Restaurant).delete()
            session.flush()

        existing_r_ids = {row[0] for row in session.query(Restaurant.id).all()}
        for item in restaurants_data:
            if item["id"] in existing_r_ids:
                continue
            session.add(
                Restaurant(
                    id=item["id"],
                    name=item["name"],
                    city=item["city"],
                    cuisine=item["cuisine"],
                    description=item.get("description", ""),
                    lat=float(item["lat"]),
                    lng=float(item["lng"]),
                    rating=float(item["rating"]),
                    open_hours=item["open_hours"],
                    is_open=bool(item["is_open"]),
                    price_band=int(item["price_band"]),
                )
            )
        session.flush()

        existing_d_ids = {row[0] for row in session.query(Dish.id).all()}
        for item in dishes_data:
            if item["id"] in existing_d_ids:
                continue
            allergens = item.get("allergens")
            normalized_allergens = [str(a).strip().lower() for a in allergens] if isinstance(allergens, list) else None
            session.add(
                Dish(
                    id=item["id"],
                    restaurant_id=item["restaurant_id"],
                    name=item["name"],
                    veg_type=str(item["veg_type"]).strip().lower(),
                    jain_friendly=bool(item["jain_friendly"]),
                    spice_level=int(item["spice_level"]),
                    allergens=normalized_allergens,
                    price=int(item["price"]),
                    prep_minutes=int(item["prep_minutes"]),
                    rating=float(item["rating"]),
                )
            )

        session.commit()
        return session.query(Restaurant).count(), session.query(Dish).count()
    finally:
        if own_session:
            session.close()


if __name__ == "__main__":
    r_count, d_count = seed_database(force=False)
    print(f"Seeded Twiggy Genie database: {r_count} restaurants, {d_count} dishes.")
