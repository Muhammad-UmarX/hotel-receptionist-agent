"""
scripts/create_slice_docs.py
────────────────────────────
Generates professional Word (.docx) documentation files for Slice 1 and Slice 2,
including architectural descriptions, components implemented, and separate step-by-step
testing instructions for each slice.
"""
from __future__ import annotations

import os
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn


def set_cell_background(cell, fill_hex: str):
    """Sets background color of a table cell."""
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tc_pr.append(shd)


def style_document(doc: Document):
    """Applies clean typography and margins."""
    for section in doc.sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)

    # Normal style
    style_normal = doc.styles["Normal"]
    style_normal.font.name = "Calibri"
    style_normal.font.size = Pt(11)
    style_normal.font.color.rgb = RGBColor(0x22, 0x22, 0x22)


def add_callout(doc: Document, text: str, title: str = "NOTE"):
    """Adds a callout box table."""
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    set_cell_background(cell, "F0F4F8")
    cell.width = Inches(6.5)

    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.left_indent = Inches(0.15)
    p.paragraph_format.right_indent = Inches(0.15)

    run_title = p.add_run(f"[{title}] ")
    run_title.bold = True
    run_title.font.color.rgb = RGBColor(0x0F, 0x4C, 0x81)

    run_text = p.add_run(text)
    run_text.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
    doc.add_paragraph()


def add_code_block(doc: Document, code_text: str):
    """Adds a shaded block for terminal commands or code."""
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    set_cell_background(cell, "2D3748")
    cell.width = Inches(6.5)

    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.left_indent = Inches(0.15)
    p.paragraph_format.right_indent = Inches(0.15)

    run = p.add_run(code_text)
    run.font.name = "Consolas"
    run.font.size = Pt(9.5)
    run.font.color.rgb = RGBColor(0xF7, 0xFA, 0xFC)
    doc.add_paragraph()


def build_slice_1_doc():
    doc = Document()
    style_document(doc)

    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_before = Pt(0)
    p_title.paragraph_format.space_after = Pt(4)
    r_title = p_title.add_run("Slice 1: Foundation & Domain Core")
    r_title.bold = True
    r_title.font.size = Pt(22)
    r_title.font.color.rgb = RGBColor(0x0F, 0x4C, 0x81)

    p_sub = doc.add_paragraph()
    p_sub.paragraph_format.space_after = Pt(16)
    r_sub = p_sub.add_run("Hotel Receptionist AI Agent — Architecture & Verification Guide")
    r_sub.font.size = Pt(13)
    r_sub.font.color.rgb = RGBColor(0x66, 0x66, 0x66)

    add_callout(
        doc,
        "Status: COMPLETED & VERIFIED. All 78/78 unit tests pass with zero external dependencies.",
        title="SLICE STATUS: COMPLETED",
    )

    h1 = doc.add_heading("1. Executive Summary", level=1)
    h1.style.font.color.rgb = RGBColor(0x0F, 0x4C, 0x81)
    doc.add_paragraph(
        "Slice 1 establishes the operational and domain backbone for the Hotel Receptionist Agent system. "
        "It provides deterministic configuration management, secure structured logging with automated credential redaction, "
        "strongly-typed domain exceptions, pure domain business logic (free of I/O or database dependencies), "
        "and production-grade SQLAlchemy 2.0 ORM mappings with schema extensions for optimistic locking and idempotency."
    )

    h2 = doc.add_heading("2. Modules & Capabilities Implemented", level=1)
    h2.style.font.color.rgb = RGBColor(0x0F, 0x4C, 0x81)

    table_data = [
        ("Module Path", "Responsibility", "Key Features"),
        (
            "app/core/config.py",
            "Configuration & Environment",
            "Pydantic-Settings BaseSettings; validated .env parsing; database connection string builder; CORS origin normalizer; environment flags (is_production, is_test).",
        ),
        (
            "app/core/exceptions.py",
            "Domain Exception Hierarchy",
            "Rooted at HotelAppException. Carries machine-readable error codes (e.g. ROOM_UNAVAILABLE, INVALID_DATE_RANGE), HTTP status code mappings, and safe customer-facing messages.",
        ),
        (
            "app/core/logging.py",
            "Structured & Redacted Logging",
            "JSON-compatible log formatting; regex-based scrubber redacting passwords, API keys, tokens, and credit card numbers from logs; rotating file handler.",
        ),
        (
            "app/core/security.py",
            "Authentication & RBAC",
            "JWT token issue & cryptographic verification; password hashing via bcrypt; role-based access control (Role enum: guest, receptionist, manager, admin, cleaner, maintenance); dev-bypass mode.",
        ),
        (
            "app/domain/enums.py",
            "Domain Enums & State Machines",
            "RoomType, RoomStatus, BookingStatus, PaymentStatus, TaskStatus, MaintenanceStatus, UserRole. Provides .is_active, .is_terminal, and .is_bookable status properties.",
        ),
        (
            "app/domain/rules.py",
            "Pure Domain Business Rules",
            "Date range validation (past-date blocking, check-in < check-out); Decimal arithmetic pricing calculation; E.164 phone & RFC email validation; state transition matrix guards; check-in/out eligibility checks.",
        ),
        (
            "app/domain/policies.py",
            "Hotel Policies & Fee Calculations",
            "24-hour free cancellation window, 50% late cancellation penalty, 0% refund for no-shows; early check-in and late check-out fee and availability policies.",
        ),
        (
            "app/db/engine.py & session.py",
            "Database Engine & Lifecycle",
            "SQLAlchemy 2.0 create_engine with connection pooling (pool_size=10, max_overflow=20); context-managed get_db_session() and transactional() session wrappers.",
        ),
        (
            "app/db/models/",
            "Declarative ORM Layer",
            "Models: Customer, Room, Booking, Payment, Staff, CleaningTask, MaintenanceRequest, HotelInfo. Includes schema extensions (BookingRef, IdempotencyKey, version, CheckedIn_at, CheckedOut_at).",
        ),
    ]

    tbl = doc.add_table(rows=len(table_data), cols=3)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    for r_idx, row in enumerate(table_data):
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx, c_idx)
            cell.text = val
            if r_idx == 0:
                set_cell_background(cell, "0F4C81")
                for p in cell.paragraphs:
                    for r in p.runs:
                        r.bold = True
                        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            else:
                if r_idx % 2 == 1:
                    set_cell_background(cell, "F7FAFC")
                p = cell.paragraphs[0]
                p.paragraph_format.space_before = Pt(3)
                p.paragraph_format.space_after = Pt(3)

    doc.add_paragraph()

    h3 = doc.add_heading("3. Step-by-Step Instructions to Test Slice 1", level=1)
    h3.style.font.color.rgb = RGBColor(0x0F, 0x4C, 0x81)

    doc.add_paragraph(
        "Slice 1 tests are completely isolated unit tests. They validate all pure domain logic, mathematical pricing, "
        "date validations, and status transition rules without touching MySQL or third-party APIs."
    )

    doc.add_heading("Test Command:", level=2)
    add_code_block(
        doc,
        "x:\\LangGraph\\Projects\\hotel_receptionist\\hra_venv\\Scripts\\python.exe -m pytest tests/unit/test_rules.py -v",
    )

    doc.add_heading("What This Tests:", level=2)
    tests_summary = [
        ("Booking Date Validation", "Rejects check-in dates in the past, enforces check-out > check-in, prevents reservations exceeding maximum allowed duration."),
        ("Financial Precision", "Verifies all prices and taxes are computed using Python Decimal (never floating point) to prevent round-off errors."),
        ("Status Transitions", "Asserts that valid state transitions succeed (e.g. RESERVED -> CHECKED_IN) and invalid transitions raise InvalidStatusTransitionError (e.g. RESERVED -> CHECKED_OUT, CANCELLED -> CHECKED_IN)."),
        ("Room State Transitions", "Enforces that dirty rooms cannot become occupied without being cleaned first (OCCUPIED -> DIRTY -> CLEANING -> AVAILABLE)."),
        ("Contact Validation", "Tests strict regex parsing for valid/invalid international phone numbers and email formats."),
        ("Eligibility Checks", "Confirms check-in is only permitted on the arrival date for active bookings, and check-out is only allowed for currently checked-in guests."),
        ("Policy Calculation", "Evaluates cancellation fee rules (100% refund outside 24 hours, 50% within 24 hours, 0% on no-show)."),
    ]
    for name, desc in tests_summary:
        p = doc.add_paragraph(style="List Bullet")
        r = p.add_run(f"{name}: ")
        r.bold = True
        p.add_run(desc)

    doc.add_heading("Expected Output:", level=2)
    add_code_block(
        doc,
        "============================= test session starts =============================\n"
        "collected 78 items\n"
        "tests/unit/test_rules.py::TestBookingDateValidation::test_valid_future_dates PASSED\n"
        "...\n"
        "============================== 78 passed in 0.58s =============================="
    )

    out_path = r"x:\LangGraph\Projects\hotel_receptionist\Slice_1_Foundation.docx"
    doc.save(out_path)
    print(f"Saved: {out_path}")


def build_slice_2_doc():
    doc = Document()
    style_document(doc)

    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_before = Pt(0)
    p_title.paragraph_format.space_after = Pt(4)
    r_title = p_title.add_run("Slice 2: Repositories & Data Access")
    r_title.bold = True
    r_title.font.size = Pt(22)
    r_title.font.color.rgb = RGBColor(0x0F, 0x4C, 0x81)

    p_sub = doc.add_paragraph()
    p_sub.paragraph_format.space_after = Pt(16)
    r_sub = p_sub.add_run("Hotel Receptionist AI Agent — Data Layer & Database Integration Guide")
    r_sub.font.size = Pt(13)
    r_sub.font.color.rgb = RGBColor(0x66, 0x66, 0x66)

    add_callout(
        doc,
        "Status: COMPLETED & VERIFIED. All 38/38 integration tests pass against live MySQL DB with per-test transaction rollback.",
        title="SLICE STATUS: COMPLETED",
    )

    h1 = doc.add_heading("1. Executive Summary", level=1)
    h1.style.font.color.rgb = RGBColor(0x0F, 0x4C, 0x81)
    doc.add_paragraph(
        "Slice 2 delivers the complete data access layer (Repository Pattern) for the Hotel Receptionist system. "
        "All repositories cleanly decouple SQL persistence from business logic, enforce session injection "
        "(repositories never instantiate or close sessions), provide atomic transactional safety, "
        "and handle complex domain queries like half-open interval room overlap math and optimistic locking."
    )

    h2 = doc.add_heading("2. Modules & Capabilities Implemented", level=1)
    h2.style.font.color.rgb = RGBColor(0x0F, 0x4C, 0x81)

    table_data = [
        ("Repository Class", "File Location", "Specialized Methods & Capabilities"),
        (
            "BaseRepository[T]",
            "app/db/repositories/base.py",
            "Generic CRUD base: get_by_id, list_all, create, update, delete, count, exists. Enforces injected SQLAlchemy sessions.",
        ),
        (
            "CustomerRepository",
            "app/db/repositories/customer.py",
            "get_by_phone (unique lookup), get_by_email, search_by_name (case-insensitive substring lookup).",
        ),
        (
            "RoomRepository",
            "app/db/repositories/room.py",
            "get_by_room_no, list_by_type, get_available_rooms(checkin, checkout, room_type, guests) using NOT (Checkout <= checkin OR Checkin >= checkout) half-open interval math, get_occupancy_summary, get_by_id_for_update.",
        ),
        (
            "BookingRepository",
            "app/db/repositories/booking.py",
            "get_by_ref (unique human-readable reference), get_by_idempotency_key (prevent duplicate bookings), list_by_customer, list_by_status, list_arrivals_on, list_departures_on, list_overdue_checkouts, update_with_optimistic_lock, get_by_id_for_update.",
        ),
        (
            "CleaningTaskRepository",
            "app/db/repositories/cleaning_task.py",
            "list_by_room, list_by_staff, list_pending_tasks.",
        ),
        (
            "MaintenanceRequestRepository",
            "app/db/repositories/maintenance_request.py",
            "list_by_room, list_open_requests.",
        ),
        (
            "HotelInfoRepository",
            "app/db/repositories/hotel_info.py",
            "get_value, get_value_with_default, get_all_config, set_value (upsert on duplicate key).",
        ),
    ]

    tbl = doc.add_table(rows=len(table_data), cols=3)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    for r_idx, row in enumerate(table_data):
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx, c_idx)
            cell.text = val
            if r_idx == 0:
                set_cell_background(cell, "0F4C81")
                for p in cell.paragraphs:
                    for r in p.runs:
                        r.bold = True
                        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            else:
                if r_idx % 2 == 1:
                    set_cell_background(cell, "F7FAFC")
                p = cell.paragraphs[0]
                p.paragraph_format.space_before = Pt(3)
                p.paragraph_format.space_after = Pt(3)

    doc.add_paragraph()

    h3 = doc.add_heading("3. Architectural Highlights & Concurrency Guarantees", level=1)
    h3.style.font.color.rgb = RGBColor(0x0F, 0x4C, 0x81)

    highlights = [
        (
            "Session Injection (No Session Ownership)",
            "Repositories never create or close sessions. A SQLAlchemy Session is passed into every method call. This ensures transactions can span multiple repository calls within a service without creating fragmented connections.",
        ),
        (
            "Correct Half-Open Interval Availability",
            "Rooms can be checked into on the same day another guest checks out. The availability query strictly avoids date overlaps by searching for existing active reservations using: NOT (CheckOut_date <= checkin OR CheckIn_date >= checkout).",
        ),
        (
            "Dual Concurrency Control",
            "Supports both Optimistic Locking via a version counter on bookings (update_with_optimistic_lock) for high-concurrency web updates and Pessimistic Locking (SELECT ... FOR UPDATE) for critical agent workflows.",
        ),
        (
            "Idempotency Guarantee",
            "Every reservation can carry an IdempotencyKey. The booking repository verifies whether an identical key was already submitted before creating duplicate records.",
        ),
    ]
    for title, desc in highlights:
        p = doc.add_paragraph(style="List Bullet")
        r = p.add_run(f"{title}: ")
        r.bold = True
        p.add_run(desc)

    h4 = doc.add_heading("4. Step-by-Step Instructions to Test Slice 2", level=1)
    h4.style.font.color.rgb = RGBColor(0x0F, 0x4C, 0x81)

    doc.add_paragraph(
        "Slice 2 tests run against your live MySQL 'hotel_hk' database. "
        "Crucially, tests/integration/conftest.py wraps every single test in a database transaction that is rolled back "
        "immediately upon completion. No test inserts or updates will permanently alter your existing database records."
    )

    doc.add_heading("Prerequisite:", level=2)
    doc.add_paragraph("Ensure MySQL is running on localhost:3306 and .env contains the correct DB_PASS.")

    doc.add_heading("Test Command (Slice 2 Only):", level=2)
    add_code_block(
        doc,
        "x:\\LangGraph\\Projects\\hotel_receptionist\\hra_venv\\Scripts\\python.exe -m pytest tests/integration/test_repositories.py -v",
    )

    doc.add_heading("Test Command (Full Suite — Slice 1 + Slice 2):", level=2)
    add_code_block(
        doc,
        "x:\\LangGraph\\Projects\\hotel_receptionist\\hra_venv\\Scripts\\python.exe -m pytest tests/ -v",
    )

    doc.add_heading("What This Tests (38 Integration Tests):", level=2)
    tests_summary = [
        ("Customer Repository (6 tests)", "Customer creation, unique phone constraint enforcement, case-insensitive name searching, non-existent phone lookup handling."),
        ("Room Repository (7 tests)", "Room retrieval by room number, listing rooms by type, available rooms query for future dates, capacity and type filters, live occupancy summary calculation."),
        ("Booking Repository (12 tests)", "Booking creation, booking lookup by BookingRef, IdempotencyKey lookup, customer booking history, date-range filtering, optimistic lock success, optimistic lock collision detection (stale version), eager-loading customer/room relationships."),
        ("Cleaning Task Repository (3 tests)", "Task creation, listing tasks by room, filtering pending housekeeping tasks."),
        ("Maintenance Repository (3 tests)", "Ticket creation, listing issues by room, querying active/open maintenance requests."),
        ("Hotel Info Repository (7 tests)", "Fetching hotel name/wifi/policy configs, default fallback values, dictionary export of all configs, insert vs update upsert behavior."),
    ]
    for name, desc in tests_summary:
        p = doc.add_paragraph(style="List Bullet")
        r = p.add_run(f"{name}: ")
        r.bold = True
        p.add_run(desc)

    doc.add_heading("Expected Output:", level=2)
    add_code_block(
        doc,
        "============================= test session starts =============================\n"
        "collected 38 items\n"
        "tests/integration/test_repositories.py::TestCustomerRepository::test_get_existing_customer PASSED\n"
        "...\n"
        "tests/integration/test_repositories.py::TestHotelInfoRepository::test_count PASSED\n"
        "============================== 38 passed in 0.79s =============================="
    )

    out_path = r"x:\LangGraph\Projects\hotel_receptionist\Slice_2_Repositories.docx"
    doc.save(out_path)
    print(f"Saved: {out_path}")


if __name__ == "__main__":
    build_slice_1_doc()
    build_slice_2_doc()
