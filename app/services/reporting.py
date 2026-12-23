"""
app/services/reporting.py
─────────────────────────
Operational reporting service aggregating daily arrivals, departures, overdue checkouts,
pending housekeeping tasks, open maintenance tickets, and live occupancy metrics.
"""

from __future__ import annotations

from collections import Counter
from datetime import date
from decimal import Decimal

from app.core.exceptions import ValidationError
from app.db.repositories.booking import BookingRepository
from app.db.repositories.cleaning_task import CleaningTaskRepository
from app.db.repositories.maintenance_request import MaintenanceRequestRepository
from app.db.repositories.payment import PaymentRepository
from app.db.repositories.room import RoomRepository
from app.domain.enums import BookingStatus, PaymentStatus, RoomStatus
from app.domain.rules import today_utc
from app.schemas.operations import DailyOperationalReportDTO
from app.schemas.payment import RevenueReportDTO
from app.schemas.room import OccupancySummaryDTO


class ReportingService:
    def __init__(
        self,
        booking_repo: BookingRepository,
        room_repo: RoomRepository,
        cleaning_repo: CleaningTaskRepository,
        maintenance_repo: MaintenanceRequestRepository,
        payment_repo: PaymentRepository | None = None,
    ) -> None:
        self._booking_repo = booking_repo
        self._room_repo = room_repo
        self._cleaning_repo = cleaning_repo
        self._maintenance_repo = maintenance_repo
        self._payment_repo = payment_repo

    def get_daily_operational_summary(
        self, report_date: date | None = None
    ) -> DailyOperationalReportDTO:
        """
        Aggregate day-to-day front desk metrics:
        - Expected check-ins (arrivals)
        - Expected check-outs (departures)
        - Overdue check-outs (guests exceeding departure time)
        - Pending/in-progress housekeeping tasks
        - Open maintenance requests
        - Current room occupancy distribution
        """
        d = report_date or today_utc()

        arrivals = self._booking_repo.list_arrivals_by_date(d)
        departures = self._booking_repo.list_departures_by_date(d)
        overdue = self._booking_repo.list_overdue_checkouts(d)
        pending_cleaning = self._cleaning_repo.list_pending(limit=200)
        open_maintenance = self._maintenance_repo.list_open(limit=200)
        occupancy_counts = self._room_repo.get_occupancy_summary()

        occupancy_dto = OccupancySummaryDTO(
            total_rooms=sum(occupancy_counts.values()),
            counts_by_status=occupancy_counts,
            available_count=occupancy_counts.get(RoomStatus.AVAILABLE.value, 0),
            occupied_count=occupancy_counts.get(RoomStatus.OCCUPIED.value, 0),
            dirty_count=occupancy_counts.get(RoomStatus.DIRTY.value, 0),
            cleaning_count=occupancy_counts.get(RoomStatus.CLEANING.value, 0),
            maintenance_count=occupancy_counts.get(RoomStatus.MAINTENANCE.value, 0),
        )

        return DailyOperationalReportDTO(
            report_date=d,
            arrivals_count=len(arrivals),
            departures_count=len(departures),
            overdue_checkouts_count=len(overdue),
            pending_cleaning_tasks_count=len(pending_cleaning),
            open_maintenance_requests_count=len(open_maintenance),
            occupancy=occupancy_dto,
        )

    def get_revenue_and_booking_report(
        self, start_date: date, end_date: date
    ) -> RevenueReportDTO:
        """
        Aggregate revenue, payment breakdowns, cancellation statistics, average stay
        duration, and busiest check-in dates over [start_date, end_date].
        """
        if end_date < start_date:
            raise ValidationError(
                message="end_date must be on or after start_date",
                details={"start_date": str(start_date), "end_date": str(end_date)},
            )

        payments = (
            self._payment_repo.list_by_date_range(start_date, end_date)
            if self._payment_repo is not None
            else []
        )

        total_revenue = Decimal("0.00")
        refunded_amount = Decimal("0.00")
        paid_count = 0
        by_room_type: dict[str, Decimal] = {}
        by_method: dict[str, Decimal] = {}

        for p in payments:
            amt = Decimal(str(p.Amount))
            if p.Status == PaymentStatus.PAID:
                total_revenue += amt
                paid_count += 1
                method_key = p.Method.value
                by_method[method_key] = by_method.get(method_key, Decimal("0.00")) + amt
                room_type_key = "UNKNOWN"
                if getattr(p, "booking", None) is not None and getattr(p.booking, "room", None) is not None:
                    room_type_key = p.booking.room.RoomType.value
                by_room_type[room_type_key] = by_room_type.get(room_type_key, Decimal("0.00")) + amt
            elif p.Status == PaymentStatus.REFUNDED:
                refunded_amount += amt

        # Query bookings overlapping [start_date, end_date + 1 day)
        from datetime import timedelta

        bookings = self._booking_repo.list_by_date_range(
            start_date, end_date + timedelta(days=1), limit=500
        )
        total_bookings = len(bookings)
        cancelled_bookings = sum(1 for b in bookings if b.Status == BookingStatus.CANCELLED)
        cancellation_rate = (
            round((cancelled_bookings / total_bookings) * 100.0, 2) if total_bookings > 0 else 0.0
        )

        non_cancelled = [b for b in bookings if b.Status != BookingStatus.CANCELLED]
        if non_cancelled:
            total_nights = sum(max(1, (b.CheckOut - b.CheckIn).days) for b in non_cancelled)
            avg_stay = round(total_nights / len(non_cancelled), 2)
        else:
            avg_stay = 0.0

        checkin_counter = Counter(str(b.CheckIn) for b in non_cancelled)
        busiest: list[dict[str, int | str]] = [
            {"date": d_str, "bookings_count": cnt}
            for d_str, cnt in checkin_counter.most_common(5)
        ]

        return RevenueReportDTO(
            start_date=start_date,
            end_date=end_date,
            total_revenue=total_revenue.quantize(Decimal("0.01")),
            paid_payments_count=paid_count,
            refunded_amount=refunded_amount.quantize(Decimal("0.01")),
            revenue_by_room_type={k: v.quantize(Decimal("0.01")) for k, v in by_room_type.items()},
            revenue_by_payment_method={k: v.quantize(Decimal("0.01")) for k, v in by_method.items()},
            total_bookings=total_bookings,
            cancelled_bookings=cancelled_bookings,
            cancellation_rate_percent=cancellation_rate,
            average_stay_nights=avg_stay,
            busiest_checkin_dates=busiest,
            currency="HKD",
        )
