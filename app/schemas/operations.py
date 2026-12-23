"""
app/schemas/operations.py
─────────────────────────
Pydantic schemas and DTOs for housekeeping, maintenance requests, and operational reporting.
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import (
    CleaningTaskStatus,
    CleaningTaskType,
    MaintenanceStatus,
    StaffRole,
    TaskPriority,
)
from app.schemas.room import OccupancySummaryDTO, RoomDTO


class CleaningTaskDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    task_id: int = Field(..., validation_alias="TaskId", description="Unique cleaning task ID")
    room_id: int = Field(..., validation_alias="RoomId", description="Room assigned to clean")
    staff_id: int | None = Field(
        default=None, validation_alias="StaffId", description="Assigned housekeeper staff ID"
    )
    task_type: CleaningTaskType = Field(
        ..., validation_alias="TaskType", description="Type of cleaning task"
    )
    status: CleaningTaskStatus = Field(
        ..., validation_alias="Status", description="Current task status"
    )
    priority: TaskPriority | None = Field(
        default=TaskPriority.NORMAL, validation_alias="Priority", description="Task priority"
    )
    note: str | None = Field(
        default=None, validation_alias="Note", description="Special instructions"
    )
    created_at: datetime | None = Field(
        default=None, validation_alias="Created_at", description="Creation timestamp"
    )
    room: RoomDTO | None = Field(default=None, description="Eagerly loaded room info")


class CleaningTaskCreateDTO(BaseModel):
    room_id: int = Field(..., gt=0, description="Target room ID")
    task_type: CleaningTaskType = Field(
        default=CleaningTaskType.TURNOVER, description="Cleaning task type"
    )
    priority: TaskPriority = Field(default=TaskPriority.NORMAL, description="Task urgency")
    staff_id: int | None = Field(default=None, gt=0, description="Optional assigned staff ID")
    notes: str | None = Field(default=None, max_length=255, description="Instructions")


class CleaningTaskUpdateDTO(BaseModel):
    status: CleaningTaskStatus | None = Field(default=None, description="New status")
    staff_id: int | None = Field(default=None, gt=0, description="Assign or reassign staff")
    priority: TaskPriority | None = Field(default=None, description="Updated priority")
    notes: str | None = Field(default=None, max_length=255, description="Updated notes")


class MaintenanceRequestDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    request_id: int = Field(..., validation_alias="RequestId", description="Unique request ID")
    room_id: int = Field(..., validation_alias="RoomId", description="Room requiring maintenance")
    status: MaintenanceStatus = Field(
        ..., validation_alias="Status", description="Maintenance progress status"
    )
    note: str | None = Field(default=None, validation_alias="Note", description="Issue description")
    created_at: datetime | None = Field(
        default=None, validation_alias="Created_at", description="Creation timestamp"
    )
    room: RoomDTO | None = Field(default=None, description="Eagerly loaded room info")


class MaintenanceRequestCreateDTO(BaseModel):
    room_id: int = Field(..., gt=0, description="Target room ID")
    note: str = Field(
        ..., min_length=1, max_length=255, description="Description of maintenance issue"
    )


class MaintenanceRequestUpdateDTO(BaseModel):
    status: MaintenanceStatus | None = Field(default=None, description="New maintenance status")
    note: str | None = Field(default=None, max_length=255, description="Updated note")


class DailyOperationalReportDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    report_date: date
    arrivals_count: int
    departures_count: int
    overdue_checkouts_count: int
    pending_cleaning_tasks_count: int
    open_maintenance_requests_count: int
    occupancy: OccupancySummaryDTO


class StaffDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    staff_id: int = Field(..., validation_alias="StaffId")
    full_name: str = Field(..., validation_alias="FullName")
    phone: str = Field(..., validation_alias="Phone")
    role: StaffRole = Field(..., validation_alias="Role")
    is_active: bool = Field(..., validation_alias="Is_active")


class StaffTaskStatsDTO(BaseModel):
    staff_id: int
    full_name: str
    role: StaffRole
    total_tasks: int
    pending_tasks: int
    in_progress_tasks: int
    completed_tasks: int
    cancelled_tasks: int
