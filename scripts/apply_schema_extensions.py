"""
Database modification script — extends hotel_hk schema to support the agent.
Run once: python scripts/apply_schema_extensions.py

Changes:
  1. BOOKING table — adds BookingRef, CheckedIn_at, CheckedOut_at, Notes,
                      IdempotencyKey, version columns
  2. HOTEL_INFO table — key/value config store for hotel policies and info
  3. Seeds default hotel configuration values

Safe to re-run: all statements use IF NOT EXISTS or ON DUPLICATE KEY.
"""
import os
import sys

# Allow running from project root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import mysql.connector
from dotenv import load_dotenv

load_dotenv()

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USERNAME", "root"),
    "password": os.getenv("DB_PASS", ""),
    "database": os.getenv("DB_NAME", "hotel_hk"),
    "charset": "utf8mb4",
}

BOOKING_ALTERATIONS = [
    # BookingRef: human-readable reference like HK-202610-A3B7F
    """ALTER TABLE BOOKING
       ADD COLUMN BookingRef VARCHAR(20) NULL
       AFTER Created_at""",
    # Unique index on BookingRef
    """ALTER TABLE BOOKING
       ADD UNIQUE KEY uq_booking_ref (BookingRef)""",
    # Actual check-in timestamp
    """ALTER TABLE BOOKING
       ADD COLUMN CheckedIn_at DATETIME NULL
       AFTER BookingRef""",
    # Actual check-out timestamp
    """ALTER TABLE BOOKING
       ADD COLUMN CheckedOut_at DATETIME NULL
       AFTER CheckedIn_at""",
    # Free-text notes for the booking
    """ALTER TABLE BOOKING
       ADD COLUMN Notes TEXT NULL
       AFTER CheckedOut_at""",
    # Idempotency key supplied by the client to prevent duplicate bookings
    """ALTER TABLE BOOKING
       ADD COLUMN IdempotencyKey VARCHAR(64) NULL
       AFTER Notes""",
    # Unique index on IdempotencyKey
    """ALTER TABLE BOOKING
       ADD UNIQUE KEY uq_booking_idempotency (IdempotencyKey)""",
    # Optimistic locking version counter
    """ALTER TABLE BOOKING
       ADD COLUMN version INT UNSIGNED NOT NULL DEFAULT 1
       AFTER IdempotencyKey""",
]

CREATE_HOTEL_INFO = """
CREATE TABLE IF NOT EXISTS HOTEL_INFO (
  config_key   VARCHAR(100) NOT NULL,
  config_value TEXT         NULL,
  updated_at   TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
                            ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (config_key)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
"""

HOTEL_INFO_SEED = [
    ("hotel_name",          "Grand Hotel HK"),
    ("hotel_address",       "123 Harbour Road, Central, Hong Kong"),
    ("hotel_phone",         "+852-2000-0000"),
    ("hotel_email",         "info@grandhotelhk.com"),
    ("hotel_website",       "https://www.grandhotelhk.com"),
    ("checkin_time",        "14:00"),
    ("checkout_time",       "12:00"),
    ("early_checkin_allowed",  "true"),
    ("late_checkout_allowed",  "true"),
    ("wifi_name",           "GrandHotel_Guest"),
    ("wifi_password",       "Welcome2024!"),
    ("cancellation_policy", "Free cancellation up to 24 hours before check-in. "
                            "50% fee applies for late cancellations. "
                            "No refund for no-shows."),
    ("tax_rate_percent",    "10"),
    ("currency",            "HKD"),
    ("total_floors",        "5"),
    ("total_rooms",         "23"),
    ("restaurant_name",     "The Harbour Grill"),
    ("restaurant_hours",    "Breakfast 07:00-10:30 | Lunch 12:00-14:30 | Dinner 18:00-22:00"),
    ("pool_hours",          "07:00-22:00 daily"),
    ("gym_hours",           "06:00-23:00 daily"),
    ("parking_available",   "true"),
    ("pets_allowed",        "false"),
    ("smoking_policy",      "Non-smoking property. Designated smoking area at ground floor exit."),
]


def column_exists(cursor, table: str, column: str) -> bool:
    cursor.execute(
        "SELECT COUNT(*) FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s AND COLUMN_NAME = %s",
        (DB_CONFIG["database"], table, column),
    )
    return cursor.fetchone()[0] > 0


def index_exists(cursor, table: str, index_name: str) -> bool:
    cursor.execute(
        "SELECT COUNT(*) FROM information_schema.STATISTICS "
        "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s AND INDEX_NAME = %s",
        (DB_CONFIG["database"], table, index_name),
    )
    return cursor.fetchone()[0] > 0


def apply_extensions() -> None:
    conn = mysql.connector.connect(**DB_CONFIG)
    cursor = conn.cursor()

    print("=" * 60)
    print("Applying hotel_hk schema extensions …")
    print("=" * 60)

    # 1. BOOKING alterations
    new_columns = {
        "BookingRef":    "VARCHAR(20) NULL AFTER Created_at",
        "CheckedIn_at":  "DATETIME NULL",
        "CheckedOut_at": "DATETIME NULL",
        "Notes":         "TEXT NULL",
        "IdempotencyKey":"VARCHAR(64) NULL",
        "version":       "INT UNSIGNED NOT NULL DEFAULT 1",
    }
    new_indexes = {
        "uq_booking_ref":         "BookingRef",
        "uq_booking_idempotency": "IdempotencyKey",
    }

    for col, definition in new_columns.items():
        if column_exists(cursor, "BOOKING", col):
            print(f"  [SKIP]  BOOKING.{col} already exists")
        else:
            sql = f"ALTER TABLE BOOKING ADD COLUMN {col} {definition}"
            cursor.execute(sql)
            conn.commit()
            print(f"  [OK]    Added BOOKING.{col}")

    for idx_name, col in new_indexes.items():
        if index_exists(cursor, "BOOKING", idx_name):
            print(f"  [SKIP]  Index {idx_name} already exists")
        elif column_exists(cursor, "BOOKING", col):
            cursor.execute(f"ALTER TABLE BOOKING ADD UNIQUE KEY {idx_name} ({col})")
            conn.commit()
            print(f"  [OK]    Added index {idx_name}")

    # 2. HOTEL_INFO table
    cursor.execute(CREATE_HOTEL_INFO)
    conn.commit()
    print("  [OK]    HOTEL_INFO table ready")

    # 3. Seed hotel info
    for key, value in HOTEL_INFO_SEED:
        cursor.execute(
            "INSERT INTO HOTEL_INFO (config_key, config_value) VALUES (%s, %s) "
            "ON DUPLICATE KEY UPDATE config_value = VALUES(config_value)",
            (key, value),
        )
    conn.commit()
    print(f"  [OK]    Seeded {len(HOTEL_INFO_SEED)} HOTEL_INFO rows")

    cursor.close()
    conn.close()
    print("=" * 60)
    print("Schema extensions applied successfully.")
    print("=" * 60)


if __name__ == "__main__":
    apply_extensions()
