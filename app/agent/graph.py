"""
app/agent/graph.py
──────────────────
LangGraph workflow for the Hotel Receptionist AI Agent.
Orchestrates reasoning, tool execution, safety boundaries, and human confirmation workflows.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.agent.models import get_chat_model
from app.agent.prompts import build_system_message
from app.agent.state import AgentState, PendingApproval
from app.agent.tools import HotelServices, create_hotel_tools
from app.domain.enums import ActorRole, ApprovalCategory, ApprovalStatus

# High-impact operations requiring explicit confirmation for guests
CATEGORY_C_TOOLS = {
    "create_reservation",
    "cancel_reservation",
    "modify_reservation",
    "check_in_guest",
    "check_out_guest",
    "update_room_status",
    "update_guest_profile",
    "record_payment",
    "refund_payment",
    "update_cleaning_task",
    "update_maintenance_request",
}

# Staff-only operational, financial, and administrative tools (blocked for GUEST actors)
STAFF_ONLY_TOOLS = {
    "check_in_guest",
    "check_out_guest",
    "get_daily_arrivals",
    "get_daily_departures",
    "get_overdue_checkouts",
    "list_checked_in_guests",
    "update_room_status",
    "list_pending_cleaning_tasks",
    "update_cleaning_task",
    "list_open_maintenance_requests",
    "update_maintenance_request",
    "get_operational_summary",
    "get_revenue_report",
    "list_unpaid_bookings",
    "record_payment",
    "refund_payment",
    "list_staff",
    "get_staff_tasks",
    "list_reservations_by_date_range",
    "search_guests",
}


def create_receptionist_graph(
    model: BaseChatModel | None = None,
    tools: Sequence[BaseTool] | None = None,
    services: HotelServices | None = None,
    session: Session | None = None,
    checkpointer: BaseCheckpointSaver | None = None,
    enable_approval_checks: bool = True,
):
    """
    Construct, compile, and return the Hotel Receptionist LangGraph workflow.
    """
    # 1. Resolve services & tools
    if tools is None:
        if services is None:
            if session is None:
                raise ValueError("Must provide either tools, services, or an active DB session.")
            services = HotelServices.from_session(session)
        tools = create_hotel_tools(services)

    tool_map = {t.name: t for t in tools}

    # 2. Resolve model (pre-bind full toolset for staff and guest-only toolset for guests)
    chat_model = model or get_chat_model()
    guest_tools = [t for t in tools if t.name not in STAFF_ONLY_TOOLS]
    staff_model_with_tools = chat_model.bind_tools(tools)
    guest_model_with_tools = chat_model.bind_tools(guest_tools)

    # 3. Define Graph Nodes

    def call_model(state: AgentState) -> dict[str, Any]:
        """Invoke the chat model with conversation messages and actor context."""
        messages = list(state.get("messages", []))
        actor = state.get("actor")

        # Inject or update leading SystemMessage if not present
        if not messages or not isinstance(messages[0], SystemMessage):
            system_prompt = build_system_message(actor)
            messages = [SystemMessage(content=system_prompt)] + messages

        active_model = (
            guest_model_with_tools
            if actor is not None and actor.role == ActorRole.GUEST
            else staff_model_with_tools
        )
        response = active_model.invoke(messages)
        return {"messages": [response]}

    def approval_and_routing(state: AgentState) -> str:
        """
        Check if the last AIMessage called tools, and whether any require approval.
        """
        messages = state.get("messages", [])
        if not messages:
            return END

        last_message = messages[-1]
        if not isinstance(last_message, AIMessage) or not last_message.tool_calls:
            return END

        if not enable_approval_checks:
            return "execute_tools"

        actor = state.get("actor")
        # Staff roles (Receptionist, Manager, System) bypass guest confirmation for operational tools
        if actor and actor.role.is_staff and actor.role != ActorRole.GUEST:
            return "execute_tools"

        pending = state.get("pending_approval")
        # Check if any tool call is Category C
        for tool_call in last_message.tool_calls:
            t_name = tool_call["name"]
            if t_name in CATEGORY_C_TOOLS:
                # If already approved in state, allow execution
                if pending and pending.get("status") == ApprovalStatus.APPROVED:
                    return "execute_tools"
                return "request_approval"

        return "execute_tools"

    def request_approval_node(state: AgentState) -> dict[str, Any]:
        """
        Pause Category C execution, record pending approval metadata in state,
        and prompt the user for explicit confirmation.
        """
        messages = state.get("messages", [])
        if not messages:
            return {}
        last_message = messages[-1]
        if not isinstance(last_message, AIMessage) or not last_message.tool_calls:
            return {}
        actor = state.get("actor")
        tool_call = last_message.tool_calls[0]
        tool_name = tool_call["name"]
        tool_args = tool_call.get("args", {})

        approval_id = f"apr-{uuid.uuid4().hex[:8]}"
        desc = f"Action: {tool_name.replace('_', ' ').title()} with details: {tool_args}"

        pending: PendingApproval = {
            "approval_id": approval_id,
            "action_type": tool_name,
            "tool_name": tool_name,
            "tool_input": tool_args,
            "category": ApprovalCategory.HIGH_IMPACT,
            "description": desc,
            "status": ApprovalStatus.PENDING,
            "requested_by": actor.actor_id if actor else "guest",
            "created_at": datetime.now(UTC).isoformat(),
        }

        confirmation_prompt = (
            f"Before I proceed, please confirm the following details for your {tool_name.replace('_', ' ')}:\n"
            f"{tool_args}\n\n"
            "Would you like me to proceed with this request? (Please reply YES to confirm or NO to cancel)."
        )

        return {
            "pending_approval": pending,
            "messages": [AIMessage(content=confirmation_prompt)],
        }

    def execute_tools(state: AgentState) -> dict[str, Any]:
        """Execute called tool(s) and return structured ToolMessages."""
        messages = state.get("messages", [])
        if not messages:
            return {}
        last_message = messages[-1]
        if not isinstance(last_message, AIMessage) or not last_message.tool_calls:
            return {}
        tool_outputs: list[ToolMessage] = []

        actor = state.get("actor")

        for call in last_message.tool_calls:
            t_name = call["name"]
            t_args = call.get("args", {})
            call_id = call.get("id", str(uuid.uuid4()))

            # Enforce deterministic role-based access control for staff-only tools
            if (
                actor is not None
                and actor.role == ActorRole.GUEST
                and t_name in STAFF_ONLY_TOOLS
            ):
                content = str(
                    {
                        "success": False,
                        "error": f"Authorization denied: '{t_name}' requires hotel staff privileges.",
                        "error_code": "AUTHORIZATION_DENIED",
                    }
                )
                tool_outputs.append(ToolMessage(content=content, tool_call_id=call_id))
                continue

            tool_instance = tool_map.get(t_name)
            if tool_instance is None:
                content = str({"success": False, "error": f"Tool '{t_name}' is not registered."})
            else:
                try:
                    result = tool_instance.invoke(t_args)
                    content = str(result)
                except Exception as e:
                    content = str({"success": False, "error": str(e)})

            tool_outputs.append(ToolMessage(content=content, tool_call_id=call_id))

        # Clear pending approval once executed
        return {
            "messages": tool_outputs,
            "pending_approval": None,
        }

    # 4. Construct State Graph
    workflow = StateGraph(AgentState)  # type: ignore[arg-type]

    workflow.add_node("agent", call_model)
    workflow.add_node("request_approval", request_approval_node)
    workflow.add_node("execute_tools", execute_tools)

    workflow.add_edge(START, "agent")

    workflow.add_conditional_edges(
        "agent",
        approval_and_routing,
        {
            "execute_tools": "execute_tools",
            "request_approval": "request_approval",
            END: END,
        },
    )

    # After tools execute, route back to agent to synthesize the final response
    workflow.add_edge("execute_tools", "agent")
    workflow.add_edge("request_approval", END)

    saver = checkpointer if checkpointer is not None else MemorySaver()
    return workflow.compile(checkpointer=saver)
