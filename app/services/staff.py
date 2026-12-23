"""
app/services/staff.py
─────────────────────
Staff management service for listing employees by role and inspecting
housekeeping task assignments and completion statistics.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.core.exceptions import NotFoundError
from app.db.repositories.cleaning_task import CleaningTaskRepository
from app.db.repositories.staff import StaffRepository
from app.domain.enums import CleaningTaskStatus, StaffRole
from app.schemas.operations import CleaningTaskDTO, StaffDTO, StaffTaskStatsDTO


class StaffService:
    def __init__(
        self,
        staff_repo: StaffRepository,
        cleaning_repo: CleaningTaskRepository,
    ) -> None:
        self._staff_repo = staff_repo
        self._cleaning_repo = cleaning_repo

    def list_staff(
        self,
        role: StaffRole | None = None,
        active_only: bool = False,
    ) -> Sequence[StaffDTO]:
        """Retrieve hotel employees optionally filtered by department role or active status."""
        members = self._staff_repo.list_staff(role=role, active_only=active_only)
        return [StaffDTO.model_validate(m) for m in members]

    def get_staff_tasks(
        self,
        staff_id: int,
        pending_only: bool = False,
    ) -> Sequence[CleaningTaskDTO]:
        """Retrieve cleaning tasks assigned to a specific staff member."""
        staff = self._staff_repo.get_by_id(staff_id)
        if staff is None:
            raise NotFoundError(
                message=f"Staff member with ID {staff_id} does not exist",
                details={"staff_id": staff_id},
            )
        tasks = self._cleaning_repo.list_by_staff(staff_id)
        if pending_only:
            tasks = [
                t
                for t in tasks
                if t.Status
                in (
                    CleaningTaskStatus.PENDING,
                    CleaningTaskStatus.ASSIGNED,
                    CleaningTaskStatus.IN_PROGRESS,
                )
            ]
        return [CleaningTaskDTO.model_validate(t) for t in tasks]

    def get_staff_task_stats(self, staff_id: int) -> StaffTaskStatsDTO:
        """Compute housekeeping task completion counts for a specific staff member."""
        staff = self._staff_repo.get_by_id(staff_id)
        if staff is None:
            raise NotFoundError(
                message=f"Staff member with ID {staff_id} does not exist",
                details={"staff_id": staff_id},
            )
        tasks = self._cleaning_repo.list_by_staff(staff_id)
        return StaffTaskStatsDTO(
            staff_id=staff.StaffId,
            full_name=staff.FullName,
            role=staff.Role,
            total_tasks=len(tasks),
            pending_tasks=sum(
                1
                for t in tasks
                if t.Status in (CleaningTaskStatus.PENDING, CleaningTaskStatus.ASSIGNED)
            ),
            in_progress_tasks=sum(1 for t in tasks if t.Status == CleaningTaskStatus.IN_PROGRESS),
            completed_tasks=sum(1 for t in tasks if t.Status == CleaningTaskStatus.DONE),
            cancelled_tasks=sum(1 for t in tasks if t.Status == CleaningTaskStatus.CANCELLED),
        )
