"""
app/schemas/chat.py
───────────────────
Pydantic schemas and DTOs for the Conversational Agent / Chat API.
Supports conversational interactions, thread state, and human approval workflows.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.domain.enums import ApprovalStatus


class ChatMessageDTO(BaseModel):
    """A single message in the conversation thread."""

    role: Literal["user", "assistant", "system", "tool"] = Field(
        description="Role of the entity sending the message."
    )
    content: str = Field(description="Textual content of the message.")
    timestamp: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(),
        description="ISO-8601 UTC timestamp of the message.",
    )
    tool_calls: list[dict[str, Any]] | None = Field(
        default=None,
        description="Optional tool calls initiated by this message if assistant.",
    )


class ChatRequestDTO(BaseModel):
    """Incoming request to interact with the Hotel Receptionist Agent."""

    message: str = Field(
        ...,
        min_length=1,
        max_length=4000,
        description="User text prompt or message for the receptionist.",
        examples=["Do you have any deluxe rooms available from tomorrow for 3 nights?"],
    )
    thread_id: str | None = Field(
        default=None,
        description="Unique conversation thread ID. If omitted, a new thread ID is generated.",
        examples=["th-8a3b1f9e"],
    )
    customer_id: int | None = Field(
        default=None,
        description="Optional customer ID for authenticated guests.",
    )


class ApprovalDecisionRequestDTO(BaseModel):
    """Decision submitted by guest or operator to approve/reject a paused operation."""

    approval_id: str = Field(
        ...,
        description="Identifier of the pending approval request.",
        examples=["apr-7d12f4b0"],
    )
    decision: Literal["APPROVE", "REJECT"] = Field(
        ...,
        description="Decision: APPROVE to execute the operation, REJECT to cancel it.",
        examples=["APPROVE"],
    )
    reason: str | None = Field(
        default=None,
        max_length=500,
        description="Optional explanation for the decision.",
    )


class PendingApprovalDTO(BaseModel):
    """Details of an operation paused waiting for human confirmation."""

    approval_id: str
    action_type: str
    tool_name: str
    tool_input: dict[str, Any]
    category: str
    description: str
    status: ApprovalStatus
    requested_by: str
    created_at: str


class ChatResponseDTO(BaseModel):
    """Outgoing response from the Hotel Receptionist Agent."""

    thread_id: str = Field(description="Conversation thread identifier.")
    reply: str = Field(description="Agent's natural language response.")
    tools_called: list[str] = Field(
        default_factory=list,
        description="List of tool names invoked during this turn.",
    )
    pending_approval: PendingApprovalDTO | None = Field(
        default=None,
        description="Metadata if the workflow was paused for human confirmation.",
    )
    status: Literal["completed", "pending_approval", "error"] = Field(
        default="completed",
        description="Current state of the conversational workflow.",
    )


class ChatHistoryResponseDTO(BaseModel):
    """Conversation history and state for a thread."""

    thread_id: str
    messages: list[ChatMessageDTO]
    pending_approval: PendingApprovalDTO | None = None
