from __future__ import annotations

import os
import time
from collections import deque
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.runs import create_runs_router
from orchestrator.logging_config import setup_logging, get_logger

logger = get_logger("api")


class RateLimitMiddleware:
    """Simple sliding-window rate limiter per client IP."""

    def __init__(self, app, max_requests: int = 60, window_seconds: int = 60):
        self.app = app
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._clients: dict[str, deque] = {}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        client_ip = scope.get("client", ("unknown", 0))[0]
        now = time.time()
        window = self._clients.setdefault(client_ip, deque())

        # Evict old timestamps
        while window and window[0] < now - self.window_seconds:
            window.popleft()

        if len(window) >= self.max_requests:
            response = JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Try again later."},
            )
            await response(scope, receive, send)
            return

        window.append(now)
        await self.app(scope, receive, send)


def create_app(
    db_path: str | Path | None = None,
    use_background_tasks: bool = True,
    allowed_origins: list[str] | None = None,
    rate_limit_rpm: int = 60,
    live_llm: bool | None = None,
    state_store_backend: str | None = None,
    stats_db_path: str | Path | None = None,
) -> FastAPI:
    setup_logging()

    app = FastAPI(
        title="Strategy Simulator API",
        version="1.0.0",
        description="NFL fourth-down strategy decision engine",
    )

    origins = allowed_origins or ["http://localhost:3000", "http://localhost:4200", "http://localhost:8000"]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.add_middleware(RateLimitMiddleware, max_requests=rate_limit_rpm, window_seconds=60)

    app.include_router(create_runs_router(
        db_path=db_path or os.getenv("RUNS_DB_PATH", ":memory:"),
        use_background_tasks=use_background_tasks,
        live_llm=live_llm,
        state_store_backend=state_store_backend or os.getenv("STATE_STORE_BACKEND"),
        stats_db_path=stats_db_path or os.getenv("STATS_DB_PATH", "data/situational_stats.duckdb"),
    ))

    @app.get("/health")
    async def health_check():
        return {"status": "healthy", "version": "1.0.0"}

    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        logger.error("Unhandled exception on %s %s: %s", request.method, request.url.path, exc)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    return app


app = create_app(
    db_path=os.getenv("RUNS_DB_PATH", ":memory:"),
    state_store_backend=os.getenv("STATE_STORE_BACKEND"),
)

