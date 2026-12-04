import os
import sys
from pathlib import Path

import bcrypt
import pytest
from fastapi.testclient import TestClient

# Ensure backend/ is importable
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture()
def client(tmp_path, monkeypatch):
    test_db = tmp_path / "test_portal.db"
    h1 = bcrypt.hashpw(b"0221", bcrypt.gensalt(rounds=4)).decode("utf-8")
    h2 = bcrypt.hashpw(b"0221", bcrypt.gensalt(rounds=4)).decode("utf-8")

    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{test_db.as_posix()}")
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-at-least-32-characters-long")
    monkeypatch.setenv("ADMIN_1_NAME", "Deepika")
    monkeypatch.setenv("ADMIN_1_EMAIL", "deepikadp1830@gmail.com")
    monkeypatch.setenv("ADMIN_1_PASSWORD_HASH", h1)
    monkeypatch.setenv("ADMIN_2_NAME", "Divya")
    monkeypatch.setenv("ADMIN_2_EMAIL", "divya020207@gmail.com")
    monkeypatch.setenv("ADMIN_2_PASSWORD_HASH", h2)
    monkeypatch.setenv("SHEETS_CACHE_TTL_SECONDS", "0")
    monkeypatch.setenv("STUDENT_LOGIN_RATE_LIMIT_PER_MINUTE", "200")

    # Reset cached settings and rebuild DB engine for isolated test DB
    from app import config, database, google_sheets, main, security

    config.get_settings.cache_clear()
    database.engine = database._build_engine()
    database.SessionLocal.configure(bind=database.engine)
    google_sheets.invalidate_admin_sheet_cache()
    google_sheets.set_sheet_fetcher(None)
    security.student_login_limiter.reset()
    security.admin_login_limiter.reset()

    main.init_db()

    with TestClient(main.app) as c:
        yield c

    google_sheets.set_sheet_fetcher(None)
    google_sheets.invalidate_admin_sheet_cache()
