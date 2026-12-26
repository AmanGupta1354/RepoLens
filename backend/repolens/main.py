"""Creates the FastAPI app."""

from fastapi import FastAPI

from repolens.api import health

app = FastAPI(title="RepoLens")
app.include_router(health.router)
