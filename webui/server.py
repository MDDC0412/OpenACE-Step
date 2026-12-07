"""Bridge application factory and entrypoint.

Run with ``python -m webui.server`` (or ``uvicorn webui.server:app``). The
service listens on ``STUDIO_PORT`` (default 8187) and talks to the upstream
ACE-Step API on ``ACESTEP_API_BASE`` (default http://127.0.0.1:8001).
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import AsyncIterator

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from webui import store
from webui.client import AceStepClient
from webui.config import get_settings
from webui.jobs import JobManager
from webui.routes import router
from webui.routes_audio import router as audio_router
from webui.routes_cover import router as cover_router
from webui.routes_events import router as events_router
from webui.routes_llm import router as llm_router
from webui.routes_settings import router as settings_router
from webui.routes_upload import router as upload_router

DEV_ORIGINS = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Prepare database, backend client and job manager for the app lifetime."""
    settings = get_settings()
    store.init_db(settings.db_path)
    app.state.settings = settings
    client = AceStepClient(settings)
    app.state.client = client
    app.state.jobs = JobManager(settings, client)
    try:
        yield
    finally:
        try:
            await app.state.jobs.shutdown()
        finally:
            await client.aclose()


def create_app() -> FastAPI:
    """Create the FastAPI application with routes and dev-friendly CORS."""
    app = FastAPI(title="ACE-Step Studio Bridge", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=DEV_ORIGINS,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router)
    app.include_router(audio_router)
    app.include_router(events_router)
    app.include_router(llm_router)
    app.include_router(settings_router)
    app.include_router(cover_router)
    app.include_router(upload_router)
    return app


app = create_app()


def main() -> None:
    """Start the bridge with uvicorn using settings from the environment."""
    logging.basicConfig(
        level=os.getenv("STUDIO_LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    settings = get_settings()
    uvicorn.run(app, host=settings.host, port=settings.port, reload=False)


if __name__ == "__main__":
    main()
