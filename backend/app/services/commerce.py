"""Shared commerce service used by REST API, MCP server, and Genie AI agent."""

from datetime import datetime, timedelta, timezone
import secrets
import uuid

from sqlalchemy.orm import Session

from app.models.cart import CartItem, OrderConfirmation
from app.models.dish import Dish
from app.models.order import Order
from app.models.restaurant import Restaurant
from app.models.user import User
from app.schemas.commerce import (
    CartItemOut,
    CartOut,
    DishOut,
    MenuOut,
    OrderOut,
    OrderPreviewOut,
    RestaurantSummaryOut,
)
from app.services.eta import calculate_eta_minutes, resolve_user_coordinates
from app.services.guardrails import (
    compute_cart_hash,
    is_dish_safe_for_user,
)

CANCELLABLE_STATUSES = {"PLACED", "ACCEPTED"}
ORDER_PIPELINE = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
CONFIRMATION_TTL_MINUTES = 10
HIGH_VALUE_THRESHOLD_INR = 2000


class CommerceError(Exception):
    """Domain error raised by commerce services with HTTP-compatible status code."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _invalidate_user_confirmations(db: Session, user_id: int) -> None:
    """Invalidate all unused confirmations for a user when their cart changes."""
    db.query(OrderConfirmation).filter(
        OrderConfirmation.user_id == user_id,
        OrderConfirmation.used.is_(False),
        OrderConfirmation.invalidated.is_(False),
    ).update({"invalidated": True}, synchronize_session=False)


def _dish_to_out(
    dish: Dish,
    restaurant: Restaurant,
    user: User,
    extra_excluded: list[str] | None = None,
) -> DishOut:
    eta = calculate_eta_minutes(
        dish.prep_minutes,
        restaurant.lat,
        restaurant.lng,
        user.lat,
        user.lng,
        user.city,
    )
    safe, reasons = is_dish_safe_for_user(dish, user.diet, user.allergens, extra_excluded)
    return DishOut(
        id=dish.id,
        restaurant_id=dish.restaurant_id,
        name=dish.name,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=list(dish.allergens) if dish.allergens is not None else [],
        price=dish.price,
        prep_minutes=dish.prep_minutes,
        rating=dish.rating,
        eta_minutes=eta,
        is_safe=safe,
        safety_reasons=reasons,
    )


def search_restaurants(
    db: Session,
    user: User,
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    veg_type: str | None = None,
    jain_friendly: bool | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    spice_level: int | None = None,
    min_spice_level: int | None = None,
    exclude_allergens: list[str] | None = None,
    max_eta_minutes: int | None = None,
    only_open: bool = True,
    limit: int = 20,
) -> list[RestaurantSummaryOut]:
    """Search restaurants and filter by dish-level constraints, ETA, and user safety rules."""
    q = db.query(Restaurant)
    if city:
        q = q.filter(Restaurant.city.ilike(city.strip()))
    if cuisine:
        q = q.filter(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if min_rating is not None:
        q = q.filter(Restaurant.rating >= min_rating)
    if only_open:
        q = q.filter(Restaurant.is_open.is_(True))

    restaurants = q.order_by(Restaurant.rating.desc()).all()
    query_lower = query.strip().lower() if query and query.strip() else None

    results: list[RestaurantSummaryOut] = []
    for rest in restaurants:
        dishes = db.query(Dish).filter(Dish.restaurant_id == rest.id).all()
        rest_matches_query = (
            query_lower is None
            or query_lower in rest.name.lower()
            or query_lower in rest.cuisine.lower()
        )

        safe_matching_dishes: list[DishOut] = []
        for dish in dishes:
            safe, _ = is_dish_safe_for_user(dish, user.diet, user.allergens, exclude_allergens)
            if not safe:
                continue
            if veg_type and dish.veg_type.lower() != veg_type.strip().lower():
                continue
            if jain_friendly is True and not dish.jain_friendly:
                continue
            if max_price is not None and dish.price > max_price:
                continue
            if spice_level is not None and dish.spice_level != spice_level:
                continue
            if min_spice_level is not None and dish.spice_level < min_spice_level:
                continue
            if query_lower and not rest_matches_query and query_lower not in dish.name.lower():
                continue

            dish_out = _dish_to_out(dish, rest, user, exclude_allergens)
            if max_eta_minutes is not None and dish_out.eta_minutes > max_eta_minutes:
                continue
            safe_matching_dishes.append(dish_out)

        if not safe_matching_dishes:
            continue

        min_eta = min(d.eta_minutes for d in safe_matching_dishes)
        if max_eta_minutes is not None and min_eta > max_eta_minutes:
            continue

        safe_matching_dishes.sort(key=lambda d: (-d.rating, d.price))
        results.append(
            RestaurantSummaryOut(
                id=rest.id,
                name=rest.name,
                city=rest.city,
                cuisine=rest.cuisine,
                description=rest.description,
                lat=rest.lat,
                lng=rest.lng,
                rating=rest.rating,
                open_hours=rest.open_hours,
                is_open=rest.is_open,
                price_band=rest.price_band,
                eta_minutes=min_eta,
                matching_dishes_count=len(safe_matching_dishes),
                sample_dishes=safe_matching_dishes[:5],
            )
        )
        if len(results) >= limit:
            break

    return results


def get_restaurant_details(db: Session, user: User, restaurant_id: str) -> RestaurantSummaryOut:
    """Fetch a single restaurant's details with computed ETA."""
    rest = db.query(Restaurant).filter(Restaurant.id == restaurant_id.strip().upper()).first()
    if rest is None:
        raise CommerceError(f"Restaurant '{restaurant_id}' not found.", status_code=404)

    dishes = db.query(Dish).filter(Dish.restaurant_id == rest.id).all()
    min_prep = min((d.prep_minutes for d in dishes), default=15)
    eta = calculate_eta_minutes(min_prep, rest.lat, rest.lng, user.lat, user.lng, user.city)
    return RestaurantSummaryOut(
        id=rest.id,
        name=rest.name,
        city=rest.city,
        cuisine=rest.cuisine,
        description=rest.description,
        lat=rest.lat,
        lng=rest.lng,
        rating=rest.rating,
        open_hours=rest.open_hours,
        is_open=rest.is_open,
        price_band=rest.price_band,
        eta_minutes=eta,
        matching_dishes_count=len(dishes),
        sample_dishes=[],
    )


def get_menu(
    db: Session,
    user: User,
    restaurant_id: str,
    veg_type: str | None = None,
    jain_friendly: bool | None = None,
    max_price: int | None = None,
    spice_level: int | None = None,
    min_spice_level: int | None = None,
    exclude_allergens: list[str] | None = None,
    max_eta_minutes: int | None = None,
    include_unsafe: bool = False,
) -> MenuOut:
    """Retrieve a restaurant's menu filtered by user diet/allergen safety and optional filters."""
    rest_summary = get_restaurant_details(db, user, restaurant_id)
    rest = db.query(Restaurant).filter(Restaurant.id == rest_summary.id).first()
    assert rest is not None

    all_dishes = db.query(Dish).filter(Dish.restaurant_id == rest.id).order_by(Dish.rating.desc()).all()
    out_dishes: list[DishOut] = []
    filtered_out = 0

    for dish in all_dishes:
        dish_out = _dish_to_out(dish, rest, user, exclude_allergens)
        if not dish_out.is_safe and not include_unsafe:
            filtered_out += 1
            continue
        if veg_type and dish.veg_type.lower() != veg_type.strip().lower():
            continue
        if jain_friendly is True and not dish.jain_friendly:
            continue
        if max_price is not None and dish.price > max_price:
            continue
        if spice_level is not None and dish.spice_level != spice_level:
            continue
        if min_spice_level is not None and dish.spice_level < min_spice_level:
            continue
        if max_eta_minutes is not None and dish_out.eta_minutes > max_eta_minutes:
            continue
        out_dishes.append(dish_out)

    return MenuOut(restaurant=rest_summary, dishes=out_dishes, filtered_out_count=filtered_out)


def view_cart(db: Session, user: User) -> CartOut:
    """Return the authenticated user's current cart with price breakdown and ETA."""
    cart_rows = db.query(CartItem).filter(CartItem.user_id == user.id).all()
    if not cart_rows:
        return CartOut(user_id=user.id, budget_limit=user.default_budget)

    rest_id = cart_rows[0].restaurant_id
    rest = db.query(Restaurant).filter(Restaurant.id == rest_id).first()
    rest_name = rest.name if rest else rest_id

    items_out: list[CartItemOut] = []
    total_amount = 0
    total_qty = 0
    max_prep = 0

    for row in cart_rows:
        dish = db.query(Dish).filter(Dish.id == row.dish_id).first()
        if dish is None:
            continue
        line_total = dish.price * row.quantity
        total_amount += line_total
        total_qty += row.quantity
        max_prep = max(max_prep, dish.prep_minutes)
        items_out.append(
            CartItemOut(
                dish_id=dish.id,
                dish_name=dish.name,
                restaurant_id=dish.restaurant_id,
                restaurant_name=rest_name,
                quantity=row.quantity,
                unit_price=dish.price,
                line_total=line_total,
                veg_type=dish.veg_type,
                spice_level=dish.spice_level,
                allergens=list(dish.allergens) if dish.allergens is not None else [],
            )
        )

    eta = (
        calculate_eta_minutes(max_prep, rest.lat, rest.lng, user.lat, user.lng, user.city)
        if rest is not None and items_out
        else None
    )

    return CartOut(
        user_id=user.id,
        restaurant_id=rest_id,
        restaurant_name=rest_name,
        items=items_out,
        item_count=total_qty,
        total_amount=total_amount,
        budget_limit=user.default_budget,
        eta_minutes=eta,
    )


def add_to_cart(db: Session, user: User, dish_id: str, quantity: int = 1) -> CartOut:
    """Add a dish to the user's cart after enforcing all backend security guardrails."""
    if quantity < 1:
        raise CommerceError("Quantity must be at least 1.", status_code=400)

    normalized_dish_id = dish_id.strip().upper()
    dish = db.query(Dish).filter(Dish.id == normalized_dish_id).first()
    if dish is None:
        raise CommerceError(f"Dish '{dish_id}' not found.", status_code=404)

    rest = db.query(Restaurant).filter(Restaurant.id == dish.restaurant_id).first()
    if rest is None:
        raise CommerceError(f"Restaurant '{dish.restaurant_id}' not found.", status_code=404)

    if not rest.is_open:
        raise CommerceError(
            f"Restaurant '{rest.name}' ({rest.id}) is currently closed and cannot accept orders.",
            status_code=400,
        )

    safe, reasons = is_dish_safe_for_user(dish, user.diet, user.allergens)
    if not safe:
        raise CommerceError(
            f"Cannot add '{dish.name}' ({dish.id}): {'; '.join(reasons)}.",
            status_code=400,
        )

    existing_items = db.query(CartItem).filter(CartItem.user_id == user.id).all()
    if existing_items and any(item.restaurant_id != rest.id for item in existing_items):
        raise CommerceError(
            "Your cart contains items from another restaurant. Clear your cart before adding from a different restaurant.",
            status_code=409,
        )

    current_total = 0
    existing_row: CartItem | None = None
    for row in existing_items:
        d = db.query(Dish).filter(Dish.id == row.dish_id).first()
        if d:
            current_total += d.price * row.quantity
        if row.dish_id == dish.id:
            existing_row = row

    projected_total = current_total + (dish.price * quantity)
    if projected_total > user.default_budget:
        raise CommerceError(
            f"Adding {quantity}x '{dish.name}' (₹{dish.price * quantity}) brings cart total to ₹{projected_total}, "
            f"which exceeds your budget of ₹{user.default_budget}.",
            status_code=400,
        )

    if existing_row is not None:
        existing_row.quantity += quantity
    else:
        db.add(
            CartItem(
                user_id=user.id,
                restaurant_id=rest.id,
                dish_id=dish.id,
                quantity=quantity,
            )
        )

    _invalidate_user_confirmations(db, user.id)
    db.commit()
    return view_cart(db, user)


def update_cart_item(db: Session, user: User, dish_id: str, quantity: int) -> CartOut:
    """Update quantity of a dish in the user's cart (or remove if quantity == 0)."""
    normalized_dish_id = dish_id.strip().upper()
    row = (
        db.query(CartItem)
        .filter(CartItem.user_id == user.id, CartItem.dish_id == normalized_dish_id)
        .first()
    )
    if row is None:
        raise CommerceError(f"Dish '{dish_id}' is not in your cart.", status_code=404)

    if quantity <= 0:
        db.delete(row)
        _invalidate_user_confirmations(db, user.id)
        db.commit()
        return view_cart(db, user)

    dish = db.query(Dish).filter(Dish.id == row.dish_id).first()
    rest = db.query(Restaurant).filter(Restaurant.id == row.restaurant_id).first()
    if dish is None or rest is None:
        raise CommerceError("Dish or restaurant no longer exists.", status_code=404)
    if not rest.is_open:
        raise CommerceError(f"Restaurant '{rest.name}' is currently closed.", status_code=400)

    other_items = (
        db.query(CartItem)
        .filter(CartItem.user_id == user.id, CartItem.dish_id != normalized_dish_id)
        .all()
    )
    other_total = 0
    for other in other_items:
        d = db.query(Dish).filter(Dish.id == other.dish_id).first()
        if d:
            other_total += d.price * other.quantity

    projected_total = other_total + (dish.price * quantity)
    if projected_total > user.default_budget:
        raise CommerceError(
            f"Updating quantity to {quantity} brings cart total to ₹{projected_total}, "
            f"exceeding your budget of ₹{user.default_budget}.",
            status_code=400,
        )

    row.quantity = quantity
    _invalidate_user_confirmations(db, user.id)
    db.commit()
    return view_cart(db, user)


def remove_cart_item(db: Session, user: User, dish_id: str) -> CartOut:
    """Remove a dish from the user's cart."""
    return update_cart_item(db, user, dish_id, 0)


def clear_cart(db: Session, user: User) -> CartOut:
    """Remove all items from the user's cart."""
    db.query(CartItem).filter(CartItem.user_id == user.id).delete(synchronize_session=False)
    _invalidate_user_confirmations(db, user.id)
    db.commit()
    return view_cart(db, user)


def preview_order(db: Session, user: User) -> OrderPreviewOut:
    """Generate a single-use, cryptographically random confirmation ID bound to the user's current cart."""
    cart = view_cart(db, user)
    if not cart.items or not cart.restaurant_id:
        raise CommerceError("Your cart is empty. Add items before previewing an order.", status_code=400)

    rest = db.query(Restaurant).filter(Restaurant.id == cart.restaurant_id).first()
    if rest is None or not rest.is_open:
        raise CommerceError("The selected restaurant is currently closed and cannot accept orders.", status_code=400)

    for item in cart.items:
        dish = db.query(Dish).filter(Dish.id == item.dish_id).first()
        if dish is None:
            raise CommerceError(f"Dish '{item.dish_id}' is no longer available.", status_code=400)
        safe, reasons = is_dish_safe_for_user(dish, user.diet, user.allergens)
        if not safe:
            raise CommerceError(f"Cart item '{dish.name}' failed safety check: {'; '.join(reasons)}", status_code=400)

    if cart.total_amount > user.default_budget:
        raise CommerceError(
            f"Cart total ₹{cart.total_amount} exceeds your budget of ₹{user.default_budget}.",
            status_code=400,
        )

    snapshot = [item.model_dump() for item in cart.items]
    cart_hash = compute_cart_hash(user.id, cart.restaurant_id, snapshot)
    requires_high_value = cart.total_amount > HIGH_VALUE_THRESHOLD_INR
    expires_at = _utc_now() + timedelta(minutes=CONFIRMATION_TTL_MINUTES)
    confirmation_id = f"conf_{secrets.token_urlsafe(24)}"

    _invalidate_user_confirmations(db, user.id)
    db.add(
        OrderConfirmation(
            confirmation_id=confirmation_id,
            user_id=user.id,
            restaurant_id=cart.restaurant_id,
            cart_hash=cart_hash,
            cart_snapshot=snapshot,
            total_amount=cart.total_amount,
            eta_minutes=cart.eta_minutes or 30,
            requires_high_value_ack=requires_high_value,
            used=False,
            invalidated=False,
            expires_at=expires_at,
        )
    )
    db.commit()

    delivery_address = user.address.strip() if user.address.strip() else f"{user.city} City Centre"
    msg = (
        f"Order total is ₹{cart.total_amount} (above ₹{HIGH_VALUE_THRESHOLD_INR}). "
        "Please explicitly confirm this high-value order before placing."
        if requires_high_value
        else "Please confirm this order preview to place your order."
    )

    return OrderPreviewOut(
        confirmation_id=confirmation_id,
        restaurant_id=cart.restaurant_id,
        restaurant_name=cart.restaurant_name or rest.name,
        items=cart.items,
        total_amount=cart.total_amount,
        eta_minutes=cart.eta_minutes or 30,
        delivery_address=delivery_address,
        requires_high_value_ack=requires_high_value,
        expires_at=expires_at,
        message=msg,
    )


def place_order(
    db: Session,
    user: User,
    confirmation_id: str,
    high_value_confirmed: bool = False,
) -> OrderOut:
    """Place an order only after validating a fresh, single-use confirmation ID."""
    if not confirmation_id or not confirmation_id.strip():
        raise CommerceError("Missing confirmation_id. Call preview_order first.", status_code=400)

    conf = (
        db.query(OrderConfirmation)
        .filter(OrderConfirmation.confirmation_id == confirmation_id.strip())
        .first()
    )
    if conf is None:
        raise CommerceError("Invalid confirmation_id.", status_code=400)
    if conf.user_id != user.id:
        raise CommerceError("Confirmation ID does not belong to the authenticated user.", status_code=403)
    if conf.used:
        raise CommerceError("Confirmation ID has already been used.", status_code=400)
    if conf.invalidated:
        raise CommerceError("Confirmation ID was invalidated because the cart changed. Please preview again.", status_code=400)
    if _ensure_aware(conf.expires_at) < _utc_now():
        raise CommerceError("Confirmation ID has expired. Please preview your order again.", status_code=400)

    cart = view_cart(db, user)
    if not cart.items or not cart.restaurant_id:
        raise CommerceError("Your cart is empty.", status_code=400)

    current_snapshot = [item.model_dump() for item in cart.items]
    current_hash = compute_cart_hash(user.id, cart.restaurant_id, current_snapshot)
    if current_hash != conf.cart_hash or cart.total_amount != conf.total_amount:
        conf.invalidated = True
        db.commit()
        raise CommerceError("Cart was modified after preview. Please generate a fresh order preview.", status_code=400)

    if conf.requires_high_value_ack and not high_value_confirmed:
        raise CommerceError(
            f"Order total ₹{conf.total_amount} exceeds ₹{HIGH_VALUE_THRESHOLD_INR} and requires additional explicit confirmation (high_value_confirmed=true).",
            status_code=400,
        )

    rest = db.query(Restaurant).filter(Restaurant.id == cart.restaurant_id).first()
    if rest is None or not rest.is_open:
        raise CommerceError("Restaurant is closed and cannot accept orders.", status_code=400)

    for item in cart.items:
        dish = db.query(Dish).filter(Dish.id == item.dish_id).first()
        if dish is None:
            raise CommerceError(f"Dish '{item.dish_id}' no longer exists.", status_code=400)
        safe, reasons = is_dish_safe_for_user(dish, user.diet, user.allergens)
        if not safe:
            raise CommerceError(f"Dish '{dish.name}' violates safety rules: {'; '.join(reasons)}", status_code=400)

    if cart.total_amount > user.default_budget:
        raise CommerceError(
            f"Cart total ₹{cart.total_amount} exceeds your budget of ₹{user.default_budget}.",
            status_code=400,
        )

    dest_lat, dest_lng = resolve_user_coordinates(user.lat, user.lng, user.city)
    delivery_address = user.address.strip() if user.address.strip() else f"{user.city} City Centre"

    order = Order(
        id=f"ORD-{uuid.uuid4().hex[:8].upper()}",
        user_id=user.id,
        restaurant_id=rest.id,
        restaurant_name=rest.name,
        status="PLACED",
        items=current_snapshot,
        total_amount=cart.total_amount,
        eta_minutes=conf.eta_minutes,
        delivery_address=delivery_address,
        delivery_lat=dest_lat,
        delivery_lng=dest_lng,
        confirmation_id=conf.confirmation_id,
    )
    conf.used = True
    db.add(order)
    db.query(CartItem).filter(CartItem.user_id == user.id).delete(synchronize_session=False)
    db.commit()
    db.refresh(order)

    return OrderOut(
        id=order.id,
        user_id=order.user_id,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant_name,
        status=order.status,
        items=order.items,
        total_amount=order.total_amount,
        eta_minutes=order.eta_minutes,
        delivery_address=order.delivery_address,
        created_at=order.created_at,
        updated_at=order.updated_at,
        message=f"Order {order.id} placed successfully!",
    )


def list_orders(db: Session, user: User) -> list[OrderOut]:
    """List all orders belonging to the authenticated user."""
    orders = (
        db.query(Order)
        .filter(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .all()
    )
    return [
        OrderOut(
            id=o.id,
            user_id=o.user_id,
            restaurant_id=o.restaurant_id,
            restaurant_name=o.restaurant_name,
            status=o.status,
            items=o.items,
            total_amount=o.total_amount,
            eta_minutes=o.eta_minutes,
            delivery_address=o.delivery_address,
            created_at=o.created_at,
            updated_at=o.updated_at,
        )
        for o in orders
    ]


def track_order(db: Session, user: User, order_id: str) -> OrderOut:
    """Track a specific order belonging to the authenticated user."""
    order = (
        db.query(Order)
        .filter(Order.id == order_id.strip().upper(), Order.user_id == user.id)
        .first()
    )
    if order is None:
        raise CommerceError(f"Order '{order_id}' not found.", status_code=404)

    return OrderOut(
        id=order.id,
        user_id=order.user_id,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant_name,
        status=order.status,
        items=order.items,
        total_amount=order.total_amount,
        eta_minutes=order.eta_minutes,
        delivery_address=order.delivery_address,
        created_at=order.created_at,
        updated_at=order.updated_at,
        message=f"Order {order.id} is currently {order.status}.",
    )


def cancel_order(db: Session, user: User, order_id: str) -> OrderOut:
    """Cancel an order if it belongs to the user and is in PLACED or ACCEPTED state."""
    order = (
        db.query(Order)
        .filter(Order.id == order_id.strip().upper(), Order.user_id == user.id)
        .first()
    )
    if order is None:
        raise CommerceError(f"Order '{order_id}' not found.", status_code=404)

    if order.status not in CANCELLABLE_STATUSES:
        raise CommerceError(
            f"Order '{order.id}' cannot be cancelled because it is already '{order.status}'.",
            status_code=400,
        )

    order.status = "CANCELLED"
    db.commit()
    db.refresh(order)
    return OrderOut(
        id=order.id,
        user_id=order.user_id,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant_name,
        status=order.status,
        items=order.items,
        total_amount=order.total_amount,
        eta_minutes=order.eta_minutes,
        delivery_address=order.delivery_address,
        created_at=order.created_at,
        updated_at=order.updated_at,
        message=f"Order {order.id} has been cancelled.",
    )
