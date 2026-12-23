"""
app/main.py
───────────
FastAPI Application Entry Point for Hotel Receptionist AI Agent.
Initializes middleware, centralized error handlers, CORS, lifespan hooks,
and mounts versioned API routers.
"""

from __future__ import annotations

import os
import time
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api.errors import register_exception_handlers
from app.api.v1.endpoints.health import liveness, readiness
from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.logging import correlation_id_var, get_logger, setup_logging
from app.db.engine import get_engine

logger = get_logger("main")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application lifespan context manager:
    - Runs pre-flight configuration and security assertions.
    - Verifies database connectivity.
    - Disposes of connection pools cleanly on shutdown.
    """
    settings = get_settings()
    setup_logging(
        level=settings.log_level,
        log_file=settings.log_file,
        max_bytes=settings.log_max_bytes,
        backup_count=settings.log_backup_count,
    )
    logger.info("Starting %s in [%s] mode...", settings.app_name, settings.app_env)

    # Security assertion: block dev auth in production
    if settings.is_production and settings.dev_auth_enabled:
        logger.critical("FATAL: dev_auth_enabled is TRUE in production environment!")
        raise RuntimeError("dev_auth_enabled must be false in production.")

    # Validate database connectivity on startup
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        logger.info("Database connectivity verified successfully.")
    except Exception as exc:
        logger.warning("Database connection check failed on startup: %s", exc)

    yield

    logger.info("Shutting down %s...", settings.app_name)
    try:
        get_engine().dispose()
        logger.info("Database connection pool disposed.")
    except Exception as exc:
        logger.warning("Error disposing database pool: %s", exc)


def create_app() -> FastAPI:
    """Application factory for the Hotel Receptionist FastAPI backend."""
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        description=(
            "Production-ready Hotel Receptionist AI Agent backend using LangGraph, "
            "FastAPI, MySQL, and LangChain."
        ),
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # 1. Correlation ID & Performance Timing Middleware
    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next) -> Response:
        # Correlation ID
        req_id = request.headers.get("X-Request-ID") or f"req-{uuid.uuid4().hex[:12]}"
        request.state.correlation_id = req_id
        correlation_id_var.set(req_id)

        start_time = time.perf_counter()
        response: Response = await call_next(request)
        process_time = time.perf_counter() - start_time

        response.headers["X-Request-ID"] = req_id
        response.headers["X-Process-Time"] = f"{process_time:.4f}s"
        if request.url.path.startswith("/pms"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"
        return response

    # 2. CORS Middleware
    origins = settings.cors_origins if settings.cors_origins else ["*"]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins if isinstance(origins, list) else [origins],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 3. Centralized Exception Handlers
    register_exception_handlers(app)

    # 4. Root & Health Endpoints
    @app.get("/", tags=["General"], summary="Root service info")
    def root() -> dict[str, str]:
        return {
            "app": settings.app_name,
            "version": "0.1.0",
            "status": "online",
            "docs": "/docs",
            "pms": "/pms/",
        }

    @app.get("/dashboard", include_in_schema=False)
    def dashboard_redirect() -> RedirectResponse:
        return RedirectResponse(url="/pms/")

    # Mount root-level health probes for container orchestrators
    app.add_api_route("/health", liveness, methods=["GET"], tags=["Health"])
    app.add_api_route("/health/ready", readiness, methods=["GET"], tags=["Health"])

    # 5. Versioned API Routers
    app.include_router(api_v1_router)

    # 6. Decoupled Static Frontend (Hotel PMS UI)
    frontend_dir = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend"
    )
    if os.path.exists(frontend_dir):
        app.mount("/pms", StaticFiles(directory=frontend_dir, html=True), name="pms")

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
