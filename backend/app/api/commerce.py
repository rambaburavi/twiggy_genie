"""Commerce REST API routes backed by the shared commerce service."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.commerce import (
    AddToCartRequest,
    CartOut,
    MenuOut,
    OrderOut,
    OrderPreviewOut,
    PlaceOrderRequest,
    RestaurantSummaryOut,
    UpdateCartItemRequest,
)
from app.security.auth import get_current_user
from app.services import commerce
from app.services.commerce import CommerceError

router = APIRouter(prefix="/api", tags=["commerce"])


def _handle_error(exc: CommerceError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.message)


@router.get("/restaurants", response_model=list[RestaurantSummaryOut])
def search_restaurants_endpoint(
    city: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    q: str | None = Query(default=None),
    veg_type: str | None = Query(default=None),
    jain_friendly: bool | None = Query(default=None),
    max_price: int | None = Query(default=None, ge=1),
    min_rating: float | None = Query(default=None, ge=0.0, le=5.0),
    spice_level: int | None = Query(default=None, ge=1, le=5),
    min_spice_level: int | None = Query(default=None, ge=1, le=5),
    exclude_allergens: str | None = Query(default=None, description="Comma-separated allergens"),
    max_eta_minutes: int | None = Query(default=None, ge=1),
    only_open: bool = Query(default=True),
    limit: int = Query(default=20, ge=1, le=120),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RestaurantSummaryOut]:
    extra = [a.strip() for a in exclude_allergens.split(",") if a.strip()] if exclude_allergens else None
    return commerce.search_restaurants(
        db=db,
        user=current_user,
        city=city,
        cuisine=cuisine,
        query=q,
        veg_type=veg_type,
        jain_friendly=jain_friendly,
        max_price=max_price,
        min_rating=min_rating,
        spice_level=spice_level,
        min_spice_level=min_spice_level,
        exclude_allergens=extra,
        max_eta_minutes=max_eta_minutes,
        only_open=only_open,
        limit=limit,
    )


@router.get("/restaurants/{restaurant_id}", response_model=RestaurantSummaryOut)
def get_restaurant_endpoint(
    restaurant_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RestaurantSummaryOut:
    try:
        return commerce.get_restaurant_details(db, current_user, restaurant_id)
    except CommerceError as exc:
        raise _handle_error(exc) from exc


@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuOut)
def get_menu_endpoint(
    restaurant_id: str,
    veg_type: str | None = Query(default=None),
    jain_friendly: bool | None = Query(default=None),
    max_price: int | None = Query(default=None, ge=1),
    spice_level: int | None = Query(default=None, ge=1, le=5),
    min_spice_level: int | None = Query(default=None, ge=1, le=5),
    exclude_allergens: str | None = Query(default=None),
    max_eta_minutes: int | None = Query(default=None, ge=1),
    include_unsafe: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MenuOut:
    extra = [a.strip() for a in exclude_allergens.split(",") if a.strip()] if exclude_allergens else None
    try:
        return commerce.get_menu(
            db=db,
            user=current_user,
            restaurant_id=restaurant_id,
            veg_type=veg_type,
            jain_friendly=jain_friendly,
            max_price=max_price,
            spice_level=spice_level,
            min_spice_level=min_spice_level,
            exclude_allergens=extra,
            max_eta_minutes=max_eta_minutes,
            include_unsafe=include_unsafe,
        )
    except CommerceError as exc:
        raise _handle_error(exc) from exc


@router.get("/cart", response_model=CartOut)
def view_cart_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    return commerce.view_cart(db, current_user)


@router.post("/cart/items", response_model=CartOut)
def add_to_cart_endpoint(
    payload: AddToCartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    try:
        return commerce.add_to_cart(db, current_user, payload.dish_id, payload.quantity)
    except CommerceError as exc:
        raise _handle_error(exc) from exc


@router.put("/cart/items/{dish_id}", response_model=CartOut)
def update_cart_item_endpoint(
    dish_id: str,
    payload: UpdateCartItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    try:
        return commerce.update_cart_item(db, current_user, dish_id, payload.quantity)
    except CommerceError as exc:
        raise _handle_error(exc) from exc


@router.delete("/cart/items/{dish_id}", response_model=CartOut)
def remove_cart_item_endpoint(
    dish_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    try:
        return commerce.remove_cart_item(db, current_user, dish_id)
    except CommerceError as exc:
        raise _handle_error(exc) from exc


@router.delete("/cart", response_model=CartOut)
def clear_cart_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    return commerce.clear_cart(db, current_user)


@router.post("/orders/preview", response_model=OrderPreviewOut)
def preview_order_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderPreviewOut:
    try:
        return commerce.preview_order(db, current_user)
    except CommerceError as exc:
        raise _handle_error(exc) from exc


@router.post("/orders", response_model=OrderOut)
def place_order_endpoint(
    payload: PlaceOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    try:
        return commerce.place_order(
            db,
            current_user,
            confirmation_id=payload.confirmation_id,
            high_value_confirmed=payload.high_value_confirmed,
        )
    except CommerceError as exc:
        raise _handle_error(exc) from exc


@router.get("/orders", response_model=list[OrderOut])
def list_orders_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OrderOut]:
    return commerce.list_orders(db, current_user)


@router.get("/orders/{order_id}", response_model=OrderOut)
def track_order_endpoint(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    try:
        return commerce.track_order(db, current_user, order_id)
    except CommerceError as exc:
        raise _handle_error(exc) from exc


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
def cancel_order_endpoint(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    try:
        return commerce.cancel_order(db, current_user, order_id)
    except CommerceError as exc:
        raise _handle_error(exc) from exc
