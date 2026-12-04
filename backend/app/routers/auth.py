from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Admin
from app.schemas import AdminLoginRequest, AdminLoginResponse, AdminProfile
from app.security import (
    admin_login_limiter,
    create_admin_token,
    get_current_admin,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/admin/login", response_model=AdminLoginResponse)
def admin_login(
    payload: AdminLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    client_ip = request.client.host if request.client else "unknown"
    admin_login_limiter.check(f"admin:{client_ip}", max_requests=25)

    normalized_email = payload.email.strip().lower()
    admin = db.query(Admin).filter(Admin.email == normalized_email).first()
    if not admin or not verify_password(payload.password, admin.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid admin email or password.",
        )

    token = create_admin_token(admin)
    settings = get_settings()
    is_prod = settings.environment == "production"
    response.set_cookie(
        key="admin_session",
        value=token,
        httponly=True,
        samesite="none" if is_prod else "lax",
        secure=is_prod,
        max_age=settings.access_token_expire_minutes * 60,
    )
    return AdminLoginResponse(
        access_token=token,
        admin=AdminProfile.model_validate(admin),
    )


@router.post("/admin/logout")
def admin_logout(response: Response):
    response.delete_cookie(key="admin_session")
    return {"message": "Logged out successfully."}


@router.get("/admin/me", response_model=AdminProfile)
def admin_me(current_admin: Admin = Depends(get_current_admin)):
    return AdminProfile.model_validate(current_admin)
