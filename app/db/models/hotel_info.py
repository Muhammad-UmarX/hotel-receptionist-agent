"""
app/db/models/hotel_info.py
────────────────────────────
ORM model mapping to the HOTEL_INFO key-value config table.
Created by apply_schema_extensions.py.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import String, Text, TIMESTAMP, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base


class HotelInfo(Base):
    __tablename__ = "HOTEL_INFO"

    config_key: Mapped[str] = mapped_column(
        "config_key", String(100), primary_key=True
    )
    config_value: Mapped[str | None] = mapped_column(
        "config_value", Text, nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        "updated_at",
        TIMESTAMP,
        nullable=False,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )

    def __repr__(self) -> str:
        return f"<HotelInfo key={self.config_key!r}>"
