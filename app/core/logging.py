"""
app/core/logging.py
───────────────────
Structured JSON logging setup for the hotel receptionist agent.

Features:
  - JSON-formatted log records for machine parsing
  - Console handler (always on) + rotating file handler
  - Log-level and destination configured through Settings
  - Redaction of sensitive fields (passwords, tokens, keys)
  - Consistent application-wide logger hierarchy under "hotel_agent"
  - Correlation ID support via contextvars (set per request by middleware)

Usage:
    from app.core.logging import get_logger
    logger = get_logger(__name__)
    logger.info("booking_created", extra={"booking_id": 123, "room_id": 5})
"""
from __future__ import annotations

import logging
import logging.handlers
import os
import re
from contextvars import ContextVar
from typing import Any

from pythonjsonlogger import jsonlogger

# Context variable holding the current request's correlation ID.
# Set by request middleware; read by the JSON formatter.
correlation_id_var: ContextVar[str | None] = ContextVar(
    "correlation_id", default=None
)

# Patterns for fields that must be redacted in log output
_SENSITIVE_FIELD_PATTERNS = re.compile(
    r"(password|passwd|token|secret|api_key|apikey|authorization|db_pass|jwt)",
    re.IGNORECASE,
)

_SENTINEL = object()


def _redact_sensitive(record_dict: dict[str, Any]) -> dict[str, Any]:
    """Replace values of known-sensitive keys with REDACTED."""
    return {
        k: "REDACTED" if _SENSITIVE_FIELD_PATTERNS.search(k) else v
        for k, v in record_dict.items()
    }


class HotelJsonFormatter(jsonlogger.JsonFormatter):
    """
    Extends python-json-logger with:
      - Automatic correlation_id injection from context
      - Redaction of sensitive extra fields
      - Consistent field names
    """

    def add_fields(
        self,
        log_record: dict[str, Any],
        record: logging.LogRecord,
        message_dict: dict[str, Any],
    ) -> None:
        super().add_fields(log_record, record, message_dict)

        # Inject correlation ID
        cid = correlation_id_var.get(None)
        if cid:
            log_record["correlation_id"] = cid

        # Standardize field names
        log_record.setdefault("level", record.levelname)
        log_record.setdefault("logger", record.name)

        # Redact sensitive fields
        for key in list(log_record.keys()):
            if _SENSITIVE_FIELD_PATTERNS.search(key):
                log_record[key] = "REDACTED"


def setup_logging(
    level: str = "INFO",
    log_file: str | None = "logs/app.log",
    max_bytes: int = 10 * 1024 * 1024,
    backup_count: int = 5,
) -> None:
    """
    Initialize application logging.
    Must be called once at application startup before any logger is used.

    Args:
        level:        Minimum log level (DEBUG, INFO, WARNING, ERROR, CRITICAL).
        log_file:     Path for the rotating file log. None disables file logging.
        max_bytes:    Maximum size before rotation.
        backup_count: Number of rotated files to keep.
    """
    root_logger = logging.getLogger("hotel_agent")
    root_logger.setLevel(level)

    # Prevent duplicate handlers if called multiple times (e.g., in tests)
    if root_logger.handlers:
        root_logger.handlers.clear()

    formatter = HotelJsonFormatter(
        fmt="%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )

    # Console handler (always on)
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.setLevel(level)
    root_logger.addHandler(console_handler)

    # Rotating file handler
    if log_file:
        log_dir = os.path.dirname(log_file)
        if log_dir:
            os.makedirs(log_dir, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            filename=log_file,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        file_handler.setLevel(level)
        root_logger.addHandler(file_handler)

    # Silence noisy third-party loggers at WARNING level unless debugging
    for noisy_logger in ("sqlalchemy.engine", "httpx", "httpcore", "urllib3"):
        logging.getLogger(noisy_logger).setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """
    Return a logger namespaced under the application root "hotel_agent".

    Args:
        name: Typically __name__ from the calling module.

    Returns:
        A Logger instance that participates in the configured hierarchy.
    """
    # Strip leading "app." from the module name for cleaner log records
    clean_name = name.removeprefix("app.")
    return logging.getLogger(f"hotel_agent.{clean_name}")
