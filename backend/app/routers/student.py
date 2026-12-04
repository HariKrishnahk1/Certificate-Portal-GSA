from __future__ import annotations

import re
from typing import List, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.certificate import (
    build_descriptive_filename,
    create_certificates_zip,
    generate_certificate_pdf,
    render_certificate_preview_png,
)
from app.config import get_settings
from app.database import get_db
from app.google_sheets import sync_admin_sheet
from app.models import Admin, AdminConfiguration
from app.schemas import (
    AvailableCertificateItem,
    StudentCertificatesResponse,
    StudentLoginRequest,
    StudentLoginResponse,
)
from app.security import (
    create_student_token,
    get_current_student_email,
    student_login_limiter,
)

router = APIRouter(prefix="/api/student", tags=["student"])

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
INVALID_EMAIL_MSG = "Invalid Email ID. Your email is not registered for any certificate."


def _find_eligible_certificates(
    db: Session, normalized_email: str
) -> Tuple[List[Tuple[Admin, AdminConfiguration, str]], List[str], int]:
    """
    Checks all published admin configurations independently against their own live Google Sheet.
    Returns:
      - matches: list of (Admin, AdminConfiguration, student_name_in_that_admin_sheet)
      - warnings: non-sensitive availability notices if a sheet is temporarily unreachable
      - reachable_published_count: number of published admin sheets successfully queried
    """
    admins = db.query(Admin).order_by(Admin.id.asc()).all()
    matches: List[Tuple[Admin, AdminConfiguration, str]] = []
    warnings: List[str] = []
    reachable_published_count = 0

    for admin in admins:
        cfg = admin.configuration
        if not cfg:
            continue
        if cfg.configuration_status != "published":
            continue
        if not cfg.template_data or not cfg.template_mime_type or not cfg.spreadsheet_id:
            continue

        sync = sync_admin_sheet(
            admin.id,
            cfg.spreadsheet_id,
            cfg.worksheet_name,
            force_refresh=False,
            spreadsheet_url=cfg.spreadsheet_url,
        )
        if not sync.connected:
            warnings.append(
                f"Certificates issued by {admin.name} are temporarily unavailable due to a spreadsheet sync issue."
            )
            continue

        record = next(
            (r for r in sync.valid_records if r.email == normalized_email), None
        )
        # If not found in cached data, do one live refresh so newly added rows appear immediately
        if not record and sync.from_cache:
            fresh_sync = sync_admin_sheet(
                admin.id,
                cfg.spreadsheet_id,
                cfg.worksheet_name,
                force_refresh=True,
                spreadsheet_url=cfg.spreadsheet_url,
            )
            if fresh_sync.connected:
                sync = fresh_sync
                record = next(
                    (r for r in sync.valid_records if r.email == normalized_email), None
                )

        reachable_published_count += 1
        if record:
            matches.append((admin, cfg, record.name))

    return matches, warnings, reachable_published_count


def _to_certificate_items(
    matches: List[Tuple[Admin, AdminConfiguration, str]],
) -> List[AvailableCertificateItem]:
    items: List[AvailableCertificateItem] = []
    for admin, cfg, student_name in matches:
        items.append(
            AvailableCertificateItem(
                admin_id=admin.id,
                issued_by=admin.name,
                student_name=student_name,
                template_width=cfg.template_width or 1200,
                template_height=cfg.template_height or 850,
                filename=build_descriptive_filename(admin.name, student_name),
            )
        )
    return items


@router.post("/login", response_model=StudentLoginResponse)
def student_login(
    payload: StudentLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    client_ip = request.client.host if request.client else "unknown"
    student_login_limiter.check(
        f"student:{client_ip}", max_requests=settings.student_login_rate_limit_per_minute
    )

    normalized_email = (payload.email or "").strip().lower()
    if not normalized_email or not EMAIL_REGEX.match(normalized_email):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=INVALID_EMAIL_MSG,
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
    return StudentLoginResponse(
        access_token=token,
        student_email=normalized_email,
        display_name=items[0].student_name,
        certificates=items,
        warnings=warnings,
    )


@router.post("/logout")
def student_logout(response: Response):
    response.delete_cookie(key="student_session")
    return {"message": "Logged out."}


@router.get("/certificates", response_model=StudentCertificatesResponse)
def list_student_certificates(
    student_email: str = Depends(get_current_student_email),
    db: Session = Depends(get_db),
):
    matches, warnings, _ = _find_eligible_certificates(db, student_email)
    if not matches:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=INVALID_EMAIL_MSG,
        )
    items = _to_certificate_items(matches)
    return StudentCertificatesResponse(
        student_email=student_email,
        display_name=items[0].student_name,
        certificates=items,
        warnings=warnings,
    )


def _resolve_single_student_certificate(
    db: Session, student_email: str, admin_id: int
) -> Tuple[Admin, AdminConfiguration, str]:
    matches, _, _ = _find_eligible_certificates(db, student_email)
    for admin, cfg, student_name in matches:
        if admin.id == admin_id:
            return admin, cfg, student_name
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You are not registered for a certificate from this issuer.",
    )


@router.get("/certificates/{admin_id}/preview")
def preview_student_certificate(
    admin_id: int,
    student_email: str = Depends(get_current_student_email),
    db: Session = Depends(get_db),
):
    _, cfg, student_name = _resolve_single_student_certificate(
        db, student_email, admin_id
    )
    png_bytes = render_certificate_preview_png(
        template_bytes=cfg.template_data,  # type: ignore[arg-type]
        template_mime=cfg.template_mime_type,  # type: ignore[arg-type]
        template_width=cfg.template_width or 1200,
        template_height=cfg.template_height or 850,
        student_name=student_name,
        name_position_x=cfg.name_position_x,
        name_position_y=cfg.name_position_y,
        name_box_width=cfg.name_box_width,
        font_size=cfg.font_size,
        font_family=cfg.font_family,
        font_weight=cfg.font_weight,
        font_color=cfg.font_color,
        text_alignment=cfg.text_alignment,
        max_output_width=1400,
    )
    return Response(content=png_bytes, media_type="image/png")


@router.get("/certificates/{admin_id}/download")
def download_student_certificate(
    admin_id: int,
    student_email: str = Depends(get_current_student_email),
    db: Session = Depends(get_db),
):
    admin, cfg, student_name = _resolve_single_student_certificate(
        db, student_email, admin_id
    )
    pdf_bytes = generate_certificate_pdf(
        template_bytes=cfg.template_data,  # type: ignore[arg-type]
        template_mime=cfg.template_mime_type,  # type: ignore[arg-type]
        template_width=cfg.template_width or 1200,
        template_height=cfg.template_height or 850,
        student_name=student_name,
        name_position_x=cfg.name_position_x,
        name_position_y=cfg.name_position_y,
        name_box_width=cfg.name_box_width,
        font_size=cfg.font_size,
        font_family=cfg.font_family,
        font_weight=cfg.font_weight,
        font_color=cfg.font_color,
        text_alignment=cfg.text_alignment,
    )
    filename = build_descriptive_filename(admin.name, student_name)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/certificates/download-all")
def download_all_student_certificates(
    student_email: str = Depends(get_current_student_email),
    db: Session = Depends(get_db),
):
    matches, _, _ = _find_eligible_certificates(db, student_email)
    if not matches:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=INVALID_EMAIL_MSG,
        )

    files: List[Tuple[str, bytes]] = []
    for admin, cfg, student_name in matches:
        pdf_bytes = generate_certificate_pdf(
            template_bytes=cfg.template_data,  # type: ignore[arg-type]
            template_mime=cfg.template_mime_type,  # type: ignore[arg-type]
            template_width=cfg.template_width or 1200,
            template_height=cfg.template_height or 850,
            student_name=student_name,
            name_position_x=cfg.name_position_x,
            name_position_y=cfg.name_position_y,
            name_box_width=cfg.name_box_width,
            font_size=cfg.font_size,
            font_family=cfg.font_family,
            font_weight=cfg.font_weight,
            font_color=cfg.font_color,
            text_alignment=cfg.text_alignment,
        )
        files.append((build_descriptive_filename(admin.name, student_name), pdf_bytes))

    zip_bytes = create_certificates_zip(files)
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="All_Certificates.zip"'},
    )
