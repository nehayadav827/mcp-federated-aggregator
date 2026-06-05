"""api/app.py — FastAPI application factory."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path

from aggregator.core import AggregatorCore
from api.routes import registry, tools, workflows

log = logging.getLogger(__name__)


def create_app() -> FastAPI:
    core = AggregatorCore()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        log.info("Starting MCP Aggregator...")
        await core.startup()
        app.state.core = core
        yield
        log.info("Shutting down MCP Aggregator...")
        await core.shutdown()

    app = FastAPI(
        title="MCP Federated Aggregator",
        description=(
            "A federated aggregator that connects to 50+ MCP servers, "
            "resolves tool conflicts, and exposes a unified interface to LLMs."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Routers
    app.include_router(tools.router)
    app.include_router(registry.router)
    app.include_router(workflows.router)

    # Serve demo UI
    demo_dir = Path(__file__).parent.parent / "demo"
    if demo_dir.exists():
        app.mount("/static", StaticFiles(directory=str(demo_dir)), name="static")

        @app.get("/")
        async def serve_ui():
            return FileResponse(str(demo_dir / "index.html"))

    @app.get("/health")
    async def health():
        return {"status": "ok", "stats": core.get_stats()}

    return app
