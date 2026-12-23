"""
tests/unit/test_local_llm_and_extended_tools.py
───────────────────────────────────────────────
Unit tests for:
  - Local Ollama (Qwen 3.5 4B) LLM provider setup & configuration
  - PaymentService (billing summaries, balances, payments, refunds, date ranges)
  - StaffService (listing staff, task assignments, completion statistics)
  - Extended Availability, Reservation, CheckInOut, and Reporting service methods
  - New LangChain agent tools and deterministic RBAC enforcement in LangGraph
"""

from __future__ import annotations

import sys
import types
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.agent.graph import create_receptionist_graph
from app.agent.local_model import (
    DEFAULT_LOCAL_OLLAMA_MODEL,
    DEFAULT_OLLAMA_BASE_URL,
    get_local_ollama_model,
)
from app.agent.models import DeterministicFakeChatModel, get_chat_model
from app.agent.tools import HotelServices, create_hotel_tools
from app.core.exceptions import (
    BookingNotFoundError,
    BusinessRuleViolation,
    CustomerNotFoundError,
    NotFoundError,
    ValidationError,
)
from app.core.security import Actor
from app.domain.enums import (
    ActorRole,
    BookingStatus,
    CleaningTaskStatus,
    CleaningTaskType,
    PaymentMethod,
    PaymentStatus,
    RoomStatus,
    RoomType,
    StaffRole,
    TaskPriority,
)
from app.schemas.payment import PaymentCreateDTO
from app.services.availability import AvailabilityService
from app.services.checkin_out import CheckInOutService
from app.services.payments import PaymentService
from app.services.reporting import ReportingService
from app.services.reservations import ReservationService
from app.services.staff import StaffService

# ─────────────────────────────────────────────────────────────────────────────
# 1. Local Ollama (Qwen 3.5 4B) Provider Setup Tests
# ─────────────────────────────────────────────────────────────────────────────


class TestLocalOllamaSetup:
    def test_get_local_ollama_model_with_mocked_package(self, monkeypatch):
        captured: dict[str, object] = {}

        class FakeChatOllama:
            def __init__(
                self,
                model: str,
                base_url: str,
                temperature: float = 0.0,
                num_ctx: int | None = None,
                reasoning: bool = False,
            ) -> None:
                captured["model"] = model
                captured["base_url"] = base_url
                captured["temperature"] = temperature
                captured["num_ctx"] = num_ctx
                captured["reasoning"] = reasoning

        fake_mod = types.ModuleType("langchain_ollama")
        fake_mod.ChatOllama = FakeChatOllama  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "langchain_ollama", fake_mod)

        model = get_chat_model(provider="ollama")
        assert isinstance(model, FakeChatOllama)
        assert captured["model"] == DEFAULT_LOCAL_OLLAMA_MODEL
        assert captured["base_url"] == DEFAULT_OLLAMA_BASE_URL
        assert captured["temperature"] == 0.0
        assert captured["num_ctx"] == 16384
        assert captured["reasoning"] is True

    def test_get_local_ollama_model_custom_args(self, monkeypatch):
        captured: dict[str, object] = {}

        class FakeChatOllama:
            def __init__(
                self,
                model: str,
                base_url: str,
                temperature: float = 0.0,
                num_ctx: int | None = None,
                reasoning: bool = False,
            ) -> None:
                captured["model"] = model
                captured["base_url"] = base_url
                captured["temperature"] = temperature
                captured["num_ctx"] = num_ctx

        fake_mod = types.ModuleType("langchain_ollama")
        fake_mod.ChatOllama = FakeChatOllama  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "langchain_ollama", fake_mod)

        get_local_ollama_model(
            model_name="qwen3.5:4b",
            base_url="http://127.0.0.1:11434",
            temperature=0.2,
            num_ctx=32768,
        )
        assert captured["model"] == "qwen3.5:4b"
        assert captured["base_url"] == "http://127.0.0.1:11434"
        assert captured["temperature"] == 0.2
        assert captured["num_ctx"] == 32768

    def test_get_local_ollama_model_missing_package_raises_clear_error(self, monkeypatch):
        monkeypatch.setitem(sys.modules, "langchain_ollama", None)  # type: ignore[arg-type]
        with pytest.raises(ImportError, match="pip install langchain-ollama"):
            get_local_ollama_model()


# ─────────────────────────────────────────────────────────────────────────────
# 2. PaymentService Tests
# ─────────────────────────────────────────────────────────────────────────────


def _make_room(room_id=1, room_no="101", room_type=RoomType.STANDARD, price="1000.00", status=RoomStatus.AVAILABLE):
    room = MagicMock()
    room.RoomId = room_id
    room.RoomNo = room_no
    room.RoomType = room_type
    room.Capacity = 2
    room.BasePrice = Decimal(price)
    room.Status = status
    return room


def _make_booking(
    booking_id=10,
    customer_id=1,
    room_id=1,
    check_in=None,
    check_out=None,
    status=BookingStatus.RESERVED,
    room=None,
):
    b = MagicMock()
    b.BookingId = booking_id
    b.BookingRef = f"HK-202612-{booking_id:05d}"
    b.CustomerId = customer_id
    b.RoomId = room_id
    b.CheckIn = check_in or (date.today() + timedelta(days=5))
    b.CheckOut = check_out or (date.today() + timedelta(days=7))
    b.Status = status
    b.CheckedIn_at = None
    b.CheckedOut_at = None
    b.Notes = None
    b.IdempotencyKey = None
    b.version = 1
    b.Created_at = datetime.now(UTC)
    b.customer = None
    b.room = room
    return b


def _make_payment(payment_id=1, booking_id=10, amount="2200.00", method=PaymentMethod.CARD, status=PaymentStatus.PAID, booking=None):
    p = MagicMock()
    p.PaymentId = payment_id
    p.BookingId = booking_id
    p.Amount = Decimal(amount)
    p.Method = method
    p.Paid_at = datetime.now(UTC)
    p.Status = status
    p.booking = booking
    return p


class TestPaymentService:
    @pytest.fixture()
    def repos(self):
        return MagicMock(), MagicMock(), MagicMock(), MagicMock()

    @pytest.fixture()
    def service(self, repos):
        p_repo, b_repo, r_repo, c_repo = repos
        return PaymentService(
            payment_repo=p_repo,
            booking_repo=b_repo,
            room_repo=r_repo,
            customer_repo=c_repo,
        )

    def test_billing_summary_unpaid(self, service, repos):
        p_repo, b_repo, r_repo, _ = repos
        room = _make_room(price="1000.00")
        booking = _make_booking(room=room)
        b_repo.get_with_relations.return_value = booking
        p_repo.get_by_booking_id.return_value = None

        summary = service.get_booking_billing_summary(10)
        assert summary.nights == 2
        assert summary.subtotal == Decimal("2000.00")
        assert summary.tax_amount == Decimal("200.00")
        assert summary.total_due == Decimal("2200.00")
        assert summary.amount_paid == Decimal("0.00")
        assert summary.outstanding_balance == Decimal("2200.00")
        assert summary.payment_status == "UNPAID"

    def test_billing_summary_paid(self, service, repos):
        p_repo, b_repo, _, _ = repos
        room = _make_room(price="1000.00")
        booking = _make_booking(room=room)
        b_repo.get_with_relations.return_value = booking
        p_repo.get_by_booking_id.return_value = _make_payment(amount="2200.00")

        summary = service.get_booking_billing_summary(10)
        assert summary.outstanding_balance == Decimal("0.00")
        assert summary.payment_status == "PAID"
        assert summary.payment_method == PaymentMethod.CARD

    def test_billing_summary_booking_not_found(self, service, repos):
        _, b_repo, _, _ = repos
        b_repo.get_with_relations.return_value = None
        b_repo.get_by_id.return_value = None
        with pytest.raises(BookingNotFoundError):
            service.get_booking_billing_summary(999)

    def test_record_payment_success_and_duplicate_blocked(self, service, repos):
        p_repo, b_repo, _, _ = repos
        booking = _make_booking(status=BookingStatus.RESERVED)
        b_repo.get_by_id.return_value = booking
        p_repo.get_by_booking_id.return_value = None
        p_repo.add.side_effect = lambda obj: _make_payment(
            payment_id=5, booking_id=obj.BookingId, amount=str(obj.Amount), method=obj.Method
        )

        dto = PaymentCreateDTO(booking_id=10, amount=Decimal("2200.00"), method=PaymentMethod.CASH)
        res = service.record_payment(dto)
        assert res.payment_id == 5
        assert res.method == PaymentMethod.CASH

        # Duplicate PAID payment raises BusinessRuleViolation
        p_repo.get_by_booking_id.return_value = _make_payment(status=PaymentStatus.PAID)
        with pytest.raises(BusinessRuleViolation):
            service.record_payment(dto)

    def test_record_payment_cancelled_booking_raises(self, service, repos):
        _, b_repo, _, _ = repos
        b_repo.get_by_id.return_value = _make_booking(status=BookingStatus.CANCELLED)
        dto = PaymentCreateDTO(booking_id=10, amount=Decimal("500.00"), method=PaymentMethod.CARD)
        with pytest.raises(BusinessRuleViolation):
            service.record_payment(dto)

    def test_refund_payment_success_and_invalid_state(self, service, repos):
        p_repo, _, _, _ = repos
        payment = _make_payment(status=PaymentStatus.PAID)
        p_repo.get_by_booking_id.return_value = payment

        res = service.refund_payment(10)
        assert res.status == PaymentStatus.REFUNDED

        # Refunding already-refunded payment fails
        with pytest.raises(BusinessRuleViolation):
            service.refund_payment(10)

        p_repo.get_by_booking_id.return_value = None
        with pytest.raises(NotFoundError):
            service.refund_payment(999)

    def test_guest_outstanding_balance_and_invalid_customer(self, service, repos):
        p_repo, b_repo, _, c_repo = repos
        c_repo.get_by_id.return_value = None
        with pytest.raises(CustomerNotFoundError):
            service.get_guest_outstanding_balance(999)

        c_repo.get_by_id.return_value = MagicMock(CustomerId=1)
        room = _make_room(price="1000.00")
        b_repo.list_by_customer.return_value = [_make_booking(room=room)]
        p_repo.get_by_booking_id.return_value = None

        bal = service.get_guest_outstanding_balance(1)
        assert bal.outstanding_balance == Decimal("2200.00")
        assert len(bal.bookings) == 1

    def test_list_payments_invalid_date_range(self, service):
        with pytest.raises(ValidationError):
            service.list_payments_by_date_range(date(2026, 12, 10), date(2026, 12, 1))

    def test_accepted_payment_methods(self):
        assert PaymentService.get_accepted_payment_methods() == ["CASH", "CARD", "TRANSFER"]


# ─────────────────────────────────────────────────────────────────────────────
# 3. StaffService & Extended Service Methods Tests
# ─────────────────────────────────────────────────────────────────────────────


class TestStaffAndExtendedServices:
    def test_staff_list_and_task_stats(self):
        staff_repo = MagicMock()
        cleaning_repo = MagicMock()

        staff_member = MagicMock()
        staff_member.StaffId = 3
        staff_member.FullName = "Alice Wong"
        staff_member.Phone = "+852-9111-2222"
        staff_member.Role = StaffRole.HOUSEKEEPING
        staff_member.Is_active = True

        staff_repo.list_staff.return_value = [staff_member]
        staff_repo.get_by_id.return_value = staff_member

        t1 = MagicMock(
            TaskId=1,
            RoomId=1,
            StaffId=3,
            TaskType=CleaningTaskType.TURNOVER,
            Status=CleaningTaskStatus.PENDING,
            Priority=TaskPriority.HIGH,
            Note=None,
            Created_at=datetime.now(UTC),
            room=None,
        )
        t2 = MagicMock(
            TaskId=2,
            RoomId=2,
            StaffId=3,
            TaskType=CleaningTaskType.DAILY,
            Status=CleaningTaskStatus.DONE,
            Priority=TaskPriority.NORMAL,
            Note=None,
            Created_at=datetime.now(UTC),
            room=None,
        )
        cleaning_repo.list_by_staff.return_value = [t1, t2]

        svc = StaffService(staff_repo=staff_repo, cleaning_repo=cleaning_repo)
        members = svc.list_staff(role=StaffRole.HOUSEKEEPING, active_only=True)
        assert len(members) == 1
        assert members[0].full_name == "Alice Wong"

        pending = svc.get_staff_tasks(3, pending_only=True)
        assert len(pending) == 1
        assert pending[0].task_id == 1

        stats = svc.get_staff_task_stats(3)
        assert stats.total_tasks == 2
        assert stats.pending_tasks == 1
        assert stats.completed_tasks == 1

    def test_find_cheapest_available_room_and_list_room_types(self):
        session = MagicMock()
        room_repo = MagicMock()
        hotel_info_repo = MagicMock()
        hotel_info_repo.get_value.return_value = "10"

        r1 = _make_room(room_id=1, room_no="101", room_type=RoomType.STANDARD, price="900.00")
        r2 = _make_room(room_id=2, room_no="201", room_type=RoomType.DELUXE, price="1500.00")
        room_repo.get_available_rooms.return_value = [r2, r1]
        room_repo.get_all.return_value = [r1, r2]

        svc = AvailabilityService(session=session, room_repo=room_repo, hotel_info_repo=hotel_info_repo)
        cheapest = svc.find_cheapest_available_room(
            date.today() + timedelta(days=5), date.today() + timedelta(days=7)
        )
        assert cheapest is not None
        assert cheapest.room_no == "101"

        types_summary = svc.list_room_types()
        assert len(types_summary) == 2
        assert types_summary[0]["room_type"] == "STANDARD"

    def test_search_reservations_and_guest_stay_summary(self):
        b_repo, r_repo, c_repo = MagicMock(), MagicMock(), MagicMock()
        b1 = _make_booking(booking_id=11, status=BookingStatus.CHECKED_OUT)
        b2 = _make_booking(booking_id=12, status=BookingStatus.RESERVED)
        b_repo.get_by_ref.return_value = None
        c_repo.get_by_phone.return_value = None
        customer = MagicMock(CustomerId=1, FullName="Jane Doe")
        c_repo.search_by_name.return_value = [customer]
        c_repo.get_by_id.return_value = customer
        b_repo.list_by_customer.return_value = [b1, b2]

        svc = ReservationService(booking_repo=b_repo, room_repo=r_repo, customer_repo=c_repo)
        found = svc.search_reservations("Jane")
        assert len(found) == 2

        summary = svc.get_guest_stay_summary(1)
        assert summary["previous_completed_stays"] == 1
        assert summary["active_bookings"] == 1

    def test_check_checkin_eligibility(self):
        b_repo, r_repo, cl_repo = MagicMock(), MagicMock(), MagicMock()
        b_repo.get_by_id.return_value = _make_booking(
            booking_id=10,
            check_in=date.today(),
            check_out=date.today() + timedelta(days=2),
            status=BookingStatus.RESERVED,
        )
        r_repo.get_by_id.return_value = _make_room(status=RoomStatus.DIRTY)

        svc = CheckInOutService(booking_repo=b_repo, room_repo=r_repo, cleaning_repo=cl_repo)
        res = svc.check_checkin_eligibility(10)
        assert res["eligible"] is False
        assert any("DIRTY" in str(r) for r in res["reasons"])

    def test_revenue_and_booking_report(self):
        b_repo, r_repo, cl_repo, mr_repo, p_repo = (
            MagicMock(),
            MagicMock(),
            MagicMock(),
            MagicMock(),
            MagicMock(),
        )
        room = _make_room(room_type=RoomType.DELUXE)
        b1 = _make_booking(
            booking_id=1,
            check_in=date(2026, 12, 1),
            check_out=date(2026, 12, 4),
            status=BookingStatus.CHECKED_OUT,
            room=room,
        )
        b2 = _make_booking(
            booking_id=2,
            check_in=date(2026, 12, 2),
            check_out=date(2026, 12, 4),
            status=BookingStatus.CANCELLED,
            room=room,
        )
        b_repo.list_by_date_range.return_value = [b1, b2]
        p_repo.list_by_date_range.return_value = [
            _make_payment(amount="3300.00", method=PaymentMethod.CARD, status=PaymentStatus.PAID, booking=b1)
        ]

        svc = ReportingService(
            booking_repo=b_repo,
            room_repo=r_repo,
            cleaning_repo=cl_repo,
            maintenance_repo=mr_repo,
            payment_repo=p_repo,
        )
        report = svc.get_revenue_and_booking_report(date(2026, 12, 1), date(2026, 12, 31))
        assert report.total_revenue == Decimal("3300.00")
        assert report.revenue_by_room_type["DELUXE"] == Decimal("3300.00")
        assert report.cancellation_rate_percent == 50.0
        assert report.average_stay_nights == 3.0


# ─────────────────────────────────────────────────────────────────────────────
# 4. LangGraph Deterministic RBAC Enforcement Test
# ─────────────────────────────────────────────────────────────────────────────


class TestGraphRBACEnforcement:
    def test_guest_blocked_from_staff_only_tool(self):
        services = MagicMock(spec=HotelServices)
        services.hotel_info = MagicMock()
        services.availability = MagicMock()
        services.guests = MagicMock()
        services.reservations = MagicMock()
        services.checkin_out = MagicMock()
        services.rooms = MagicMock()
        services.housekeeping = MagicMock()
        services.reporting = MagicMock()
        services.payments = MagicMock()
        services.staff = MagicMock()

        tools = create_hotel_tools(services)
        fake_model = DeterministicFakeChatModel(
            messages=[
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "list_staff",
                            "args": {},
                            "id": "call_staff_1",
                        }
                    ],
                ),
                AIMessage(content="I cannot access staff records for a guest account."),
            ]
        )

        graph = create_receptionist_graph(model=fake_model, tools=tools)
        guest_actor = Actor(actor_id="guest-1", role=ActorRole.GUEST, customer_id=1)

        result = graph.invoke(
            {"messages": [HumanMessage(content="List all hotel staff")], "actor": guest_actor},
            config={"configurable": {"thread_id": "rbac-test-1"}},
        )

        tool_msgs = [m for m in result["messages"] if isinstance(m, ToolMessage)]
        assert len(tool_msgs) == 1
        assert "AUTHORIZATION_DENIED" in str(tool_msgs[0].content)
        services.staff.list_staff.assert_not_called()
