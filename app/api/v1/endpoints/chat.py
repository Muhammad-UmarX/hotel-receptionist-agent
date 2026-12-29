"""
app/api/v1/endpoints/chat.py
────────────────────────────
Conversational agent endpoints: natural language interaction,
human-in-the-loop approval workflows, and conversation history.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Header, Request, status
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.api.dependencies import get_compiled_graph
from app.core.exceptions import (
    ApprovalAlreadyProcessedError,
    NotFoundError,
    ValidationError,
)
from app.core.security import Actor, get_current_actor
from app.domain.enums import ActorRole, ApprovalStatus
from app.schemas.api import APIResponse
from app.schemas.chat import (
    ApprovalDecisionRequestDTO,
    ChatHistoryResponseDTO,
    ChatMessageDTO,
    ChatRequestDTO,
    ChatResponseDTO,
    PendingApprovalDTO,
)

router = APIRouter(prefix="/chat", tags=["Agent / Chat"])


def _extract_text_content(content: Any) -> str:
    """Extract clean natural-language text from string or structured LLM content blocks."""
    if not content:
        return ""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict):
                block_type = item.get("type")
                if block_type in (None, "text") and isinstance(item.get("text"), str):
                    parts.append(item["text"])
            elif isinstance(item, str):
                parts.append(item)
        return "".join(parts).strip()
    return str(content).strip()


def _resolve_actor(
    explicit_actor: Actor | None,
    customer_id: int | None = None,
) -> Actor:
    """Resolve current actor, falling back to a guest actor if unauthenticated."""
    if explicit_actor is not None:
        return explicit_actor
    return Actor(
        actor_id=f"guest_{customer_id or 'anon'}",
        role=ActorRole.GUEST,
        customer_id=customer_id,
        name="Guest",
    )


@router.post(
    "",
    response_model=APIResponse[ChatResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Chat with Hotel Receptionist AI Agent",
    description="Send a message to the receptionist agent. The agent invokes tools and manages safety checkpoints.",
)
async def chat_with_agent(
    payload: ChatRequestDTO,
    request: Request,
    authorization: str | None = Header(default=None),
    x_dev_actor: str | None = Header(default=None),
    graph: Any = Depends(get_compiled_graph),
) -> APIResponse[ChatResponseDTO]:
    # 1. Resolve actor identity
    actor: Actor
    try:
        actor = await get_current_actor(
            request, authorization=authorization, x_dev_actor=x_dev_actor
        )
    except Exception:
        actor = _resolve_actor(None, payload.customer_id)

    if payload.customer_id is not None and actor.is_guest:
        actor = Actor(
            actor_id=actor.actor_id,
            role=actor.role,
            name=actor.name,
            customer_id=payload.customer_id,
        )

    # 2. Establish thread ID
    thread_id = payload.thread_id or f"th-{uuid.uuid4().hex[:10]}"
    config = {"configurable": {"thread_id": thread_id}}

    # 3. Invoke LangGraph workflow
    input_state = {
        "messages": [HumanMessage(content=payload.message)],
        "actor": actor,
        "thread_id": thread_id,
    }

    result = graph.invoke(input_state, config=config)

    # 4. Extract reply and tools
    messages = result.get("messages", [])
    reply_text = "I have processed your request."
    tools_called: list[str] = []

    for msg in messages:
        if isinstance(msg, AIMessage):
            clean_text = _extract_text_content(msg.content)
            if clean_text:
                reply_text = clean_text
            if msg.tool_calls:
                for tc in msg.tool_calls:
                    tools_called.append(tc.get("name", "unknown_tool"))
        elif isinstance(msg, ToolMessage):
            # Already captured
            pass

    # 5. Extract pending approval if any
    pending_raw = result.get("pending_approval")
    pending_dto: PendingApprovalDTO | None = None
    workflow_status = "completed"

    if pending_raw and isinstance(pending_raw, dict):
        status_val = pending_raw.get("status")
        if status_val == ApprovalStatus.PENDING:
            workflow_status = "pending_approval"
            pending_dto = PendingApprovalDTO(
                approval_id=pending_raw.get("approval_id", ""),
                action_type=pending_raw.get("action_type", ""),
                tool_name=pending_raw.get("tool_name", ""),
                tool_input=pending_raw.get("tool_input", {}),
                category=str(pending_raw.get("category", "HIGH_IMPACT")),
                description=pending_raw.get("description", ""),
                status=ApprovalStatus.PENDING,
                requested_by=pending_raw.get("requested_by", "guest"),
                created_at=pending_raw.get("created_at", ""),
            )

    response_data = ChatResponseDTO(
        thread_id=thread_id,
        reply=reply_text,
        tools_called=tools_called,
        pending_approval=pending_dto,
        status=workflow_status,  # type: ignore[arg-type]
    )
    return APIResponse(success=True, data=response_data)


@router.post(
    "/approve",
    response_model=APIResponse[ChatResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Submit human approval for a paused operation",
    description="Explicitly approve or reject an operation paused at a human confirmation checkpoint.",
)
async def submit_approval(
    payload: ApprovalDecisionRequestDTO,
    thread_id: str,
    request: Request,
    authorization: str | None = Header(default=None),
    x_dev_actor: str | None = Header(default=None),
    graph: Any = Depends(get_compiled_graph),
) -> APIResponse[ChatResponseDTO]:
    config = {"configurable": {"thread_id": thread_id}}
    state_snapshot = graph.get_state(config)

    if not state_snapshot or not state_snapshot.values:
        raise NotFoundError(
            message=f"No conversation thread found for id '{thread_id}'.",
            error_code="THREAD_NOT_FOUND",
        )

    current_state = state_snapshot.values
    pending = current_state.get("pending_approval")

    if not pending or not isinstance(pending, dict):
        raise ApprovalAlreadyProcessedError(
            message=f"No pending approval found on thread '{thread_id}'.",
            error_code="NO_PENDING_APPROVAL",
        )

    if pending.get("approval_id") != payload.approval_id:
        raise ValidationError(
            message=f"Approval ID mismatch. Expected '{pending.get('approval_id')}', got '{payload.approval_id}'.",
            error_code="APPROVAL_ID_MISMATCH",
        )

    if payload.decision == "REJECT":
        # Clear pending approval and record cancellation
        graph.update_state(
            config,
            {
                "pending_approval": None,
                "messages": [
                    AIMessage(
                        content=f"Operation cancelled: {payload.reason or 'User rejected the request.'}"
                    )
                ],
            },
        )
        return APIResponse(
            success=True,
            data=ChatResponseDTO(
                thread_id=thread_id,
                reply=f"Your request has been cancelled. {payload.reason or ''}".strip(),
                tools_called=[],
                pending_approval=None,
                status="completed",
            ),
        )

    # Decision is APPROVE:
    # 1. Update pending approval status to APPROVED
    updated_pending = dict(pending)
    updated_pending["status"] = ApprovalStatus.APPROVED
    graph.update_state(config, {"pending_approval": updated_pending})

    # 2. Resume graph execution with affirmative confirmation
    result = graph.invoke(
        {"messages": [HumanMessage(content="YES, please proceed.")]},
        config=config,
    )

    messages = result.get("messages", [])
    reply_text = "The approved operation has been completed."
    tools_called: list[str] = []

    for msg in messages:
        if isinstance(msg, AIMessage):
            clean_text = _extract_text_content(msg.content)
            if clean_text:
                reply_text = clean_text
            if msg.tool_calls:
                for tc in msg.tool_calls:
                    tools_called.append(tc.get("name", "unknown_tool"))

    return APIResponse(
        success=True,
        data=ChatResponseDTO(
            thread_id=thread_id,
            reply=reply_text,
            tools_called=tools_called,
            pending_approval=None,
            status="completed",
        ),
    )


@router.get(
    "/history/{thread_id}",
    response_model=APIResponse[ChatHistoryResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Retrieve conversation history",
    description="Retrieve the complete list of messages and state for a conversation thread.",
)
def get_chat_history(
    thread_id: str,
    graph: Any = Depends(get_compiled_graph),
) -> APIResponse[ChatHistoryResponseDTO]:
    config = {"configurable": {"thread_id": thread_id}}
    state_snapshot = graph.get_state(config)

    if not state_snapshot or not state_snapshot.values:
        raise NotFoundError(
            message=f"No conversation history found for thread '{thread_id}'.",
            error_code="THREAD_NOT_FOUND",
        )

    raw_messages = state_snapshot.values.get("messages", [])
    history_items: list[ChatMessageDTO] = []

    for msg in raw_messages:
        role_type = "user"
        tool_calls = None
        if isinstance(msg, AIMessage):
            role_type = "assistant"
            tool_calls = msg.tool_calls
        elif isinstance(msg, ToolMessage):
            role_type = "tool"
        elif isinstance(msg, HumanMessage):
            role_type = "user"
        else:
            role_type = "system"

        history_items.append(
            ChatMessageDTO(
                role=role_type,  # type: ignore[arg-type]
                content=_extract_text_content(msg.content),
                tool_calls=tool_calls,
            )
        )

    pending_raw = state_snapshot.values.get("pending_approval")
    pending_dto: PendingApprovalDTO | None = None
    if pending_raw and isinstance(pending_raw, dict):
        pending_dto = PendingApprovalDTO(
            approval_id=pending_raw.get("approval_id", ""),
            action_type=pending_raw.get("action_type", ""),
            tool_name=pending_raw.get("tool_name", ""),
            tool_input=pending_raw.get("tool_input", {}),
            category=str(pending_raw.get("category", "HIGH_IMPACT")),
            description=pending_raw.get("description", ""),
            status=pending_raw.get("status", ApprovalStatus.PENDING),
            requested_by=pending_raw.get("requested_by", "guest"),
            created_at=pending_raw.get("created_at", ""),
        )

    return APIResponse(
        success=True,
        data=ChatHistoryResponseDTO(
            thread_id=thread_id,
            messages=history_items,
            pending_approval=pending_dto,
        ),
    )
