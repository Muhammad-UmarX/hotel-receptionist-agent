"""
app/db/repositories/hotel_info.py
──────────────────────────────────
HotelInfo repository — data-access layer for HOTEL_INFO key-value table.
"""
from __future__ import annotations

from typing import Sequence

from sqlalchemy import select

from app.db.models.hotel_info import HotelInfo
from app.db.repositories.base import BaseRepository


class HotelInfoRepository(BaseRepository[HotelInfo]):
    model_class = HotelInfo

    def get_by_key(self, config_key: str) -> HotelInfo | None:
        """Get a single configuration value by key."""
        return self._session.get(HotelInfo, config_key)

    def get_value(self, config_key: str, default: str | None = None) -> str | None:
        """Convenience: return just the value string, or default if not found."""
        record = self.get_by_key(config_key)
        if record is None:
            return default
        return record.config_value

    def get_all_config(self) -> dict[str, str | None]:
        """Return all config as a dict {key: value}."""
        stmt = select(HotelInfo)
        records = self._session.scalars(stmt).all()
        return {r.config_key: r.config_value for r in records}

    def set_value(self, config_key: str, config_value: str) -> HotelInfo:
        """Upsert a configuration value."""
        record = self.get_by_key(config_key)
        if record is None:
            record = HotelInfo(config_key=config_key, config_value=config_value)
            self._session.add(record)
        else:
            record.config_value = config_value
        self._session.flush()
        return record
