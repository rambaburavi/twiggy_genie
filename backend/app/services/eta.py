"""Delivery ETA calculation using Haversine distance and city-centre fallbacks."""

import math
from app.config import get_settings

CITY_CENTERS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
}

DEFAULT_COORDS = (20.5937, 78.9629)


def resolve_user_coordinates(
    user_lat: float | None,
    user_lng: float | None,
    city: str | None,
) -> tuple[float, float]:
    """Return user coordinates or deterministic city-centre fallback."""
    if user_lat is not None and user_lng is not None:
        return float(user_lat), float(user_lng)
    if city:
        coords = CITY_CENTERS.get(city.strip().lower())
        if coords is not None:
            return coords
    return DEFAULT_COORDS


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in kilometers between two lat/lng points."""
    earth_radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return earth_radius_km * c


def calculate_eta_minutes(
    prep_minutes: int,
    restaurant_lat: float,
    restaurant_lng: float,
    user_lat: float | None,
    user_lng: float | None,
    user_city: str | None,
) -> int:
    """Calculate total delivery ETA: prep_minutes + dispatch overhead + travel time.

    Assumes 24 km/h average urban delivery speed plus 8 minutes rider dispatch/handoff.
    """
    settings = get_settings()
    dest_lat, dest_lng = resolve_user_coordinates(user_lat, user_lng, user_city)
    distance_km = haversine_km(restaurant_lat, restaurant_lng, dest_lat, dest_lng)
    # Cap fallback cross-city distance if user city differs from restaurant city
    travel_minutes = math.ceil((distance_km / settings.delivery_speed_kmph) * 60.0)
    return int(prep_minutes) + settings.delivery_base_minutes + travel_minutes
