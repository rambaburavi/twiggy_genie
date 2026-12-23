"""Authentication, profile management, and evaluation token endpoints."""

import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import RevokedToken, User
from app.schemas.auth import (
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    ProfileUpdateRequest,
    SignupRequest,
    TokenResponse,
    UserProfileResponse,
)
from app.security.auth import (
    bearer_scheme,
    create_access_token,
    decode_token_payload,
    get_current_user,
    hash_password,
    verify_password,
)

router = APIRouter(tags=["auth"])


@router.post("/api/auth/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: Session = Depends(get_db)) -> TokenResponse:
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")

    user = User(
        email=payload.email,
        name=payload.name.strip(),
        password_hash=hash_password(payload.password),
        diet=payload.diet,
        allergens=payload.allergens,
        city=payload.city.strip(),
        address=payload.address.strip(),
        lat=payload.lat,
        lng=payload.lng,
        default_budget=payload.default_budget,
        is_eval_user=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token, _ = create_access_token(user)
    return TokenResponse(access_token=token, user=UserProfileResponse.model_validate(user))


@router.post("/api/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.query(User).filter(User.email == payload.email).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    token, _ = create_access_token(user)
    return TokenResponse(access_token=token, user=UserProfileResponse.model_validate(user))


@router.post("/api/auth/logout")
def logout(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    if credentials is not None:
        payload = decode_token_payload(credentials.credentials)
        jti = payload.get("jti")
        if jti and not db.query(RevokedToken).filter(RevokedToken.jti == jti).first():
            db.add(RevokedToken(jti=jti))
            db.commit()
    return {"message": f"Logged out {current_user.email}."}


@router.get("/api/auth/me", response_model=UserProfileResponse)
def get_me(current_user: User = Depends(get_current_user)) -> UserProfileResponse:
    return UserProfileResponse.model_validate(current_user)


@router.put("/api/profile", response_model=UserProfileResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    if payload.name is not None:
        current_user.name = payload.name.strip()
    if payload.diet is not None:
        current_user.diet = payload.diet
    if payload.allergens is not None:
        current_user.allergens = payload.allergens
    if payload.city is not None:
        current_user.city = payload.city.strip()
    if payload.address is not None:
        current_user.address = payload.address.strip()
    if payload.lat is not None:
        current_user.lat = payload.lat
    if payload.lng is not None:
        current_user.lng = payload.lng
    if payload.default_budget is not None:
        current_user.default_budget = payload.default_budget

    db.commit()
    db.refresh(current_user)
    return UserProfileResponse.model_validate(current_user)


@router.post("/api/eval/token", response_model=EvalTokenResponse)
def create_eval_token(payload: EvalTokenRequest, db: Session = Depends(get_db)) -> EvalTokenResponse:
    """Create a fresh isolated evaluation user and return a bearer token."""
    uid = uuid.uuid4().hex[:12]
    user = User(
        email=f"eval_{uid}@twiggy.local",
        name=f"Eval User {uid}",
        password_hash=hash_password(secrets.token_urlsafe(24)),
        diet=payload.diet,
        allergens=payload.allergens,
        city=payload.city.strip(),
        address=f"{payload.city.strip()} City Centre",
        lat=None,
        lng=None,
        default_budget=payload.budget,
        is_eval_user=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token, _ = create_access_token(user)
    return EvalTokenResponse(token=token)
