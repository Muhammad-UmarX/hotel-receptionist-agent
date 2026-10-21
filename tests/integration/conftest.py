"""
tests/integration/conftest.py
──────────────────────────────
Shared fixtures for integration tests that run against the live hotel_hk DB.
Each test uses a session that is ROLLED BACK after the test — no persistent changes.
"""
from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

# Override settings for integration tests — use the real dev database
# (tests are wrapped in transactions that get rolled back)
from dotenv import dotenv_values

os.environ["APP_ENV"] = "development"
env_vals = dotenv_values()
for k in ["DB_HOST", "DB_PORT", "DB_USERNAME", "DB_PASS", "DB_NAME"]:
    if k in env_vals and env_vals[k] is not None:
        os.environ[k] = env_vals[k]

os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key")

from app.core.config import get_settings

get_settings.cache_clear()


@pytest.fixture(scope="session")
def db_engine():
    """Create a test engine connecting to the real hotel_hk database."""
    settings = get_settings()
    # Build URL from environment (uses the real DB credentials from .env)
    url = (
        f"mysql+pymysql://{settings.db_username}:{settings.db_pass}"
        f"@{settings.db_host}:{settings.db_port}/{settings.db_name}"
        f"?charset=utf8mb4"
    )
    engine = create_engine(url, echo=False)

    # Verify connectivity
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))

    yield engine
    engine.dispose()


@pytest.fixture()
def db_session(db_engine):
    """
    Provide a session that is rolled back after each test.
    This prevents any test from permanently modifying the database.
    """
    connection = db_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)

    yield session

    session.close()
    transaction.rollback()
    connection.close()
