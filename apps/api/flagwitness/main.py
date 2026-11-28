"""FastAPI application factory with same-origin guard, request IDs, and scrubbed errors."""

from __future__ import annotations

import uuid
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from flagwitness.config import Settings, load_settings
from flagwitness.integrations.flagsmith import FlagProvider, LiveFlagsmithProvider
from flagwitness.integrations.llm import GeminiPlanner
from flagwitness.persistence.database import RunRepository
from flagwitness.routes.api import AppContainer, router
from flagwitness.runner.executor import RestrictedFixtureRunner
from flagwitness.services.approvals import ApprovalService
from flagwitness.services.orchestrator import RunOrchestrator

ALLOWED_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def create_app(
    settings: Settings | None = None,
    provider: FlagProvider | None = None,
    planner: GeminiPlanner | None = None,
) -> FastAPI:
    cfg = settings or load_settings()
    repo = RunRepository(cfg.db_path)
    repo.reconcile_interrupted_on_startup()

    live_provider: FlagProvider = provider or LiveFlagsmithProvider(cfg)
    runner = RestrictedFixtureRunner(cfg.repo_root)
    orchestrator = RunOrchestrator(
        settings=cfg,
        repo=repo,
        provider=live_provider,
        planner=planner or GeminiPlanner(cfg),
        runner=runner,
    )
    approvals = ApprovalService(
        settings=cfg,
        repo=repo,
        provider=live_provider,
        runner=runner,
        scenarios=orchestrator.scenarios,
    )

    app = FastAPI(
        title="FlagWitness API",
        version="0.1.0",
        description="Evidence-driven AI feature flag change reviewer for Flagsmith.",
        docs_url="/docs",
        redoc_url=None,
    )
    app.state.container = AppContainer(
        settings=cfg,
        repo=repo,
        provider=live_provider,
        orchestrator=orchestrator,
        approvals=approvals,
    )

    @app.middleware("http")
    async def request_guard_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-Id") or f"req-{uuid.uuid4().hex[:10]}"
        request.state.request_id = request_id

        # Same-origin / loopback Origin guard for mutating requests (no wildcard CORS)
        origin = request.headers.get("origin")
        if origin and request.method not in ("GET", "HEAD", "OPTIONS"):
            parsed = urlparse(origin)
            if parsed.hostname not in ALLOWED_LOOPBACK_HOSTS:
                return JSONResponse(
                    status_code=403,
                    content={
                        "error": {
                            "code": "ORIGIN_FORBIDDEN",
                            "message": "Cross-origin mutating requests are forbidden.",
                            "request_id": request_id,
                        }
                    },
                )

        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        request_id = getattr(request.state, "request_id", f"req-{uuid.uuid4().hex[:10]}")
        if isinstance(exc.detail, dict):
            code = str(exc.detail.get("code", "HTTP_ERROR"))
            msg = cfg.redact(str(exc.detail.get("message", "Request failed.")))
        else:
            code = "HTTP_ERROR"
            msg = cfg.redact(str(exc.detail))
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": code, "message": msg, "request_id": request_id}},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", f"req-{uuid.uuid4().hex[:10]}")
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": cfg.redact(
                        f"Internal server error ({type(exc).__name__}). Inspect local logs with request ID."
                    ),
                    "request_id": request_id,
                }
            },
        )

    app.include_router(router)
    return app


def get_app() -> FastAPI:
    return create_app()
