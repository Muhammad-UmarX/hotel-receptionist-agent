"""
tests/conftest.py
─────────────────
Shared test configuration and fixtures.
"""
from __future__ import annotations

import os

import pytest

# Ensure we're in test mode before importing app modules
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("DB_USERNAME", "root")
os.environ.setdefault("DB_PASS", "test")
os.environ.setdefault("DB_NAME", "hotel_hk_test")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-for-unit-tests-only")
os.environ.setdefault("DEV_AUTH_ENABLED", "true")

# Clear settings cache so test env vars take effect
from app.core.config import get_settings
get_settings.cache_clear()
