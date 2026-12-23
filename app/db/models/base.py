"""
app/db/models/base.py
─────────────────────
Shared DeclarativeBase for all SQLAlchemy ORM models.
Import Base from here; never create a second DeclarativeBase.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Application base class for all ORM models."""

    pass
