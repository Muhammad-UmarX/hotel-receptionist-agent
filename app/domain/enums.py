"""
app/domain/enums.py
───────────────────
Python enums that mirror the MySQL ENUM column definitions in hotel_hk.
These are the single source of truth for allowed status/type values;
they are used in ORM models, Pydantic schemas, business rules, and tests.
Never hard-code raw strings where an enum value is expected.
"""
import enum


# ── Room ──────────────────────────────────────────────────────────────────────

class RoomType(str, enum.Enum):
    """Physical room category, determines capacity range and base price tier."""
    STANDARD = "STANDARD"
    DELUXE = "DELUXE"
    SUITE = "SUITE"


class RoomStatus(str, enum.Enum):
    """
    Operational status of a physical room.

    Transitions:
        AVAILABLE  → OCCUPIED     (check-in)
        OCCUPIED   → DIRTY        (checkout trigger)
        DIRTY      → CLEANING     (housekeeping task started)
        CLEANING   → AVAILABLE    (housekeeping task done)
        AVAILABLE  → MAINTENANCE  (taken out of service)
        MAINTENANCE → AVAILABLE   (returned to service)
    """
    AVAILABLE = "AVAILABLE"
    OCCUPIED = "OCCUPIED"
    DIRTY = "DIRTY"
    CLEANING = "CLEANING"
    MAINTENANCE = "MAINTENANCE"

    @property
    def is_bookable(self) -> bool:
        """Only AVAILABLE rooms can accept new reservations."""
        return self == RoomStatus.AVAILABLE


# ── Booking ───────────────────────────────────────────────────────────────────

class BookingStatus(str, enum.Enum):
    """
    Lifecycle status of a reservation.

    Transitions:
        RESERVED   → CHECKED_IN   (check-in)
        RESERVED   → CANCELLED    (cancellation before arrival)
        CHECKED_IN → CHECKED_OUT  (checkout)
        CHECKED_IN → CANCELLED    (exceptional — manager only)
    """
    RESERVED = "RESERVED"
    CHECKED_IN = "CHECKED_IN"
    CHECKED_OUT = "CHECKED_OUT"
    CANCELLED = "CANCELLED"

    @property
    def is_active(self) -> bool:
        return self in (BookingStatus.RESERVED, BookingStatus.CHECKED_IN)

    @property
    def is_terminal(self) -> bool:
        return self in (BookingStatus.CHECKED_OUT, BookingStatus.CANCELLED)


# ── Payment ───────────────────────────────────────────────────────────────────

class PaymentMethod(str, enum.Enum):
    CASH = "CASH"
    CARD = "CARD"
    TRANSFER = "TRANSFER"


class PaymentStatus(str, enum.Enum):
    PAID = "PAID"
    REFUNDED = "REFUNDED"
    VOID = "VOID"


# ── Staff ─────────────────────────────────────────────────────────────────────

class StaffRole(str, enum.Enum):
    HOUSEKEEPING = "HOUSEKEEPING"
    SUPERVISOR = "SUPERVISOR"
    FRONTDESK = "FRONTDESK"


# ── Cleaning Task ─────────────────────────────────────────────────────────────

class CleaningTaskType(str, enum.Enum):
    TURNOVER = "TURNOVER"     # Full turnover after checkout
    DAILY = "DAILY"           # Daily service for staying guests
    DEEP = "DEEP"             # Deep clean
    INSPECTION = "INSPECTION" # Quality inspection


class CleaningTaskStatus(str, enum.Enum):
    """
    Transitions:
        PENDING → ASSIGNED → IN_PROGRESS → DONE
        Any state → CANCELLED
    """
    PENDING = "PENDING"
    ASSIGNED = "ASSIGNED"
    IN_PROGRESS = "IN_PROGRESS"
    DONE = "DONE"
    CANCELLED = "CANCELLED"


class TaskPriority(str, enum.Enum):
    LOW = "LOW"
    NORMAL = "NORMAL"
    HIGH = "HIGH"


# ── Maintenance Request ───────────────────────────────────────────────────────

class MaintenanceStatus(str, enum.Enum):
    """
    Transitions:
        OPEN → IN_PROGRESS → DONE
        Any active state → CANCELLED
    """
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    DONE = "DONE"
    CANCELLED = "CANCELLED"


# ── Actor Roles (authorization) ────────────────────────────────────────────────

class ActorRole(str, enum.Enum):
    """Application-level roles for authorization decisions."""
    GUEST = "guest"
    RECEPTIONIST = "receptionist"
    MANAGER = "manager"
    SYSTEM = "system"

    @property
    def is_staff(self) -> bool:
        return self in (ActorRole.RECEPTIONIST, ActorRole.MANAGER, ActorRole.SYSTEM)

    @property
    def is_manager_or_above(self) -> bool:
        return self in (ActorRole.MANAGER, ActorRole.SYSTEM)


# ── Approval / Workflow ────────────────────────────────────────────────────────

class ApprovalCategory(str, enum.Enum):
    """Determines whether an operation needs a confirmation step."""
    READ_ONLY = "A"    # Auto-execute
    LOW_IMPACT = "B"   # Auto for staff, confirm for guest
    HIGH_IMPACT = "C"  # Always requires explicit confirmation


class ApprovalStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    EXECUTED = "executed"
