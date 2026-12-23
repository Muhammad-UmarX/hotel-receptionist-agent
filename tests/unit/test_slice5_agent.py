"""
tests/unit/test_slice5_agent.py
───────────────────────────────
Unit tests for Slice 5:
  - Tool schemas, argument validation, and service delegation
  - System prompts and role-based context injection
  - DeterministicFakeChatModel tool binding and invocation
  - LangGraph workflow execution:
      * Standard conversation without tools
      * Category A auto-executing tools (FAQ, availability)
      * Category C approval interruption for guests
      * Approval resumption and tool execution
      * Staff role operational bypass
      * Checkpointer thread conversation continuity
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver

from app.agent.graph import create_receptionist_graph
from app.agent.models import DeterministicFakeChatModel, get_chat_model
from app.agent.prompts import build_system_message
from app.agent.state import PendingApproval
from app.agent.tools import HotelServices, create_hotel_tools
from app.core.security import Actor
from app.domain.enums import (
    ActorRole,
    ApprovalCategory,
    ApprovalStatus,
    BookingStatus,
    CleaningTaskStatus,
    CleaningTaskType,
    MaintenanceStatus,
    RoomStatus,
    RoomType,
    TaskPriority,
)
from app.schemas.booking import (
    BookingCancellationDTO,
    BookingDTO,
    CheckInResultDTO,
    CheckOutResultDTO,
)
from app.schemas.customer import CustomerDTO
from app.schemas.hotel_info import HotelProfileDTO
from app.schemas.operations import (
    CleaningTaskDTO,
    DailyOperationalReportDTO,
    MaintenanceRequestDTO,
)
from app.schemas.room import OccupancySummaryDTO, RoomRateQuoteDTO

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
def tools(mock_services):
    return create_hotel_tools(mock_services)


# ─────────────────────────────────────────────────────────────────────────────
# 1. Tools Unit Tests
# ─────────────────────────────────────────────────────────────────────────────


class TestAgentTools:
    def test_get_hotel_faq_tool(self, mock_services, tools):
        mock_services.hotel_info.format_faq_response.return_value = "Wi-Fi is GrandHotel_Guest"
        tool_fn = next(t for t in tools if t.name == "get_hotel_faq")
        res = tool_fn.invoke({"topic": "wifi"})
        assert res["success"] is True
        assert "GrandHotel_Guest" in res["data"]
        mock_services.hotel_info.format_faq_response.assert_called_with("wifi")

    def test_get_hotel_profile_tool(self, mock_services, tools):
        profile = HotelProfileDTO(
            hotel_name="Grand Hotel",
            hotel_address="123 Harbour Rd",
            hotel_phone="+852-2000-0000",
            hotel_email="info@grandhotel.com",
            hotel_website="https://grandhotel.com",
            total_floors=5,
            total_rooms=23,
        )
        mock_services.hotel_info.get_profile.return_value = profile
        tool_fn = next(t for t in tools if t.name == "get_hotel_profile")
        res = tool_fn.invoke({})
        assert res["success"] is True
        assert res["data"]["hotel_name"] == "Grand Hotel"

    def test_search_room_availability_tool(self, mock_services, tools):
        quote = RoomRateQuoteDTO(
            is_quotation=True,
            room_id=1,
            room_no="101",
            room_type=RoomType.STANDARD,
            capacity=2,
            check_in=date(2026, 11, 1),
            check_out=date(2026, 11, 3),
            nights=2,
            nightly_rate=Decimal("800.00"),
            subtotal=Decimal("1600.00"),
            tax_rate_percent=Decimal("10.00"),
            tax_amount=Decimal("160.00"),
            total_estimated_cost=Decimal("1760.00"),
            currency="HKD",
        )
        mock_services.availability.search_available_rooms.return_value = [quote]
        tool_fn = next(t for t in tools if t.name == "search_room_availability")
        res = tool_fn.invoke(
            {
                "check_in": "2026-11-01",
                "check_out": "2026-11-03",
                "room_type": "STANDARD",
                "guest_count": 2,
            }
        )
        assert res["success"] is True
        assert len(res["data"]) == 1
        assert res["data"][0]["room_no"] == "101"

    def test_create_or_get_guest_tool(self, mock_services, tools):
        guest = CustomerDTO(
            customer_id=10,
            full_name="Bruce Lee",
            phone="+852-9000-1111",
            email="bruce@hk.com",
        )
        mock_services.guests.create_or_get_guest.return_value = guest
        tool_fn = next(t for t in tools if t.name == "create_or_get_guest")
        res = tool_fn.invoke(
            {
                "full_name": "Bruce Lee",
                "phone": "+852-9000-1111",
                "email": "bruce@hk.com",
            }
        )
        assert res["success"] is True
        assert res["data"]["customer_id"] == 10

    def test_create_reservation_tool(self, mock_services, tools):
        booking = BookingDTO(
            booking_id=99,
            customer_id=1,
            room_id=2,
            check_in=date(2026, 11, 1),
            check_out=date(2026, 11, 4),
            status=BookingStatus.RESERVED,
            booking_ref="HK-202611-ABC12",
        )
        mock_services.reservations.create_reservation.return_value = booking
        tool_fn = next(t for t in tools if t.name == "create_reservation")
        res = tool_fn.invoke(
            {
                "customer_id": 1,
                "room_id": 2,
                "check_in": "2026-11-01",
                "check_out": "2026-11-04",
                "guest_count": 2,
            }
        )
        assert res["success"] is True
        assert res["data"]["booking_ref"] == "HK-202611-ABC12"

    def test_cancel_reservation_tool(self, mock_services, tools):
        cancel_dto = BookingCancellationDTO(
            booking_id=99,
            booking_ref="HK-202611-ABC12",
            status=BookingStatus.CANCELLED,
            cancellation_fee_percent=Decimal("0.00"),
            cancellation_fee=Decimal("0.00"),
            refund_amount=Decimal("1760.00"),
            cancelled_at=datetime.now(UTC),
        )
        mock_services.reservations.cancel_reservation.return_value = cancel_dto
        tool_fn = next(t for t in tools if t.name == "cancel_reservation")
        res = tool_fn.invoke({"booking_id": 99, "reason": "Weather"})
        assert res["success"] is True
        assert res["data"]["status"] == "CANCELLED"

    def test_check_in_guest_tool(self, mock_services, tools):
        checkin_dto = CheckInResultDTO(
            booking_id=10,
            booking_ref="HK-202611-REF10",
            room_id=3,
            room_no="201",
            checked_in_at=datetime.now(UTC),
            status=BookingStatus.CHECKED_IN,
        )
        mock_services.checkin_out.check_in.return_value = checkin_dto
        tool_fn = next(t for t in tools if t.name == "check_in_guest")
        res = tool_fn.invoke({"booking_id": 10})
        assert res["success"] is True
        assert res["data"]["room_no"] == "201"

    def test_check_out_guest_tool(self, mock_services, tools):
        checkout_dto = CheckOutResultDTO(
            booking_id=10,
            booking_ref="HK-202611-REF10",
            room_id=3,
            room_no="201",
            checked_out_at=datetime.now(UTC),
            status=BookingStatus.CHECKED_OUT,
            room_status=RoomStatus.DIRTY,
        )
        mock_services.checkin_out.check_out.return_value = checkout_dto
        tool_fn = next(t for t in tools if t.name == "check_out_guest")
        res = tool_fn.invoke({"booking_id": 10})
        assert res["success"] is True
        assert res["data"]["room_status"] == "DIRTY"

    def test_create_cleaning_task_tool(self, mock_services, tools):
        task_dto = CleaningTaskDTO(
            task_id=5,
            room_id=2,
            task_type=CleaningTaskType.TURNOVER,
            status=CleaningTaskStatus.PENDING,
            priority=TaskPriority.HIGH,
        )
        mock_services.housekeeping.create_cleaning_task.return_value = task_dto
        tool_fn = next(t for t in tools if t.name == "create_cleaning_task")
        res = tool_fn.invoke({"room_id": 2, "priority": "HIGH"})
        assert res["success"] is True
        assert res["data"]["task_id"] == 5

    def test_create_maintenance_request_tool(self, mock_services, tools):
        mr_dto = MaintenanceRequestDTO(
            request_id=8,
            room_id=2,
            status=MaintenanceStatus.OPEN,
            note="Broken mirror",
        )
        mock_services.housekeeping.create_maintenance_request.return_value = mr_dto
        tool_fn = next(t for t in tools if t.name == "create_maintenance_request")
        res = tool_fn.invoke({"room_id": 2, "note": "Broken mirror"})
        assert res["success"] is True
        assert res["data"]["request_id"] == 8

    def test_get_operational_summary_tool(self, mock_services, tools):
        summary = DailyOperationalReportDTO(
            report_date=date(2026, 11, 1),
            arrivals_count=5,
            departures_count=3,
            overdue_checkouts_count=0,
            pending_cleaning_tasks_count=2,
            open_maintenance_requests_count=1,
            occupancy=OccupancySummaryDTO(
                total_rooms=23,
                counts_by_status={"AVAILABLE": 18, "OCCUPIED": 5},
                available_count=18,
                occupied_count=5,
                dirty_count=0,
                cleaning_count=0,
                maintenance_count=0,
            ),
        )
        mock_services.reporting.get_daily_operational_summary.return_value = summary
        tool_fn = next(t for t in tools if t.name == "get_operational_summary")
        res = tool_fn.invoke({"target_date": "2026-11-01"})
        assert res["success"] is True
        assert res["data"]["arrivals_count"] == 5


# ─────────────────────────────────────────────────────────────────────────────
# 2. Prompts & Models
# ─────────────────────────────────────────────────────────────────────────────


class TestPromptsAndModels:
    def test_build_system_message_guest(self):
        actor = Actor(actor_id="guest_1", role=ActorRole.GUEST, customer_id=42)
        prompt = build_system_message(actor)
        assert "Customer ID: 42" in prompt
        assert "Guest" in prompt

    def test_build_system_message_receptionist(self):
        actor = Actor(actor_id="staff_1", role=ActorRole.RECEPTIONIST, staff_id=9)
        prompt = build_system_message(actor)
        assert "Staff ID: 9" in prompt
        assert "Receptionist Staff" in prompt

    def test_deterministic_fake_chat_model(self):
        m = DeterministicFakeChatModel(messages=["First answer", "Second answer"])
        r1 = m.invoke([HumanMessage(content="Hello")])
        r2 = m.invoke([HumanMessage(content="Second question")])
        assert r1.content == "First answer"
        assert r2.content == "Second answer"

    def test_get_chat_model_fake_provider(self):
        m = get_chat_model(provider="fake")
        assert isinstance(m, DeterministicFakeChatModel)


# ─────────────────────────────────────────────────────────────────────────────
# 3. LangGraph Workflow Execution
# ─────────────────────────────────────────────────────────────────────────────


class TestReceptionistGraph:
    def test_direct_conversation_without_tools(self, tools):
        model = DeterministicFakeChatModel(
            messages=["Welcome to Grand Hotel! How can I help you today?"]
        )
        checkpointer = MemorySaver()
        graph = create_receptionist_graph(model=model, tools=tools, checkpointer=checkpointer)

        initial_state = {
            "messages": [HumanMessage(content="Hello!")],
            "actor": Actor(actor_id="guest_1", role=ActorRole.GUEST),
        }
        config = {"configurable": {"thread_id": "thread-1"}}
        output = graph.invoke(initial_state, config=config)

        last_msg = output["messages"][-1]
        assert isinstance(last_msg, AIMessage)
        assert "Welcome to Grand Hotel" in last_msg.content

    def test_category_a_auto_executing_tool(self, mock_services, tools):
        mock_services.hotel_info.format_faq_response.return_value = (
            "Free Wi-Fi is GrandHotel_Guest with password Welcome2024!"
        )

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
        final_answer = AIMessage(
            content="Our Wi-Fi is GrandHotel_Guest and the password is Welcome2024!"
        )

        model = DeterministicFakeChatModel(messages=[tool_call, final_answer])
        graph = create_receptionist_graph(model=model, tools=tools)

        initial_state = {
            "messages": [HumanMessage(content="What is the Wi-Fi password?")],
            "actor": Actor(actor_id="guest_1", role=ActorRole.GUEST),
        }
        config = {"configurable": {"thread_id": "thread-faq"}}
        output = graph.invoke(initial_state, config=config)

        # Check that tool was called and model produced grounded answer
        assert any(
            isinstance(m, ToolMessage) and m.tool_call_id == "call_wifi_1"
            for m in output["messages"]
        )
        last_msg = output["messages"][-1]
        assert "Welcome2024!" in last_msg.content

    def test_category_c_requires_approval_for_guest(self, tools):
        tool_call = AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "create_reservation",
                    "args": {
                        "customer_id": 1,
                        "room_id": 2,
                        "check_in": "2026-11-01",
                        "check_out": "2026-11-03",
                        "guest_count": 2,
                    },
                    "id": "call_book_1",
                    "type": "tool_call",
                }
            ],
        )
        model = DeterministicFakeChatModel(messages=[tool_call])
        graph = create_receptionist_graph(model=model, tools=tools)

        initial_state = {
            "messages": [HumanMessage(content="Please book room 2 from Nov 1 to Nov 3 for me")],
            "actor": Actor(actor_id="guest_1", role=ActorRole.GUEST),
        }
        config = {"configurable": {"thread_id": "thread-book-pause"}}
        output = graph.invoke(initial_state, config=config)

        # The graph should intercept the call, set pending_approval, and prompt the guest
        assert output.get("pending_approval") is not None
        pending = output["pending_approval"]
        assert pending["tool_name"] == "create_reservation"
        assert pending["status"] == ApprovalStatus.PENDING

        last_msg = output["messages"][-1]
        assert "confirm" in last_msg.content.lower()

    def test_category_c_approval_resumption_and_execution(self, mock_services, tools):
        booking = BookingDTO(
            booking_id=101,
            customer_id=1,
            room_id=2,
            check_in=date(2026, 11, 1),
            check_out=date(2026, 11, 3),
            status=BookingStatus.RESERVED,
            booking_ref="HK-202611-TESTOK",
        )
        mock_services.reservations.create_reservation.return_value = booking

        tool_call = AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "create_reservation",
                    "args": {
                        "customer_id": 1,
                        "room_id": 2,
                        "check_in": "2026-11-01",
                        "check_out": "2026-11-03",
                        "guest_count": 2,
                    },
                    "id": "call_book_2",
                    "type": "tool_call",
                }
            ],
        )
        confirmed_response = AIMessage(
            content="Your booking is confirmed! Reference: HK-202611-TESTOK"
        )

        model = DeterministicFakeChatModel(messages=[tool_call, confirmed_response])
        graph = create_receptionist_graph(model=model, tools=tools)

        # Pre-set approval in state as APPROVED
        pending: PendingApproval = {
            "approval_id": "apr-123",
            "action_type": "create_reservation",
            "tool_name": "create_reservation",
            "tool_input": {"customer_id": 1, "room_id": 2},
            "category": ApprovalCategory.HIGH_IMPACT,
            "description": "Create reservation",
            "status": ApprovalStatus.APPROVED,
            "requested_by": "guest_1",
            "created_at": datetime.now(UTC).isoformat(),
        }

        state_with_approval = {
            "messages": [HumanMessage(content="YES, please proceed")],
            "actor": Actor(actor_id="guest_1", role=ActorRole.GUEST),
            "pending_approval": pending,
        }
        config = {"configurable": {"thread_id": "thread-book-approved"}}
        output = graph.invoke(state_with_approval, config=config)

        # Pending approval should be cleared and booking confirmed
        assert output.get("pending_approval") is None
        last_msg = output["messages"][-1]
        assert "HK-202611-TESTOK" in last_msg.content

    def test_staff_role_bypasses_guest_confirmation(self, mock_services, tools):
        checkin_dto = CheckInResultDTO(
            booking_id=45,
            booking_ref="HK-202611-STAFF45",
            room_id=3,
            room_no="105",
            checked_in_at=datetime.now(UTC),
            status=BookingStatus.CHECKED_IN,
        )
        mock_services.checkin_out.check_in.return_value = checkin_dto

        tool_call = AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "check_in_guest",
                    "args": {"booking_id": 45},
                    "id": "call_staff_checkin",
                    "type": "tool_call",
                }
            ],
        )
        final_answer = AIMessage(content="Guest has been checked in to Room 105.")

        model = DeterministicFakeChatModel(messages=[tool_call, final_answer])
        graph = create_receptionist_graph(model=model, tools=tools)

        # Caller is staff RECEPTIONIST
        receptionist_actor = Actor(actor_id="staff_42", role=ActorRole.RECEPTIONIST, staff_id=42)
        initial_state = {
            "messages": [HumanMessage(content="Check in booking 45")],
            "actor": receptionist_actor,
        }
        config = {"configurable": {"thread_id": "thread-staff-checkin"}}
        output = graph.invoke(initial_state, config=config)

        # Tool executed immediately without pause
        assert output.get("pending_approval") is None
        assert any(
            isinstance(m, ToolMessage) and m.tool_call_id == "call_staff_checkin"
            for m in output["messages"]
        )
        last_msg = output["messages"][-1]
        assert "Room 105" in last_msg.content

    def test_memory_saver_conversation_continuity(self, tools):
        model = DeterministicFakeChatModel(
            messages=[
                "Hello! I am your receptionist.",
                "Certainly, your name has been noted.",
            ]
        )
        checkpointer = MemorySaver()
        graph = create_receptionist_graph(model=model, tools=tools, checkpointer=checkpointer)

        thread_config = {"configurable": {"thread_id": "continuity-thread"}}

        # Turn 1
        out1 = graph.invoke(
            {
                "messages": [HumanMessage(content="Hello")],
                "actor": Actor(actor_id="g1", role=ActorRole.GUEST),
            },
            config=thread_config,
        )
        assert len(out1["messages"]) >= 2

        # Turn 2 on same thread retains previous messages
        out2 = graph.invoke(
            {"messages": [HumanMessage(content="My name is Sarah")]},
            config=thread_config,
        )
        # Total messages should accumulate: Turn 1 (Human, AI) + Turn 2 (Human, AI)
        assert len(out2["messages"]) >= 4
