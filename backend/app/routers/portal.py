from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Admin
from app.routers.student import (
    EMAIL_REGEX,
    INVALID_EMAIL_MSG,
    _find_eligible_certificates,
    _to_certificate_items,
)
from app.schemas import AdminProfile, PortalLoginRequest
from app.security import (
    admin_login_limiter,
    create_admin_token,
    create_student_token,
    student_login_limiter,
    verify_password,
)

router = APIRouter(prefix="/api/portal", tags=["portal"])


@router.post("/login")
def unified_portal_login(
    payload: PortalLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    client_ip = request.client.host if request.client else "unknown"
    normalized_email = (payload.email or "").strip().lower()

    if not normalized_email or not EMAIL_REGEX.match(normalized_email):
        student_login_limiter.check(
            f"student:{client_ip}",
            max_requests=settings.student_login_rate_limit_per_minute,
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=INVALID_EMAIL_MSG,
        )

    admin = db.query(Admin).filter(Admin.email == normalized_email).first()
    if admin:
        admin_login_limiter.check(f"admin:{client_ip}", max_requests=25)
        if not payload.password:
            return {
                "status": "password_required",
                "email": normalized_email,
            }

        if not verify_password(payload.password, admin.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid password. Please try again.",
            )

        token = create_admin_token(admin)
        is_prod = settings.environment == "production"
        response.set_cookie(
            key="admin_session",
            value=token,
            httponly=True,
            samesite="none" if is_prod else "lax",
            secure=is_prod,
            max_age=settings.access_token_expire_minutes * 60,
        )
        return {
            "status": "authenticated",
            "role": "admin",
            "access_token": token,
            "token_type": "bearer",
            "admin": AdminProfile.model_validate(admin).model_dump(),
        }

    # Otherwise authenticate as student against both live Google Sheets
    student_login_limiter.check(
        f"student:{client_ip}",
        max_requests=settings.student_login_rate_limit_per_minute,
    )
    matches, warnings, reachable_count = _find_eligible_certificates(
        db, normalized_email
    )
    if not matches:
        if warnings and reachable_count == 0:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Certificate records are temporarily unavailable. Please try again shortly.",
            )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=INVALID_EMAIL_MSG,
        )

    token = create_student_token(normalized_email)
    is_prod = settings.environment == "production"
    response.set_cookie(
        key="student_session",
        value=token,
        httponly=True,
        samesite="none" if is_prod else "lax",
        secure=is_prod,
        max_age=settings.student_token_expire_minutes * 60,
    )
    items = _to_certificate_items(matches)
    return {
        "status": "authenticated",
        "role": "student",
        "access_token": token,
        "token_type": "bearer",
        "student_email": normalized_email,
        "display_name": items[0].student_name,
        "certificates": [item.model_dump() for item in items],
        "warnings": warnings,
    }
