"""
app/api/v1/router.py
────────────────────
Central API v1 router mounting all sub-module endpoint routers.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.endpoints import auth, chat, health, operations, reservations, rooms, voice

api_v1_router = APIRouter(prefix="/api/v1")

# Mount sub-routers
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(chat.router)
api_v1_router.include_router(rooms.router)
api_v1_router.include_router(reservations.router)
api_v1_router.include_router(operations.router)
api_v1_router.include_router(voice.router)
