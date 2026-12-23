"""
app/agent/state.py
──────────────────
Typed state definition for the Hotel Receptionist LangGraph workflow.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Any

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict

from app.core.security import Actor
from app.domain.enums import ApprovalCategory, ApprovalStatus


class PendingApproval(TypedDict, total=False):
    """
    Metadata for an operation paused for human confirmation (Category B or C).
    """

    approval_id: str
    action_type: str
    tool_name: str
    tool_input: dict[str, Any]
    category: ApprovalCategory
    description: str
    status: ApprovalStatus
    requested_by: str  # actor_id
    created_at: str  # ISO timestamp


class AgentState(TypedDict, total=False):
    """
    Core state for the LangGraph hotel receptionist conversation workflow.
    """

    messages: Annotated[Sequence[BaseMessage], add_messages]
    thread_id: str
    actor: Actor
    pending_approval: PendingApproval | None
    next_step: str | None
    error: str | None
