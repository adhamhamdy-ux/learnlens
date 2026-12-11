from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin
from app.config import settings
from app.core.audit import log_event
from app.core.security import (
    DUMMY_HASH,
    AuthUser,
    create_access_token,
    hash_password,
    verify_password,
)
from app.db.models import User
from app.db.session import get_db
from app.schemas.auth import CreateUserRequest, LoginRequest, TokenResponse, UserOut
from typing import List

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(func.lower(User.email) == email).first()
    # Always run one bcrypt check so timing doesn't reveal whether the email exists
    ok = verify_password(payload.password, user.password_hash if user else DUMMY_HASH)
    if not user or not ok:
        log_event(
            "auth_fail",
            user.tenant_id if user else None,
            user.id if user else None,
            {"reason": "bad_credentials", "email": email},
            db=db,
        )
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    token = create_access_token(user.id, user.tenant_id, user.role)
    return TokenResponse(
        access_token=token,
        expires_in=settings.JWT_EXPIRE_MINUTES * 60,
        user=UserOut.model_validate(user),
    )


@router.get("/me", response_model=UserOut)
def me(current: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == current.id).first()
    if not user:
        raise HTTPException(status_code=401, detail="User no longer exists.")
    return user


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(
    payload: CreateUserRequest,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Tenant admins add users to their OWN tenant only."""
    email = payload.email.strip().lower()
    if db.query(User).filter(func.lower(User.email) == email).first():
        raise HTTPException(status_code=409, detail="Email already registered.")
    user = User(
        tenant_id=admin.tenant_id,
        email=email,
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user

@router.get("/users", response_model=List[UserOut])
def list_users(admin: AuthUser = Depends(require_admin), db: Session = Depends(get_db)):
    """Users of the admin's own tenant only."""
    return (
        db.query(User)
        .filter(User.tenant_id == admin.tenant_id)
        .order_by(User.created_at)
        .all()
    )