"""Authentication and user profile schemas."""

from typing import Literal
from pydantic import BaseModel, Field, field_validator


ALLOWED_DIETS = {"veg", "nonveg", "jain", "eggetarian"}


def normalize_diet(value: str) -> str:
    cleaned = value.strip().lower()
    if cleaned not in ALLOWED_DIETS:
        raise ValueError(f"diet must be one of: {', '.join(sorted(ALLOWED_DIETS))}")
    return cleaned


def normalize_allergens(values: list[str] | None) -> list[str]:
    if not values:
        return []
    seen: list[str] = []
    for item in values:
        cleaned = item.strip().lower()
        if cleaned and cleaned not in seen:
            seen.append(cleaned)
    return seen


class SignupRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    name: str = Field(..., min_length=1, max_length=120)
    password: str = Field(..., min_length=6, max_length=128)
    diet: str = Field(default="veg")
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru", min_length=1, max_length=64)
    address: str = Field(default="", max_length=255)
    lat: float | None = None
    lng: float | None = None
    default_budget: int = Field(default=500, ge=50, le=50000)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        v = v.strip().lower()
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("Invalid email address")
        return v

    @field_validator("diet")
    @classmethod
    def validate_diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergens(v)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class UserProfileResponse(BaseModel):
    id: int
    email: str
    name: str
    diet: Literal["veg", "nonveg", "jain", "eggetarian"] | str
    allergens: list[str]
    city: str
    address: str
    lat: float | None
    lng: float | None
    default_budget: int
    is_eval_user: bool = False

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfileResponse


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    diet: str | None = None
    allergens: list[str] | None = None
    city: str | None = Field(default=None, min_length=1, max_length=64)
    address: str | None = Field(default=None, max_length=255)
    lat: float | None = None
    lng: float | None = None
    default_budget: int | None = Field(default=None, ge=50, le=50000)

    @field_validator("diet")
    @classmethod
    def validate_diet(cls, v: str | None) -> str | None:
        return normalize_diet(v) if v is not None else None

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, v: list[str] | None) -> list[str] | None:
        return normalize_allergens(v) if v is not None else None


class EvalTokenRequest(BaseModel):
    diet: str = Field(default="veg")
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru", min_length=1, max_length=64)
    budget: int = Field(default=500, ge=1, le=100000)

    @field_validator("diet")
    @classmethod
    def validate_diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergens(v)


class EvalTokenResponse(BaseModel):
    token: str
