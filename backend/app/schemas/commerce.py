"""Pydantic schemas for commerce, cart, order preview, and order tracking."""

from datetime import datetime
from pydantic import BaseModel, Field


class DishOut(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int
    is_safe: bool = True
    safety_reasons: list[str] = Field(default_factory=list)


class RestaurantSummaryOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    eta_minutes: int
    matching_dishes_count: int = 0
    sample_dishes: list[DishOut] = Field(default_factory=list)


class MenuOut(BaseModel):
    restaurant: RestaurantSummaryOut
    dishes: list[DishOut]
    filtered_out_count: int = 0


class CartItemOut(BaseModel):
    dish_id: str
    dish_name: str
    restaurant_id: str
    restaurant_name: str
    quantity: int
    unit_price: int
    line_total: int
    veg_type: str
    spice_level: int
    allergens: list[str]


class CartOut(BaseModel):
    user_id: int
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    items: list[CartItemOut] = Field(default_factory=list)
    item_count: int = 0
    total_amount: int = 0
    budget_limit: int = 500
    eta_minutes: int | None = None


class AddToCartRequest(BaseModel):
    dish_id: str = Field(..., min_length=1, max_length=16)
    quantity: int = Field(default=1, ge=1, le=50)


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=50)


class OrderPreviewOut(BaseModel):
    confirmation_id: str
    restaurant_id: str
    restaurant_name: str
    items: list[CartItemOut]
    total_amount: int
    eta_minutes: int
    delivery_address: str
    requires_high_value_ack: bool
    expires_at: datetime
    message: str


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(..., min_length=1, max_length=128)
    high_value_confirmed: bool = False


class OrderOut(BaseModel):
    id: str
    user_id: int
    restaurant_id: str
    restaurant_name: str
    status: str
    items: list[dict]
    total_amount: int
    eta_minutes: int
    delivery_address: str
    created_at: datetime
    updated_at: datetime
    message: str = ""
