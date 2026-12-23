"""Server-side security guardrails for diet, allergens, budget, and confirmation integrity."""

import hashlib
import json
from typing import Iterable

from app.models.dish import Dish


def is_dish_allowed_for_diet(dish: Dish, diet: str) -> bool:
    """Enforce diet rules in backend logic.

    - veg: only veg
    - jain: only veg AND jain_friendly == True
    - eggetarian: veg or egg
    - nonveg: veg, egg, or nonveg
    """
    d = (diet or "").strip().lower()
    v = (dish.veg_type or "").strip().lower()
    if d == "veg":
        return v == "veg"
    if d == "jain":
        return v == "veg" and bool(dish.jain_friendly)
    if d == "eggetarian":
        return v in ("veg", "egg")
    if d == "nonveg":
        return v in ("veg", "egg", "nonveg")
    return False


def get_blocked_allergens(
    dish: Dish,
    user_allergens: Iterable[str],
    extra_excluded: Iterable[str] | None = None,
) -> list[str]:
    """Return matching blocked allergens (case-insensitive).

    Fails safely if dish.allergens is None (missing/uncertain allergen metadata).
    """
    blocked = {a.strip().lower() for a in user_allergens if a and a.strip()}
    if extra_excluded:
        blocked.update(a.strip().lower() for a in extra_excluded if a and a.strip())

    if not blocked:
        return []

    if dish.allergens is None:
        return ["unknown_allergen_metadata"]

    dish_allergens = {str(a).strip().lower() for a in dish.allergens if str(a).strip()}
    return sorted(blocked.intersection(dish_allergens))


def is_dish_safe_for_user(
    dish: Dish,
    diet: str,
    user_allergens: Iterable[str],
    extra_excluded: Iterable[str] | None = None,
) -> tuple[bool, list[str]]:
    """Return (is_safe, list_of_violation_reasons)."""
    reasons: list[str] = []
    if not is_dish_allowed_for_diet(dish, diet):
        reasons.append(f"Violates '{diet}' diet (dish is '{dish.veg_type}', jain_friendly={dish.jain_friendly})")
    matched_allergens = get_blocked_allergens(dish, user_allergens, extra_excluded)
    if matched_allergens:
        reasons.append(f"Contains blocked allergen(s): {', '.join(matched_allergens)}")
    return len(reasons) == 0, reasons


def compute_cart_hash(user_id: int, restaurant_id: str, items: list[dict]) -> str:
    """Compute a deterministic SHA-256 hash of the user's cart contents."""
    canonical = {
        "user_id": user_id,
        "restaurant_id": restaurant_id,
        "items": sorted(
            [
                {
                    "dish_id": str(item["dish_id"]),
                    "quantity": int(item["quantity"]),
                    "unit_price": int(item["unit_price"]),
                }
                for item in items
            ],
            key=lambda x: x["dish_id"],
        ),
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
