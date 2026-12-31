"""Creates the FastAPI app."""

import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

from repolens.accounts.accounts import Attempts
from repolens.api import accounts, analyses, chat, health
from repolens.api.page import Page
from repolens.db import Database
from repolens.llm.router import LlmRouter
from repolens.pipeline.jobs import JobRunner
from repolens.search.retrieve import Retriever
from repolens.search.vectors import VectorStore
from repolens.settings import ROOT, Settings, get_settings


def create_app(
    database_path: Path = ROOT / "data" / "repolens.db",
    settings: Settings | None = None,
    http_client: httpx.Client | None = None,
) -> FastAPI:
    """Tests pass their own settings and a fake http_client. Normal runs use .env and the network."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        stopping = threading.Event()
        db = Database(database_path)
        db.interrupt_unfinished()
        vectors = VectorStore(database_path.parent / "chroma")
        # Waiting on the event instead of sleeping means a shutdown ends every wait at once.
        router = LlmRouter(settings or get_settings(), db, http_client, sleep=stopping.wait)
        app.state.db, app.state.router, app.state.attempts = db, router, Attempts()
        app.state.retriever = Retriever(db, router, vectors)
        app.state.jobs = JobRunner(db, router, vectors)
        yield
        app.state.jobs.stop()
        stopping.set()

    app = FastAPI(title="RepoLens", lifespan=lifespan)
    # RepoLens is for this computer only. This stops other websites reaching it through DNS tricks.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
    app.include_router(health.router)
    app.include_router(accounts.router)
    app.include_router(analyses.router)
    app.include_router(chat.router)
    return app


def create_app_with_page() -> FastAPI:
    """The backend and the built page on one port, for the Docker image."""
    app = create_app()
    app.mount("/", Page())  # last, so that it only gets what no route above wants
    return app


app = create_app()
