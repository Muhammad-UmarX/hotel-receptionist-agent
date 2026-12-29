"""
Container entrypoint for Hotel Receptionist AI Agent.
1. Waits for MySQL to accept connections.
2. Applies idempotent schema extensions (BOOKING columns + HOTEL_INFO).
3. Replaces the process with uvicorn serving app.main:app on 0.0.0.0:8000.
"""

from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pymysql

from scripts.apply_schema_extensions import DB_CONFIG, apply_extensions


def wait_for_db(max_attempts: int = 30, delay_seconds: float = 2.0) -> None:
    for attempt in range(1, max_attempts + 1):
        try:
            conn = pymysql.connect(**DB_CONFIG, connect_timeout=5)
            conn.close()
            print(f"[entrypoint] Database ready ({DB_CONFIG['host']}:{DB_CONFIG['port']}).")
            return
        except Exception as exc:
            print(
                f"[entrypoint] Waiting for database ({attempt}/{max_attempts}): {exc}",
                flush=True,
            )
            time.sleep(delay_seconds)
    raise SystemExit("[entrypoint] Timed out waiting for database.")


def main() -> None:
    wait_for_db()
    apply_extensions()

    port = os.getenv("PORT", "8000")
    workers = os.getenv("UVICORN_WORKERS", "1")
    cmd = [
        "uvicorn",
        "app.main:app",
        "--host",
        "0.0.0.0",
        "--port",
        port,
        "--workers",
        workers,
    ]
    print(f"[entrypoint] Starting server: {' '.join(cmd)}", flush=True)
    os.execvp(cmd[0], cmd)


if __name__ == "__main__":
    main()
