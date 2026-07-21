"""
Application entrypoint.

Run with: `uvicorn app.main:app --host 0.0.0.0 --port 8000`
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import router as v1_router
from app.config import get_settings
from app.core.exceptions import (
    ArgusError,
    GuardrailViolation,
    InvalidStateTransition,
    InvestigationNotFoundError,
    LLMProviderError,
    ToolExecutionError,
)
from app.db.session import Base, engine
from app.observability.logging_config import configure_logging

# Import every ORM model module so `Base.metadata` is fully populated before
# `create_all` runs. In production, Alembic migrations are the source of
# truth (see `alembic.ini`); `create_all` here only fires in local/dev mode
# as a convenience so the free-tier demo deployment doesn't require a
# separate migration step.
from app.models import agent_trace, incident, investigation  # noqa: F401

settings = get_settings()
configure_logging(level="DEBUG" if not settings.is_production else "INFO")
logger = logging.getLogger("argus.main")


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        running_under_pytest = "PYTEST_CURRENT_TEST" in os.environ
        if not settings.is_production and not running_under_pytest:
            Base.metadata.create_all(bind=engine)
            logger.info("Startup: dev-mode schema ensured via create_all.")
        logger.info("Argus backend started.", extra={"environment": settings.environment})
        yield
        logger.info("Argus backend shutting down.")

    app = FastAPI(
        title=settings.app_name,
        description="Autonomous multi-agent incident response and root-cause analysis system.",
        version="0.2.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    _register_exception_handlers(app)
    app.include_router(v1_router, prefix=settings.api_v1_prefix)

    @app.get("/", tags=["root"])
    def root() -> dict:
        return {"service": settings.app_name, "status": "running", "docs": "/docs"}

    return app


def _register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(GuardrailViolation)
    async def guardrail_violation_handler(request: Request, exc: GuardrailViolation) -> JSONResponse:
        logger.warning("Guardrail violation surfaced at API layer.", extra={"path": str(request.url), "detail": str(exc)})
        return JSONResponse(
            status_code=409,
            content={"error": "guardrail_violation", "budget": exc.budget_name, "detail": str(exc)},
        )

    @app.exception_handler(InvalidStateTransition)
    async def invalid_state_handler(request: Request, exc: InvalidStateTransition) -> JSONResponse:
        return JSONResponse(status_code=409, content={"error": "invalid_state_transition", "detail": str(exc)})

    @app.exception_handler(InvestigationNotFoundError)
    async def not_found_handler(request: Request, exc: InvestigationNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"error": "not_found", "detail": str(exc)})

    @app.exception_handler(ToolExecutionError)
    async def tool_error_handler(request: Request, exc: ToolExecutionError) -> JSONResponse:
        return JSONResponse(status_code=502, content={"error": "tool_execution_error", "detail": str(exc)})

    @app.exception_handler(LLMProviderError)
    async def llm_error_handler(request: Request, exc: LLMProviderError) -> JSONResponse:
        logger.error("LLM provider error surfaced at API layer.", extra={"path": str(request.url), "detail": str(exc)})
        return JSONResponse(status_code=502, content={"error": "llm_provider_error", "detail": str(exc)})

    @app.exception_handler(ArgusError)
    async def generic_argus_error_handler(request: Request, exc: ArgusError) -> JSONResponse:
        logger.error("Unhandled ArgusError.", extra={"path": str(request.url), "detail": str(exc)})
        return JSONResponse(status_code=500, content={"error": "internal_error", "detail": str(exc)})


app = create_app()
