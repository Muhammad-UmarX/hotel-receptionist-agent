"""
app/services/housekeeping.py
────────────────────────────
Housekeeping and maintenance service managing room turnover cleaning tasks,
staff task assignments, facility repairs, and physical room status synchronization.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.core.exceptions import (
    MaintenanceRequestNotFoundError,
    RoomNotFoundError,
    TaskNotFoundError,
)
from app.db.models.cleaning_task import CleaningTask
from app.db.models.maintenance_request import MaintenanceRequest
from app.db.repositories.cleaning_task import CleaningTaskRepository
from app.db.repositories.maintenance_request import MaintenanceRequestRepository
from app.db.repositories.room import RoomRepository
from app.domain.enums import (
    CleaningTaskStatus,
    MaintenanceStatus,
    RoomStatus,
)
from app.domain.rules import (
    validate_cleaning_task_transition,
    validate_maintenance_transition,
)
from app.schemas.operations import (
    CleaningTaskCreateDTO,
    CleaningTaskDTO,
    CleaningTaskUpdateDTO,
    MaintenanceRequestCreateDTO,
    MaintenanceRequestDTO,
    MaintenanceRequestUpdateDTO,
)


class HousekeepingService:
    def __init__(
        self,
        cleaning_repo: CleaningTaskRepository,
        maintenance_repo: MaintenanceRequestRepository,
        room_repo: RoomRepository,
    ) -> None:
        self._cleaning_repo = cleaning_repo
        self._maintenance_repo = maintenance_repo
        self._room_repo = room_repo

    # ── Cleaning Tasks ────────────────────────────────────────────────────────

    def create_cleaning_task(self, data: CleaningTaskCreateDTO) -> CleaningTaskDTO:
        """Create a new cleaning task for a room."""
        room = self._room_repo.get_by_id(data.room_id)
        if room is None:
            raise RoomNotFoundError(
                message=f"Room with ID {data.room_id} does not exist",
                details={"room_id": data.room_id},
            )

        task = CleaningTask(
            RoomId=data.room_id,
            TaskType=data.task_type,
            Priority=data.priority,
            StaffId=data.staff_id,
            Note=data.notes,
            Status=CleaningTaskStatus.PENDING,
        )
        created = self._cleaning_repo.add(task)
        return CleaningTaskDTO.model_validate(created)

    def update_cleaning_task(self, task_id: int, data: CleaningTaskUpdateDTO) -> CleaningTaskDTO:
        """
        Update cleaning task status, assignment, or notes.
        When marked DONE, automatically sets the room to AVAILABLE if it was CLEANING/DIRTY.
        """
        task = self._cleaning_repo.get_by_id(task_id)
        if task is None:
            raise TaskNotFoundError(
                message=f"Cleaning task with ID {task_id} does not exist",
                details={"task_id": task_id},
            )

        if data.status is not None:
            validate_cleaning_task_transition(task.Status, data.status)
            task.Status = data.status

            if data.status == CleaningTaskStatus.DONE:
                room = self._room_repo.get_by_id(task.RoomId)
                if room and room.Status in (RoomStatus.CLEANING, RoomStatus.DIRTY):
                    room.Status = RoomStatus.AVAILABLE

        if data.staff_id is not None:
            task.StaffId = data.staff_id
        if data.priority is not None:
            task.Priority = data.priority
        if data.notes is not None:
            task.Note = data.notes

        return CleaningTaskDTO.model_validate(task)

    def list_pending_cleaning_tasks(self, limit: int = 50) -> Sequence[CleaningTaskDTO]:
        """List active/pending cleaning tasks ordered by priority."""
        tasks = self._cleaning_repo.list_pending(limit=limit)
        return [CleaningTaskDTO.model_validate(t) for t in tasks]

    def list_room_cleaning_tasks(
        self, room_id: int, active_only: bool = False
    ) -> Sequence[CleaningTaskDTO]:
        """List all cleaning tasks associated with a physical room."""
        tasks = self._cleaning_repo.list_by_room(room_id, active_only=active_only)
        return [CleaningTaskDTO.model_validate(t) for t in tasks]

    # ── Maintenance Requests ──────────────────────────────────────────────────

    def create_maintenance_request(
        self, data: MaintenanceRequestCreateDTO
    ) -> MaintenanceRequestDTO:
        """Record a new maintenance issue for a room and optionally flag room to MAINTENANCE."""
        room = self._room_repo.get_by_id(data.room_id)
        if room is None:
            raise RoomNotFoundError(
                message=f"Room with ID {data.room_id} does not exist",
                details={"room_id": data.room_id},
            )

        req = MaintenanceRequest(
            RoomId=data.room_id,
            Note=data.note,
            Status=MaintenanceStatus.OPEN,
        )
        created = self._maintenance_repo.add(req)
        return MaintenanceRequestDTO.model_validate(created)

    def update_maintenance_request(
        self, request_id: int, data: MaintenanceRequestUpdateDTO
    ) -> MaintenanceRequestDTO:
        """
        Update maintenance status or notes.
        If marked DONE and room was in MAINTENANCE, sets room status to AVAILABLE.
        """
        req = self._maintenance_repo.get_by_id(request_id)
        if req is None:
            raise MaintenanceRequestNotFoundError(
                message=f"Maintenance request with ID {request_id} does not exist",
                details={"request_id": request_id},
            )

        if data.status is not None:
            validate_maintenance_transition(req.Status, data.status)
            req.Status = data.status

            if data.status == MaintenanceStatus.DONE:
                room = self._room_repo.get_by_id(req.RoomId)
                if room and room.Status == RoomStatus.MAINTENANCE:
                    room.Status = RoomStatus.AVAILABLE

        if data.note is not None:
            req.Note = data.note

        return MaintenanceRequestDTO.model_validate(req)

    def list_open_maintenance_requests(self, limit: int = 50) -> Sequence[MaintenanceRequestDTO]:
        """List all open or in-progress maintenance requests."""
        requests = self._maintenance_repo.list_open(limit=limit)
        return [MaintenanceRequestDTO.model_validate(r) for r in requests]

    def list_room_maintenance_requests(
        self, room_id: int, active_only: bool = False
    ) -> Sequence[MaintenanceRequestDTO]:
        """List maintenance requests for a specific room."""
        requests = self._maintenance_repo.list_by_room(room_id, active_only=active_only)
        return [MaintenanceRequestDTO.model_validate(r) for r in requests]
