"""The HTTP API and the page of a snippet."""

import asyncio
import contextlib
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, StringConstraints

from snippets import store
from snippets.page import write_page

HOUR = 60 * 60
LIFETIMES = {"day": 24 * HOUR, "week": 7 * 24 * HOUR, "month": 30 * 24 * HOUR}
NO_SCRIPTS = {"Content-Security-Policy": "default-src 'none'", "X-Content-Type-Options": "nosniff"}


class NewSnippet(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    text: Annotated[str, StringConstraints(min_length=1, max_length=100_000)]
    lifetime: Literal["day", "week", "month"] = "week"


def clean_up() -> None:
    with store.connect() as connection:
        store.delete_expired(connection, time.time())


async def clean_up_every_hour() -> None:
    while True:
        await asyncio.to_thread(clean_up)
        await asyncio.sleep(HOUR)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    store.create_tables()
    task = asyncio.create_task(clean_up_every_hour())
    yield
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


app = FastAPI(title="Snippets", lifespan=lifespan)


@app.post("/api/snippets", status_code=201)
def add(new: NewSnippet) -> dict:
    """The key is shown only once. Whoever has it can delete the snippet."""
    with store.connect() as connection:
        snippet_id, key = store.add(connection, new.title, new.text, time.time(), LIFETIMES[new.lifetime])
    return {"id": snippet_id, "path": f"/{snippet_id}", "key": key}


@app.get("/{snippet_id}", response_class=HTMLResponse)
def show(snippet_id: str) -> HTMLResponse:
    with store.connect() as connection:
        snippet = store.get(connection, snippet_id, time.time())
    if snippet is None:
        raise HTTPException(404, "This snippet does not exist, or its time is over.")
    return HTMLResponse(write_page(snippet), headers=NO_SCRIPTS)


@app.delete("/api/snippets/{snippet_id}", status_code=204)
def delete(snippet_id: str, key: Annotated[str, Header(alias="X-Snippet-Key")]) -> None:
    with store.connect() as connection:
        deleted = store.delete(connection, snippet_id, key)
    if not deleted:
        raise HTTPException(404, "This snippet does not exist, or the key is wrong.")
