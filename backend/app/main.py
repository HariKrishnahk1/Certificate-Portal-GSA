from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import database
from app.config import get_settings
from app.database import Base, get_db
from app.models import Admin, AdminConfiguration
from app.routers import admin as admin_router
from app.routers import auth as auth_router
from app.routers import portal as portal_router
from app.routers import student as student_router

logger = logging.getLogger("certificate_portal")


def seed_admins(db: Session) -> None:
    settings = get_settings()
    admin_specs = [
        (settings.admin_1_name, settings.admin_1_email, settings.admin_1_password_hash),
        (settings.admin_2_name, settings.admin_2_email, settings.admin_2_password_hash),
    ]

    for name, email, password_hash in admin_specs:
        if not email:
            continue
        norm_email = email.strip().lower()
        if password_hash and not password_hash.startswith("$2"):
            logger.error(
                "Password hash for %s is not a valid bcrypt hash (must start with $2b$/$2a$/$2y$). "
                "Generate one with scripts/hash_password.py.",
                norm_email,
            )
        existing = db.query(Admin).filter(Admin.email == norm_email).first()
        if existing:
            existing.name = name
            if password_hash:
                existing.password_hash = password_hash
            admin_obj = existing
        else:
            if not password_hash:
                logger.warning(
                    "Password hash env var not set for %s; admin login disabled until configured.",
                    norm_email,
                )
                continue
            admin_obj = Admin(name=name, email=norm_email, password_hash=password_hash)
            db.add(admin_obj)
            db.flush()

        if not admin_obj.configuration:
            cfg = AdminConfiguration(admin_id=admin_obj.id)
            db.add(cfg)

    db.commit()


def init_db() -> None:
    Base.metadata.create_all(bind=database.engine)
    db = database.SessionLocal()
    try:
        seed_admins(db)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Dual Admin Certificate Portal API",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )

    @app.get("/api/health")
    @app.get("/healthz")
    def health_check(db: Session = Depends(get_db)):
        db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}

    app.include_router(portal_router.router)
    app.include_router(auth_router.router)
    app.include_router(admin_router.router)
    app.include_router(student_router.router)

    # Serve built React frontend when deployed as a single unified Web Service
    frontend_dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
    index_html = frontend_dist / "index.html"
    if index_html.is_file():
        assets_dir = frontend_dist / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

        fonts_dir = frontend_dist / "fonts"
        if fonts_dir.is_dir():
            app.mount("/fonts", StaticFiles(directory=str(fonts_dir)), name="frontend-fonts")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            if full_path.startswith("api/") or full_path == "api":
                raise HTTPException(status_code=404, detail="Not Found")
            candidate = (frontend_dist / full_path).resolve()
            if full_path and candidate.is_relative_to(frontend_dist.resolve()) and candidate.is_file():
                return FileResponse(str(candidate))
            return FileResponse(str(index_html))

    return app


app = create_app()
