"""
app/services/reporting.py
─────────────────────────
Operational reporting service aggregating daily arrivals, departures, overdue checkouts,
pending housekeeping tasks, open maintenance tickets, and live occupancy metrics.
"""
from __future__ import annotations

from datetime import date

from app.db.repositories.booking import BookingRepository
from app.db.repositories.cleaning_task import CleaningTaskRepository
from app.db.repositories.maintenance_request import MaintenanceRequestRepository
from app.db.repositories.room import RoomRepository
from app.domain.enums import RoomStatus
from app.domain.rules import today_utc
from app.schemas.operations import DailyOperationalReportDTO
from app.schemas.room import OccupancySummaryDTO


class ReportingService:
    def __init__(
        self,
        booking_repo: BookingRepository,
        room_repo: RoomRepository,
        cleaning_repo: CleaningTaskRepository,
        maintenance_repo: MaintenanceRequestRepository,
    ) -> None:
        self._booking_repo = booking_repo
        self._room_repo = room_repo
        self._cleaning_repo = cleaning_repo
        self._maintenance_repo = maintenance_repo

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
