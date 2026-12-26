"""Creates the FastAPI app."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

from repolens.api import analyses, health
from repolens.db import Database
from repolens.pipeline.jobs import JobRunner
from repolens.settings import ROOT


def create_app(database_path: Path = ROOT / "data" / "repolens.db") -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.db = Database(database_path)
        app.state.db.interrupt_unfinished()
        app.state.jobs = JobRunner(app.state.db)
        yield

    app = FastAPI(title="RepoLens", lifespan=lifespan)
    # RepoLens is for this computer only. This stops other websites reaching it through DNS tricks.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
    app.include_router(health.router)
    app.include_router(analyses.router)
    return app


app = create_app()
