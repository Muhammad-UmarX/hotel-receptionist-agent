"""
app/api/dependencies.py
───────────────────────
FastAPI dependencies for database sessions, services, authentication,
role authorization, and the LangGraph receptionist workflow.
"""

from __future__ import annotations

from collections.abc import Generator

from fastapi import Depends
from langchain_core.language_models.chat_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from sqlalchemy.orm import Session

from app.agent.graph import create_receptionist_graph
from app.agent.models import get_chat_model
from app.agent.tools import HotelServices
from app.core.exceptions import AuthorizationError
from app.core.security import Actor, get_current_actor
from app.db.session import db_dependency

# Shared in-memory checkpointer across requests so conversation threads persist
_shared_checkpointer: BaseCheckpointSaver = MemorySaver()

# Optional model override (used in testing for deterministic fake responses)
_model_override: BaseChatModel | None = None


def set_model_override(model: BaseChatModel | None) -> None:
    """Set or reset an explicit chat model for all incoming agent requests."""
    global _model_override
    _model_override = model


def get_checkpointer() -> BaseCheckpointSaver:
    """Return the application-level checkpointer for agent thread persistence."""
    return _shared_checkpointer


def get_db_session() -> Generator[Session, None, None]:
    """Provide a scoped SQLAlchemy database session for the request."""
    yield from db_dependency()


def get_services(session: Session = Depends(get_db_session)) -> HotelServices:
    """Provide the domain services container bound to the active database session."""
    return HotelServices.from_session(session)


def get_actor(actor: Actor = Depends(get_current_actor)) -> Actor:
    """Extract authenticated actor identity (Guest, Receptionist, Manager)."""
    return actor


def require_staff(actor: Actor = Depends(get_current_actor)) -> Actor:
    """Require that the authenticated actor has staff privileges (Receptionist or Manager)."""
    if not actor.is_staff:
        raise AuthorizationError(
            message="This operation requires hotel staff or managerial privileges.",
            details={"required_role": "STAFF", "current_role": actor.role.value},
        )
    return actor


def require_manager(actor: Actor = Depends(get_current_actor)) -> Actor:
    """Require that the authenticated actor has Manager or System privileges."""
    if not actor.is_manager_or_above:
        raise AuthorizationError(
            message="This operation requires managerial privileges.",
            details={"required_role": "MANAGER", "current_role": actor.role.value},
        )
    return actor


def get_compiled_graph(
    services: HotelServices = Depends(get_services),
    checkpointer: BaseCheckpointSaver = Depends(get_checkpointer),
):
    """
    Compile and return the Hotel Receptionist LangGraph workflow bound to the current session.
    Uses the shared checkpointer to maintain thread continuity.
    """
    model = _model_override if _model_override is not None else get_chat_model()
    return create_receptionist_graph(
        model=model,
        services=services,
        checkpointer=checkpointer,
    )
