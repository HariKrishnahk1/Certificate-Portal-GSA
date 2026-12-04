from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import List

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent / ".env")


def normalize_database_url(raw_url: str | None) -> str:
    if not raw_url or not raw_url.strip():
        db_path = BASE_DIR / "certificate_portal.db"
        return f"sqlite:///{db_path.as_posix()}"

    url = raw_url.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://") and "+psycopg" not in url:
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


class Settings:
    def __init__(self) -> None:
        self.environment: str = os.getenv("ENVIRONMENT", "development").strip().lower()
        self.database_url: str = normalize_database_url(os.getenv("DATABASE_URL"))
        self.secret_key: str = os.getenv(
            "SECRET_KEY", "dev-only-change-this-secret-key-in-production-32bytes"
        ).strip()
        self.access_token_expire_minutes: int = int(
            os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "480")
        )
        self.student_token_expire_minutes: int = int(
            os.getenv("STUDENT_TOKEN_EXPIRE_MINUTES", "60")
        )
        self.google_service_account_json: str = os.getenv(
            "GOOGLE_SERVICE_ACCOUNT_JSON", ""
        ).strip()

        self.admin_1_name: str = os.getenv("ADMIN_1_NAME", "Deepika").strip()
        self.admin_1_email: str = (
            os.getenv("ADMIN_1_EMAIL", "deepikadp1830@gmail.com").strip().lower()
        )
        self.admin_1_password_hash: str = (
            os.getenv("ADMIN_1_PASSWORD_HASH", "").strip().strip('"').strip("'")
        )

        self.admin_2_name: str = os.getenv("ADMIN_2_NAME", "Divya").strip()
        self.admin_2_email: str = (
            os.getenv("ADMIN_2_EMAIL", "divya020207@gmail.com").strip().lower()
        )
        self.admin_2_password_hash: str = (
            os.getenv("ADMIN_2_PASSWORD_HASH", "").strip().strip('"').strip("'")
        )

        self.frontend_url: str = os.getenv("FRONTEND_URL", "http://localhost:5173").strip()
        self.sheets_cache_ttl_seconds: int = int(
            os.getenv("SHEETS_CACHE_TTL_SECONDS", "20")
        )
        self.student_login_rate_limit_per_minute: int = int(
            os.getenv("STUDENT_LOGIN_RATE_LIMIT_PER_MINUTE", "30")
        )
        self.max_template_size_bytes: int = (
            int(os.getenv("MAX_TEMPLATE_SIZE_MB", "10")) * 1024 * 1024
        )
        self.fonts_dir: Path = BASE_DIR / "fonts"

    @property
    def cors_origins(self) -> List[str]:
        origins = [
            origin.strip().rstrip("/")
            for origin in self.frontend_url.split(",")
            if origin.strip()
        ]
        if self.environment != "production":
            for local in ("http://localhost:5173", "http://127.0.0.1:5173"):
                if local not in origins:
                    origins.append(local)
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()
