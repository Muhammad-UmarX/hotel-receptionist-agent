"""
tests/integration/test_api_integration.py
─────────────────────────────────────────
Full end-to-end integration tests running against the live MySQL database.
Each test operates within an active database transaction that is ROLLED BACK upon completion,
ensuring zero test leakage or permanent side effects.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from app.agent.models import DeterministicFakeChatModel
from app.api.dependencies import get_db_session, set_model_override
from app.core.security import create_access_token
from app.domain.enums import ActorRole
from app.domain.rules import today_utc
from app.main import create_app

# ─────────────────────────────────────────────────────────────────────────────
# Integration Client Fixture
# ─────────────────────────────────────────────────────────────────────────────


@pytest.fixture()
def client(db_session):
    """
    FastAPI TestClient wired to the transactional rolled-back database session.
    """
    app = create_app()

    # Override get_db_session to yield the rolled-back db_session from conftest
    def _override_get_db_session():
        yield db_session

    app.dependency_overrides[get_db_session] = _override_get_db_session

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    set_model_override(None)


@pytest.fixture()
def guest_token():
    return create_access_token(
        actor_id="guest_1",
        role=ActorRole.GUEST,
        customer_id=1,
        name="Alice Nguyen",
    )


@pytest.fixture()
def staff_token():
    return create_access_token(
        actor_id="staff_1",
        role=ActorRole.RECEPTIONIST,
        staff_id=1,
        name="Staff Member",
    )


# ─────────────────────────────────────────────────────────────────────────────
# 1. Live Guest Lifecycle: Availability -> Booking -> Lookup -> Cancel
# ─────────────────────────────────────────────────────────────────────────────


class TestLiveGuestLifecycle:
    def test_full_booking_lifecycle_against_mysql(self, client, guest_token):
        headers = {"Authorization": f"Bearer {guest_token}"}

        # 1. Search availability for next month
        c_in = date(2027, 3, 10)
        c_out = date(2027, 3, 14)

        avail_res = client.get(
            f"/api/v1/rooms/availability?check_in={c_in}&check_out={c_out}&guests=2"
        )
        assert avail_res.status_code == 200
        avail_body = avail_res.json()
        assert avail_body["success"] is True
        quotes = avail_body["data"]
        assert len(quotes) > 0, "Expected available rooms in seed database."

        selected_quote = quotes[0]
        room_id = selected_quote["room_id"]
        room_no = selected_quote["room_no"]
        total_cost = selected_quote["total_estimated_cost"]
        assert room_no and float(total_cost) > 0

        # 2. Create reservation with idempotency key
        idem_key = "e2e-idem-key-999"
        create_payload = {
            "customer_id": 1,
            "room_id": room_id,
            "check_in": str(c_in),
            "check_out": str(c_out),
            "guest_count": 2,
            "notes": "Late check-in requested",
        }
        create_headers = {
            "Authorization": f"Bearer {guest_token}",
            "Idempotency-Key": idem_key,
        }
        create_res = client.post(
            "/api/v1/reservations", json=create_payload, headers=create_headers
        )
        assert create_res.status_code == 201
        create_body = create_res.json()
        assert create_body["success"] is True
        booking_data = create_body["data"]
        booking_id = booking_data["booking_id"]
        booking_ref = booking_data["booking_ref"]
        assert booking_id > 0
        assert booking_ref.startswith("HK-")
        assert booking_data["status"] == "RESERVED"

        # 3. Retrieve reservation by ID
        get_res = client.get(f"/api/v1/reservations/{booking_id}", headers=headers)
        assert get_res.status_code == 200
        get_body = get_res.json()
        assert get_body["data"]["booking_ref"] == booking_ref

        # 4. Retrieve reservation by Reference string
        ref_res = client.get(f"/api/v1/reservations/{booking_ref}", headers=headers)
        assert ref_res.status_code == 200
        assert ref_res.json()["data"]["booking_id"] == booking_id

        # 5. Verify room is now blocked for those dates
        avail_after_res = client.get(
            f"/api/v1/rooms/availability?check_in={c_in}&check_out={c_out}&guests=2"
        )
        assert avail_after_res.status_code == 200
        active_room_ids = [q["room_id"] for q in avail_after_res.json()["data"]]
        assert room_id not in active_room_ids, "Booked room should not appear as available."

        # 6. Cancel reservation
        cancel_res = client.post(
            f"/api/v1/reservations/{booking_id}/cancel?reason=ScheduleChange",
            headers=headers,
        )
        assert cancel_res.status_code == 200
        cancel_body = cancel_res.json()
        assert cancel_body["success"] is True
        assert cancel_body["data"]["status"] == "CANCELLED"

        # 7. Verify room is unblocked and available again
        avail_reopened_res = client.get(
            f"/api/v1/rooms/availability?check_in={c_in}&check_out={c_out}&guests=2"
        )
        assert avail_reopened_res.status_code == 200
        reopened_room_ids = [q["room_id"] for q in avail_reopened_res.json()["data"]]
        assert room_id in reopened_room_ids, "Cancelled room must be re-opened for booking."


# ─────────────────────────────────────────────────────────────────────────────
# 2. Live Operations Workflow: Check-in -> Occupied -> Checkout -> Dirty
# ─────────────────────────────────────────────────────────────────────────────


class TestLiveOperationsWorkflow:
    def test_check_in_and_check_out_against_mysql(self, client, guest_token, staff_token):
        # 1. Create a reservation for today
        today = today_utc()
        tomorrow = today + timedelta(days=1)

        create_payload = {
            "customer_id": 1,
            "room_id": 1,
            "check_in": str(today),
            "check_out": str(tomorrow),
            "guest_count": 1,
        }
        res = client.post(
            "/api/v1/reservations",
            json=create_payload,
            headers={"Authorization": f"Bearer {guest_token}"},
        )
        assert res.status_code == 201
        booking_id = res.json()["data"]["booking_id"]

        staff_headers = {"Authorization": f"Bearer {staff_token}"}

        # 2. Staff executes Check-In
        checkin_res = client.post(
            "/api/v1/operations/check-in",
            json={"booking_id": booking_id, "room_id": 1},
            headers=staff_headers,
        )
        assert checkin_res.status_code == 200
        checkin_body = checkin_res.json()
        assert checkin_body["success"] is True
        assert checkin_body["data"]["status"] == "CHECKED_IN"

        # Verify physical room is now OCCUPIED in database
        room_res = client.get("/api/v1/rooms/1")
        assert room_res.status_code == 200
        assert room_res.json()["data"]["status"] == "OCCUPIED"

        # 3. Staff executes Check-Out
        checkout_res = client.post(
            "/api/v1/operations/check-out",
            json={"booking_id": booking_id},
            headers=staff_headers,
        )
        assert checkout_res.status_code == 200
        checkout_body = checkout_res.json()
        assert checkout_body["success"] is True
        assert checkout_body["data"]["status"] == "CHECKED_OUT"
        assert checkout_body["data"]["room_status"] == "DIRTY"

        # Verify physical room transitioned to DIRTY
        room_dirty_res = client.get("/api/v1/rooms/1")
        assert room_dirty_res.status_code == 200
        assert room_dirty_res.json()["data"]["status"] == "DIRTY"

        # 4. Verify Daily Operational Report reflects current data
        report_res = client.get("/api/v1/operations/daily-report", headers=staff_headers)
        assert report_res.status_code == 200
        report_body = report_res.json()
        assert report_body["success"] is True
        report = report_body["data"]
        assert "occupancy" in report
        assert report["occupancy"]["total_rooms"] > 0


# ─────────────────────────────────────────────────────────────────────────────
# 3. Live Concurrency & Race Condition Verification
# ─────────────────────────────────────────────────────────────────────────────


class TestLiveConcurrencyAndIdempotency:
    def test_idempotent_duplicate_request(self, client, guest_token):
        c_in = date(2027, 4, 1)
        c_out = date(2027, 4, 4)
        key = "idempotency-test-unique-key-1"

        payload = {
            "customer_id": 1,
            "room_id": 2,
            "check_in": str(c_in),
            "check_out": str(c_out),
            "guest_count": 1,
            "idempotency_key": key,
        }
        headers = {"Authorization": f"Bearer {guest_token}"}

        # First request
        res1 = client.post("/api/v1/reservations", json=payload, headers=headers)
        assert res1.status_code == 201
        booking_id_1 = res1.json()["data"]["booking_id"]

        # Duplicate request with same key and parameters
        res2 = client.post("/api/v1/reservations", json=payload, headers=headers)
        assert res2.status_code == 201
        booking_id_2 = res2.json()["data"]["booking_id"]
        assert booking_id_1 == booking_id_2, "Same idempotency key must return existing booking."

    def test_conflicting_date_overlap_prevention(self, client, guest_token):
        c_in = date(2027, 5, 1)
        c_out = date(2027, 5, 5)

        payload1 = {
            "customer_id": 1,
            "room_id": 3,
            "check_in": str(c_in),
            "check_out": str(c_out),
            "guest_count": 1,
        }
        headers = {"Authorization": f"Bearer {guest_token}"}
        res1 = client.post("/api/v1/reservations", json=payload1, headers=headers)
        assert res1.status_code == 201

        # Second request attempts to book overlapping dates: [2027-05-03, 2027-05-07)
        payload2 = {
            "customer_id": 1,
            "room_id": 3,
            "check_in": "2027-05-03",
            "check_out": "2027-05-07",
            "guest_count": 1,
        }
        res2 = client.post("/api/v1/reservations", json=payload2, headers=headers)
        assert res2.status_code in (400, 409)
        assert res2.json()["success"] is False


# ─────────────────────────────────────────────────────────────────────────────
# 4. Live Conversational Agent Integration
# ─────────────────────────────────────────────────────────────────────────────


class TestLiveConversationalAgent:
    def test_agent_answers_grounded_faq_from_mysql(self, client):
        tool_call = AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "get_hotel_faq",
                    "args": {"topic": "wifi"},
                    "id": "call_wifi_1",
                    "type": "tool_call",
                }
            ],
        )
        final_answer = AIMessage(content="The Wi-Fi network at Grand Hotel is GrandHotel_Guest.")
        fake_model = DeterministicFakeChatModel(messages=[tool_call, final_answer])
        set_model_override(fake_model)

        chat_payload = {
            "message": "What is the Wi-Fi network and password here?",
            "thread_id": "e2e-chat-thread-1",
        }
        res = client.post("/api/v1/chat", json=chat_payload)
        assert res.status_code == 200
        body = res.json()
        assert body["success"] is True
        data = body["data"]
        assert data["status"] == "completed"
        assert "GrandHotel_Guest" in data["reply"]
        assert "get_hotel_faq" in data["tools_called"]

    def test_agent_human_approval_checkpoint_against_mysql(self, client, guest_token):
        tool_call = AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "cancel_reservation",
                    "args": {"booking_id": 99999},
                    "id": "call_cancel_1",
                    "type": "tool_call",
                }
            ],
        )
        fake_model = DeterministicFakeChatModel(messages=[tool_call])
        set_model_override(fake_model)

        headers = {"Authorization": f"Bearer {guest_token}"}
        chat_payload = {
            "message": "Please cancel my reservation.",
            "thread_id": "e2e-chat-approval-thread",
        }
        # 1. First turn: Guest triggers high-impact tool -> agent enters pending approval
        res = client.post("/api/v1/chat", json=chat_payload, headers=headers)
        assert res.status_code == 200
        body = res.json()
        assert body["data"]["status"] == "pending_approval"
        pending = body["data"]["pending_approval"]
        assert pending is not None
        approval_id = pending["approval_id"]
        assert approval_id.startswith("apr-")

        # 2. Guest submits REJECT decision
        decide_payload = {
            "approval_id": approval_id,
            "decision": "REJECT",
            "reason": "I decided to keep the room",
        }
        approve_res = client.post(
            "/api/v1/chat/approve?thread_id=e2e-chat-approval-thread",
            json=decide_payload,
            headers=headers,
        )
        assert approve_res.status_code == 200
        approve_body = approve_res.json()
        assert approve_body["data"]["status"] == "completed"
        assert "cancelled" in approve_body["data"]["reply"].lower()
