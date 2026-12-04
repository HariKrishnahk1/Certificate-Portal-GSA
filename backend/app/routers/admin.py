from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Body, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.certificate import (
    FONT_CATALOG,
    CertificateError,
    generate_certificate_pdf,
    inspect_template,
    render_certificate_preview_png,
    template_to_preview_png,
)
from app.config import get_settings
from app.database import get_db
from app.google_sheets import (
    GoogleSheetsError,
    extract_spreadsheet_id,
    get_service_account_email,
    invalidate_admin_sheet_cache,
    sync_admin_sheet,
)
from app.models import Admin, AdminConfiguration, utcnow
from app.schemas import (
    AdminConfigResponse,
    EditorConfigSaveRequest,
    SheetConfigUpdateRequest,
    SheetSyncResponse,
    TestCertificateRequest,
)
from app.security import get_current_admin

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _get_or_create_config(db: Session, admin: Admin) -> AdminConfiguration:
    cfg = (
        db.query(AdminConfiguration)
        .filter(AdminConfiguration.admin_id == admin.id)
        .first()
    )
    if not cfg:
        cfg = AdminConfiguration(admin_id=admin.id)
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


def _to_config_response(admin: Admin, cfg: AdminConfiguration) -> AdminConfigResponse:
    return AdminConfigResponse(
        admin_id=admin.id,
        admin_name=admin.name,
        admin_email=admin.email,
        spreadsheet_url=cfg.spreadsheet_url,
        spreadsheet_id=cfg.spreadsheet_id,
        worksheet_name=cfg.worksheet_name,
        has_template=bool(cfg.template_data),
        template_path=cfg.template_path,
        template_mime_type=cfg.template_mime_type,
        template_width=cfg.template_width,
        template_height=cfg.template_height,
        name_position_x=cfg.name_position_x,
        name_position_y=cfg.name_position_y,
        name_box_width=cfg.name_box_width,
        font_size=cfg.font_size,
        font_family=cfg.font_family,
        font_weight=cfg.font_weight,  # type: ignore[arg-type]
        font_color=cfg.font_color,
        text_alignment=cfg.text_alignment,  # type: ignore[arg-type]
        configuration_status=cfg.configuration_status,  # type: ignore[arg-type]
        updated_at=cfg.updated_at,
    )


@router.get("/fonts")
def list_supported_fonts(current_admin: Admin = Depends(get_current_admin)):
    return {"fonts": list(FONT_CATALOG.keys())}


@router.get("/service-account-info")
def service_account_info(current_admin: Admin = Depends(get_current_admin)):
    return {"service_account_email": get_service_account_email()}


@router.get("/config", response_model=AdminConfigResponse)
def get_my_config(
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    cfg = _get_or_create_config(db, current_admin)
    return _to_config_response(current_admin, cfg)


@router.get("/configs/{admin_id}", response_model=AdminConfigResponse)
def get_admin_config_by_id(
    admin_id: int,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    if admin_id != current_admin.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: you can only view your own administrator configuration.",
        )
    cfg = _get_or_create_config(db, current_admin)
    return _to_config_response(current_admin, cfg)


@router.put("/sheet-config")
def update_sheet_config(
    payload: SheetConfigUpdateRequest,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        spreadsheet_id = extract_spreadsheet_id(payload.spreadsheet_url_or_id)
    except GoogleSheetsError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc

    cfg = _get_or_create_config(db, current_admin)
    cfg.spreadsheet_url = payload.spreadsheet_url_or_id.strip()
    cfg.spreadsheet_id = spreadsheet_id
    cfg.worksheet_name = (payload.worksheet_name or "").strip() or None
    cfg.updated_at = utcnow()
    db.commit()
    db.refresh(cfg)

    invalidate_admin_sheet_cache(current_admin.id)
    sync_result = sync_admin_sheet(
        current_admin.id,
        cfg.spreadsheet_id,
        cfg.worksheet_name,
        force_refresh=True,
        spreadsheet_url=cfg.spreadsheet_url,
    )
    return {
        "config": _to_config_response(current_admin, cfg),
        "sync": sync_result,
    }


@router.post("/sheet/test", response_model=SheetSyncResponse)
def test_sheet_connection(
    payload: Optional[SheetConfigUpdateRequest] = Body(default=None),
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    cfg = _get_or_create_config(db, current_admin)
    if payload and payload.spreadsheet_url_or_id:
        try:
            spreadsheet_id = extract_spreadsheet_id(payload.spreadsheet_url_or_id)
        except GoogleSheetsError as exc:
            return SheetSyncResponse(connected=False, error_message=str(exc))
        worksheet_name = (payload.worksheet_name or "").strip() or None
        raw_url = payload.spreadsheet_url_or_id
    else:
        spreadsheet_id = cfg.spreadsheet_id
        worksheet_name = cfg.worksheet_name
        raw_url = cfg.spreadsheet_url

    invalidate_admin_sheet_cache(current_admin.id)
    return sync_admin_sheet(
        current_admin.id,
        spreadsheet_id,
        worksheet_name,
        force_refresh=True,
        spreadsheet_url=raw_url,
    )


@router.post("/sheet/refresh", response_model=SheetSyncResponse)
def refresh_sheet_data(
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    cfg = _get_or_create_config(db, current_admin)
    invalidate_admin_sheet_cache(current_admin.id)
    return sync_admin_sheet(
        current_admin.id,
        cfg.spreadsheet_id,
        cfg.worksheet_name,
        force_refresh=True,
        spreadsheet_url=cfg.spreadsheet_url,
    )


@router.post("/template", response_model=AdminConfigResponse)
async def upload_certificate_template(
    file: UploadFile = File(...),
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded template file is empty.",
        )
    if len(file_bytes) > settings.max_template_size_bytes:
        max_mb = settings.max_template_size_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Template file exceeds maximum allowed size of {max_mb} MB.",
        )

    try:
        mime_type, width, height = inspect_template(
            file_bytes, file.filename or "template.png", file.content_type
        )
    except CertificateError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc

    cfg = _get_or_create_config(db, current_admin)
    safe_filename = (file.filename or "template").replace("\\", "_").replace("/", "_")
    cfg.template_path = f"admin_{current_admin.id}/{safe_filename}"
    cfg.template_mime_type = mime_type
    cfg.template_data = file_bytes
    cfg.template_width = width
    cfg.template_height = height

    # Reset positioning cleanly to centered defaults for the newly uploaded template
    cfg.name_box_width = round(width * 0.6, 2)
    cfg.name_position_x = round(width * 0.2, 2)
    cfg.name_position_y = round(height * 0.45, 2)
    cfg.font_size = max(18, min(120, int(round(height * 0.055))))
    # Require explicit Save Configuration before publishing the new template
    cfg.configuration_status = "draft"
    cfg.updated_at = utcnow()

    db.commit()
    db.refresh(cfg)
    return _to_config_response(current_admin, cfg)


@router.get("/template/preview")
def preview_uploaded_template(
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    cfg = _get_or_create_config(db, current_admin)
    if not cfg.template_data or not cfg.template_mime_type:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No certificate template uploaded yet.",
        )
    png_bytes = template_to_preview_png(cfg.template_data, cfg.template_mime_type)
    return Response(content=png_bytes, media_type="image/png")


@router.put("/config", response_model=AdminConfigResponse)
def save_editor_configuration(
    payload: EditorConfigSaveRequest,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    cfg = _get_or_create_config(db, current_admin)

    if payload.spreadsheet_url_or_id is not None and payload.spreadsheet_url_or_id.strip():
        try:
            spreadsheet_id = extract_spreadsheet_id(payload.spreadsheet_url_or_id)
        except GoogleSheetsError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            ) from exc
        cfg.spreadsheet_url = payload.spreadsheet_url_or_id.strip()
        cfg.spreadsheet_id = spreadsheet_id
        invalidate_admin_sheet_cache(current_admin.id)

    if payload.worksheet_name is not None:
        cfg.worksheet_name = payload.worksheet_name.strip() or None
        invalidate_admin_sheet_cache(current_admin.id)

    if payload.font_family not in FONT_CATALOG:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported font family '{payload.font_family}'.",
        )

    if payload.publish and not cfg.template_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please upload a certificate template before saving and publishing.",
        )

    cfg.name_position_x = payload.name_position_x
    cfg.name_position_y = payload.name_position_y
    cfg.name_box_width = payload.name_box_width
    cfg.font_size = payload.font_size
    cfg.font_family = payload.font_family
    cfg.font_weight = payload.font_weight
    cfg.font_color = payload.font_color
    cfg.text_alignment = payload.text_alignment
    cfg.configuration_status = "published" if payload.publish else "draft"
    cfg.updated_at = utcnow()

    db.commit()
    db.refresh(cfg)
    return _to_config_response(current_admin, cfg)


def _resolve_test_params(cfg: AdminConfiguration, payload: TestCertificateRequest):
    if not cfg.template_data or not cfg.template_mime_type or not cfg.template_width or not cfg.template_height:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please upload a certificate template first.",
        )
    font_family = payload.font_family or cfg.font_family
    if font_family not in FONT_CATALOG:
        font_family = cfg.font_family
    return {
        "template_bytes": cfg.template_data,
        "template_mime": cfg.template_mime_type,
        "template_width": cfg.template_width,
        "template_height": cfg.template_height,
        "student_name": payload.sample_name.strip(),
        "name_position_x": payload.name_position_x if payload.name_position_x is not None else cfg.name_position_x,
        "name_position_y": payload.name_position_y if payload.name_position_y is not None else cfg.name_position_y,
        "name_box_width": payload.name_box_width if payload.name_box_width is not None else cfg.name_box_width,
        "font_size": payload.font_size if payload.font_size is not None else cfg.font_size,
        "font_family": font_family,
        "font_weight": payload.font_weight or cfg.font_weight,
        "font_color": payload.font_color or cfg.font_color,
        "text_alignment": payload.text_alignment or cfg.text_alignment,
    }


@router.post("/test-certificate")
def test_certificate_preview(
    payload: TestCertificateRequest,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    cfg = _get_or_create_config(db, current_admin)
    params = _resolve_test_params(cfg, payload)
    png_bytes = render_certificate_preview_png(**params)
    return Response(content=png_bytes, media_type="image/png")


@router.post("/test-certificate/pdf")
def test_certificate_pdf(
    payload: TestCertificateRequest,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    cfg = _get_or_create_config(db, current_admin)
    params = _resolve_test_params(cfg, payload)
    pdf_bytes = generate_certificate_pdf(**params)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="Test_Certificate_Preview.pdf"'
        },
    )
