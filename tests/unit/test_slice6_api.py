"""
tests/unit/test_slice6_api.py
─────────────────────────────
Comprehensive unit tests for Slice 6 (FastAPI Application Layer):
  - Health & readiness probes (/health, /health/ready, /)
  - Authentication & token issuance (/api/v1/auth/token)
  - Centralized exception mapping to HTTP status codes (401, 403, 404, 409, 422, 400)
  - Direct REST APIs (Rooms, Availability, Reservations, Operations)
  - Role-based authorization controls (Guest vs Staff vs Manager)
  - Conversational Agent endpoints (/api/v1/chat, /api/v1/chat/approve, /api/v1/chat/history)
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage

from app.agent.tools import HotelServices
from app.api.dependencies import get_compiled_graph, get_db_session, get_services
from app.core.exceptions import (
    BusinessRuleViolation,
    IdempotentDuplicateError,
    InvalidDateRangeError,
    RoomNotFoundError,
)
from app.core.security import create_access_token
from app.domain.enums import (
    ActorRole,
    ApprovalCategory,
    ApprovalStatus,
    BookingStatus,
    RoomStatus,
    RoomType,
)
from app.main import create_app
from app.schemas.booking import (
    BookingCancellationDTO,
    BookingDTO,
    CheckInResultDTO,
    CheckOutResultDTO,
)
from app.schemas.operations import DailyOperationalReportDTO
from app.schemas.room import OccupancySummaryDTO, RoomDTO, RoomRateQuoteDTO

# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────


@pytest.fixture()
def mock_services():
    services = MagicMock(spec=HotelServices)
    services.hotel_info = MagicMock()
    services.availability = MagicMock()
    services.guests = MagicMock()
    services.reservations = MagicMock()
    services.checkin_out = MagicMock()
    services.rooms = MagicMock()
    services.housekeeping = MagicMock()
    services.reporting = MagicMock()
    return services


@pytest.fixture()
def mock_graph():
    graph = MagicMock()
    return graph


@pytest.fixture()
def mock_db_session():
    session = MagicMock()
    return session


@pytest.fixture()
def client(mock_services, mock_graph, mock_db_session):
    test_app = create_app()

    # Apply dependency overrides
    test_app.dependency_overrides[get_services] = lambda: mock_services
    test_app.dependency_overrides[get_compiled_graph] = lambda: mock_graph
    test_app.dependency_overrides[get_db_session] = lambda: mock_db_session

    with TestClient(test_app) as test_client:
        yield test_client

    test_app.dependency_overrides.clear()


@pytest.fixture()
def guest_token():
    return create_access_token(
        actor_id="guest_1",
        role=ActorRole.GUEST,
        customer_id=1,
        name="Alice Guest",
    )


@pytest.fixture()
def staff_token():
    return create_access_token(
        actor_id="staff_10",
        role=ActorRole.RECEPTIONIST,
        staff_id=10,
        name="Bob Receptionist",
    )


# ─────────────────────────────────────────────────────────────────────────────
# 1. Health & Root Endpoints
# ─────────────────────────────────────────────────────────────────────────────


class TestHealthAndMetaEndpoints:
    def test_root_endpoint(self, client):
        res = client.get("/")
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "online"
        assert "version" in data
        assert "docs" in data

    def test_liveness_probes(self, client):
        # Root level /health
        res1 = client.get("/health")
        assert res1.status_code == 200
        assert res1.json()["status"] == "ok"

        # Versioned /api/v1/health
        res2 = client.get("/api/v1/health")
        assert res2.status_code == 200
        assert res2.json()["status"] == "ok"

    def test_readiness_probe(self, client, mock_db_session):
        res = client.get("/health/ready")
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "ready"
        assert data["database"] == "connected"
        mock_db_session.execute.assert_called_once()


# ─────────────────────────────────────────────────────────────────────────────
# 2. Authentication & Token Endpoints
# ─────────────────────────────────────────────────────────────────────────────


class TestAuthEndpoints:
    def test_issue_token_success(self, client):
        payload = {
            "actor_id": "test_user_42",
            "role": "GUEST",
            "name": "Test User",
            "customer_id": 42,
            "expires_in_minutes": 30,
        }
        res = client.post("/api/v1/auth/token", json=payload)
        assert res.status_code == 200
        body = res.json()
        assert body["success"] is True
        token_data = body["data"]
        assert token_data["token_type"] == "Bearer"
        assert token_data["role"].lower() == "guest"
        assert token_data["expires_in_minutes"] == 30
        assert "access_token" in token_data

    def test_issue_token_invalid_role(self, client):
        payload = {
            "actor_id": "bad_actor",
            "role": "SUPERUSER_INVALID",
        }
        res = client.post("/api/v1/auth/token", json=payload)
        assert res.status_code == 422
        body = res.json()
        assert body["success"] is False
        assert body["error"]["error_code"] == "REQUEST_VALIDATION_ERROR"


# ─────────────────────────────────────────────────────────────────────────────
# 3. Centralized Exception Handlers
# ─────────────────────────────────────────────────────────────────────────────


class TestExceptionHandlers:
    def test_404_not_found_mapping(self, client, mock_services):
        mock_services.rooms.get_room.side_effect = RoomNotFoundError(
            "Room not found", details={"room_id": 999}
        )
        res = client.get("/api/v1/rooms/999")
        assert res.status_code == 404
        body = res.json()
        assert body["success"] is False
        assert body["error"]["error_code"] == "ROOM_NOT_FOUND"
        assert body["error"]["details"]["room_id"] == 999

    def test_422_domain_validation_mapping(self, client, mock_services):
        mock_services.availability.search_available_rooms.side_effect = InvalidDateRangeError(
            "Invalid dates"
        )
        res = client.get("/api/v1/rooms/availability?check_in=2026-12-10&check_out=2026-12-05")
        assert res.status_code == 422
        body = res.json()
        assert body["success"] is False
        assert body["error"]["error_code"] == "INVALID_DATE_RANGE"

    def test_409_conflict_mapping(self, client, mock_services, staff_token):
        mock_services.reservations.create_reservation.side_effect = IdempotentDuplicateError(
            "Duplicate idempotency key", details={"existing_id": 12}
        )
        payload = {
            "customer_id": 1,
            "room_id": 101,
            "check_in": "2026-12-01",
            "check_out": "2026-12-04",
            "guest_count": 2,
            "total_price": "300.00",
        }
        headers = {"Authorization": f"Bearer {staff_token}"}
        res = client.post("/api/v1/reservations", json=payload, headers=headers)
        assert res.status_code == 409
        body = res.json()
        assert body["success"] is False
        assert body["error"]["error_code"] == "IDEMPOTENT_DUPLICATE"

    def test_400_business_rule_violation_mapping(self, client, mock_services, staff_token):
        mock_services.checkin_out.check_in.side_effect = BusinessRuleViolation(
            "Booking is already checked out"
        )
        headers = {"Authorization": f"Bearer {staff_token}"}
        res = client.post("/api/v1/operations/check-in", json={"booking_id": 5}, headers=headers)
        assert res.status_code == 400
        body = res.json()
        assert body["success"] is False
        assert body["error"]["error_code"] == "BUSINESS_RULE_VIOLATION"


# ─────────────────────────────────────────────────────────────────────────────
# 4. Rooms & Availability Endpoints
# ─────────────────────────────────────────────────────────────────────────────


class TestRoomsEndpoints:
    def test_search_availability(self, client, mock_services):
        quote = RoomRateQuoteDTO(
            room_id=1,
            room_no="101",
            room_type=RoomType.DELUXE,
            capacity=2,
            nights=3,
            nightly_rate=Decimal("150.00"),
            subtotal=Decimal("450.00"),
            tax_rate_percent=Decimal("10"),
            tax_amount=Decimal("45.00"),
            total_estimated_cost=Decimal("495.00"),
            check_in=date(2026, 12, 1),
            check_out=date(2026, 12, 4),
            is_available=True,
        )
        mock_services.availability.search_available_rooms.return_value = [quote]

        res = client.get(
            "/api/v1/rooms/availability?check_in=2026-12-01&check_out=2026-12-04&guests=2"
        )
        assert res.status_code == 200
        body = res.json()
        assert body["success"] is True
        assert len(body["data"]) == 1
        assert body["data"][0]["room_no"] == "101"
        assert body["data"][0]["total_estimated_cost"] == "495.00"

    def test_get_room_by_id(self, client, mock_services):
        room = RoomDTO(
            room_id=1,
            room_no="101",
            room_type=RoomType.STANDARD,
            capacity=2,
            base_price=Decimal("100.00"),
            status=RoomStatus.AVAILABLE,
        )
        mock_services.rooms.get_room.return_value = room

        res = client.get("/api/v1/rooms/1")
        assert res.status_code == 200
        assert res.json()["data"]["room_no"] == "101"

    def test_list_rooms(self, client, mock_services):
        mock_services.rooms.list_rooms.return_value = []
        res = client.get("/api/v1/rooms")
        assert res.status_code == 200
        assert res.json()["data"] == []


# ─────────────────────────────────────────────────────────────────────────────
# 5. Reservations Endpoints
# ─────────────────────────────────────────────────────────────────────────────


class TestReservationsEndpoints:
    def test_create_reservation_success(self, client, mock_services, guest_token):
        booking = BookingDTO(
            booking_id=10,
            booking_ref="BK-20261201-ABCD",
            customer_id=1,
            room_id=101,
            room_no="101",
            room_type=RoomType.DELUXE,
            check_in=date(2026, 12, 1),
            check_out=date(2026, 12, 4),
            guest_count=2,
            total_price=Decimal("495.00"),
            status=BookingStatus.RESERVED,
            created_at=datetime.now(UTC),
        )
        mock_services.reservations.create_reservation.return_value = booking

        payload = {
            "customer_id": 1,
            "room_id": 101,
            "check_in": "2026-12-01",
            "check_out": "2026-12-04",
            "guest_count": 2,
            "total_price": "495.00",
        }
        headers = {
            "Authorization": f"Bearer {guest_token}",
            "Idempotency-Key": "idem-key-12345",
        }
        res = client.post("/api/v1/reservations", json=payload, headers=headers)
        assert res.status_code == 201
        body = res.json()
        assert body["success"] is True
        assert body["data"]["booking_ref"] == "BK-20261201-ABCD"

    def test_create_reservation_guest_cannot_book_for_other(self, client, guest_token):
        # Guest token has customer_id=1, but payload requests customer_id=99
        payload = {
            "customer_id": 99,
            "room_id": 101,
            "check_in": "2026-12-01",
            "check_out": "2026-12-04",
            "guest_count": 2,
            "total_price": "495.00",
        }
        headers = {"Authorization": f"Bearer {guest_token}"}
        res = client.post("/api/v1/reservations", json=payload, headers=headers)
        assert res.status_code == 403
        body = res.json()
        assert body["error"]["error_code"] == "AUTHORIZATION_DENIED"

    def test_get_reservation_owner_allowed(self, client, mock_services, guest_token):
        booking = BookingDTO(
            booking_id=10,
            booking_ref="BK-20261201-ABCD",
            customer_id=1,  # Matches token
            room_id=101,
            room_no="101",
            room_type=RoomType.DELUXE,
            check_in=date(2026, 12, 1),
            check_out=date(2026, 12, 4),
            guest_count=2,
            total_price=Decimal("495.00"),
            status=BookingStatus.RESERVED,
            created_at=datetime.now(UTC),
        )
        mock_services.reservations.get_reservation.return_value = booking

        headers = {"Authorization": f"Bearer {guest_token}"}
        res = client.get("/api/v1/reservations/10", headers=headers)
        assert res.status_code == 200
        assert res.json()["data"]["booking_id"] == 10

    def test_get_reservation_non_owner_forbidden(self, client, mock_services, guest_token):
        booking = BookingDTO(
            booking_id=10,
            booking_ref="BK-20261201-ABCD",
            customer_id=99,  # Belongs to customer 99, token is customer 1
            room_id=101,
            room_no="101",
            room_type=RoomType.DELUXE,
            check_in=date(2026, 12, 1),
            check_out=date(2026, 12, 4),
            guest_count=2,
            total_price=Decimal("495.00"),
            status=BookingStatus.RESERVED,
            created_at=datetime.now(UTC),
        )
        mock_services.reservations.get_reservation.return_value = booking

        headers = {"Authorization": f"Bearer {guest_token}"}
        res = client.get("/api/v1/reservations/10", headers=headers)
        assert res.status_code == 403

    def test_cancel_reservation_owner(self, client, mock_services, guest_token):
        booking = BookingDTO(
            booking_id=10,
            booking_ref="BK-10",
            customer_id=1,
            room_id=101,
            room_no="101",
            room_type=RoomType.DELUXE,
            check_in=date(2026, 12, 1),
            check_out=date(2026, 12, 4),
            guest_count=2,
            total_price=Decimal("495.00"),
            status=BookingStatus.RESERVED,
            created_at=datetime.now(UTC),
        )
        cancellation = BookingCancellationDTO(
            booking_id=10,
            booking_ref="BK-10",
            status=BookingStatus.CANCELLED,
            cancellation_fee_percent=Decimal("0.00"),
            cancellation_fee=Decimal("0.00"),
            refund_amount=Decimal("495.00"),
            cancelled_at=datetime.now(UTC),
        )
        mock_services.reservations.get_reservation.return_value = booking
        mock_services.reservations.cancel_reservation.return_value = cancellation

        headers = {"Authorization": f"Bearer {guest_token}"}
        res = client.post("/api/v1/reservations/10/cancel?reason=ScheduleChange", headers=headers)
        assert res.status_code == 200
        assert res.json()["data"]["status"] == "CANCELLED"


# ─────────────────────────────────────────────────────────────────────────────
# 6. Operations Endpoints & Role Restrictions
# ─────────────────────────────────────────────────────────────────────────────


class TestOperationsEndpoints:
    def test_check_in_guest_role_forbidden(self, client, guest_token):
        headers = {"Authorization": f"Bearer {guest_token}"}
        res = client.post("/api/v1/operations/check-in", json={"booking_id": 10}, headers=headers)
        assert res.status_code == 403
        assert res.json()["error"]["error_code"] == "AUTHORIZATION_DENIED"

    def test_check_in_staff_success(self, client, mock_services, staff_token):
        result = CheckInResultDTO(
            booking_id=10,
            booking_ref="BK-10",
            room_id=101,
            room_no="101",
            checked_in_at=datetime.now(UTC),
            status=BookingStatus.CHECKED_IN,
        )
        mock_services.checkin_out.check_in.return_value = result

        headers = {"Authorization": f"Bearer {staff_token}"}
        res = client.post("/api/v1/operations/check-in", json={"booking_id": 10}, headers=headers)
        assert res.status_code == 200
        assert res.json()["data"]["status"] == "CHECKED_IN"

    def test_check_out_staff_success(self, client, mock_services, staff_token):
        result = CheckOutResultDTO(
            booking_id=10,
            booking_ref="BK-10",
            room_id=101,
            room_no="101",
            checked_out_at=datetime.now(UTC),
            status=BookingStatus.CHECKED_OUT,
            room_status=RoomStatus.DIRTY,
        )
        mock_services.checkin_out.check_out.return_value = result

        headers = {"Authorization": f"Bearer {staff_token}"}
        res = client.post("/api/v1/operations/check-out", json={"booking_id": 10}, headers=headers)
        assert res.status_code == 200
        assert res.json()["data"]["room_status"] == "DIRTY"

    def test_daily_report_staff_success(self, client, mock_services, staff_token):
        report = DailyOperationalReportDTO(
            report_date=date(2026, 10, 22),
            arrivals_count=5,
            departures_count=3,
            overdue_checkouts_count=0,
            pending_cleaning_tasks_count=2,
            open_maintenance_requests_count=1,
            occupancy=OccupancySummaryDTO(
                total_rooms=20,
                counts_by_status={"AVAILABLE": 12, "OCCUPIED": 6, "DIRTY": 2},
                available_count=12,
                occupied_count=6,
                dirty_count=2,
                cleaning_count=0,
                maintenance_count=0,
            ),
        )
        mock_services.reporting.get_daily_operational_summary.return_value = report

        headers = {"Authorization": f"Bearer {staff_token}"}
        res = client.get("/api/v1/operations/daily-report", headers=headers)
        assert res.status_code == 200
        assert res.json()["data"]["arrivals_count"] == 5


# ─────────────────────────────────────────────────────────────────────────────
# 7. Conversational Chat Endpoints
# ─────────────────────────────────────────────────────────────────────────────


class TestChatEndpoints:
    def test_chat_basic_turn(self, client, mock_graph):
        mock_graph.invoke.return_value = {
            "messages": [
                HumanMessage(content="What time is check in?"),
                AIMessage(content="Check-in starts at 3:00 PM."),
            ],
            "pending_approval": None,
        }

        payload = {"message": "What time is check in?", "thread_id": "th-test1"}
        res = client.post("/api/v1/chat", json=payload)
        assert res.status_code == 200
        body = res.json()
        assert body["success"] is True
        assert body["data"]["reply"] == "Check-in starts at 3:00 PM."
        assert body["data"]["status"] == "completed"
        assert body["data"]["pending_approval"] is None

    def test_chat_triggers_pending_approval(self, client, mock_graph):
        mock_graph.invoke.return_value = {
            "messages": [
                HumanMessage(content="Please cancel my booking BK-1234"),
                AIMessage(
                    content="Please confirm if you want to cancel booking BK-1234.",
                    tool_calls=[
                        {"id": "call_123", "name": "cancel_reservation", "args": {"booking_id": 10}}
                    ],
                ),
            ],
            "pending_approval": {
                "approval_id": "apr-99",
                "action_type": "cancel_reservation",
                "tool_name": "cancel_reservation",
                "tool_input": {"booking_id": 10},
                "category": ApprovalCategory.HIGH_IMPACT,
                "description": "Action: Cancel Reservation with details: {'booking_id': 10}",
                "status": ApprovalStatus.PENDING,
                "requested_by": "guest_1",
                "created_at": "2026-10-22T10:00:00Z",
            },
        }

        payload = {"message": "Please cancel my booking BK-1234", "thread_id": "th-test2"}
        res = client.post("/api/v1/chat", json=payload)
        assert res.status_code == 200
        body = res.json()
        assert body["data"]["status"] == "pending_approval"
        assert body["data"]["pending_approval"]["approval_id"] == "apr-99"

    def test_submit_approval_decision_approve(self, client, mock_graph):
        # Mock get_state snapshot
        state_mock = MagicMock()
        state_mock.values = {
            "pending_approval": {
                "approval_id": "apr-99",
                "action_type": "cancel_reservation",
                "tool_name": "cancel_reservation",
                "tool_input": {"booking_id": 10},
                "status": ApprovalStatus.PENDING,
            }
        }
        mock_graph.get_state.return_value = state_mock
        mock_graph.invoke.return_value = {
            "messages": [AIMessage(content="Reservation cancelled successfully.")],
            "pending_approval": None,
        }

        payload = {"approval_id": "apr-99", "decision": "APPROVE"}
        res = client.post("/api/v1/chat/approve?thread_id=th-test2", json=payload)
        assert res.status_code == 200
        body = res.json()
        assert body["success"] is True
        assert body["data"]["status"] == "completed"
        assert body["data"]["reply"] == "Reservation cancelled successfully."

    def test_submit_approval_decision_reject(self, client, mock_graph):
        state_mock = MagicMock()
        state_mock.values = {
            "pending_approval": {
                "approval_id": "apr-99",
                "status": ApprovalStatus.PENDING,
            }
        }
        mock_graph.get_state.return_value = state_mock

        payload = {"approval_id": "apr-99", "decision": "REJECT", "reason": "Changed my mind"}
        res = client.post("/api/v1/chat/approve?thread_id=th-test2", json=payload)
        assert res.status_code == 200
        body = res.json()
        assert body["success"] is True
        assert "cancelled" in body["data"]["reply"].lower()

    def test_get_chat_history(self, client, mock_graph):
        state_mock = MagicMock()
        state_mock.values = {
            "messages": [
                HumanMessage(content="Hello"),
                AIMessage(content="Hi! How can I help you today?"),
            ],
            "pending_approval": None,
        }
        mock_graph.get_state.return_value = state_mock

        res = client.get("/api/v1/chat/history/th-test1")
        assert res.status_code == 200
        body = res.json()
        assert body["success"] is True
        assert len(body["data"]["messages"]) == 2
        assert body["data"]["messages"][0]["role"] == "user"
        assert body["data"]["messages"][1]["role"] == "assistant"
