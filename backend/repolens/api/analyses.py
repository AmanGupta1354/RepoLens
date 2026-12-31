"""Start an analysis, follow its progress and read its files."""

import asyncio
import hashlib
import json
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from repolens.accounts import limits
from repolens.accounts.accounts import Account
from repolens.api.accounts import limits_of, signed_in
from repolens.db import FINISHED, Database
from repolens.ingest import git_fetch
from repolens.ingest.git_fetch import IngestError
from repolens.ingest.github_url import InvalidRepoUrl, parse_github_url
from repolens.llm.prompting import prompt_files_hash
from repolens.pipeline.graph import STAGES
from repolens.report.pdf import write_pdf
from repolens.review.workspace import installed_tools
from repolens.settings import ROOT

router = APIRouter(prefix="/api/analyses", dependencies=[Depends(signed_in)])

PIPELINE_VERSION = "11"  # raise this when the analysis changes, so old results are not reused
POLL_SECONDS = 0.3
KEEP_ALIVE_SECONDS = 15


class NewAnalysis(BaseModel):
    url: str = Field(max_length=300)


class StartedAnalysis(BaseModel):
    id: str
    reused: bool


def config_hash() -> str:
    config = (ROOT / "config.yaml").read_bytes().replace(b"\r\n", b"\n")
    config = config.partition(b"\naccounts:")[0]  # the limits of the accounts change nothing in a result
    tools = ",".join(installed_tools())  # so installing a scanner leads to a new analysis
    return hashlib.sha256(f"{PIPELINE_VERSION} {tools} {prompt_files_hash()}".encode() + config).hexdigest()[:16]


def load_progress(db: Database, analysis_id: str) -> dict:
    progress = db.progress(analysis_id)
    if progress is None:
        raise HTTPException(404, "This analysis does not exist.")
    del progress["config_hash"]
    return progress


@router.post("", status_code=201)
async def start_analysis(
    body: NewAnalysis, request: Request, response: Response, account: Account = Depends(signed_in)
) -> StartedAnalysis:
    db: Database = request.app.state.db
    try:
        repo = parse_github_url(body.url)
        sha = await asyncio.to_thread(git_fetch.latest_commit, repo.clone_url)
    except InvalidRepoUrl as error:
        raise HTTPException(422, str(error)) from None
    except IngestError as error:
        raise HTTPException(400, str(error)) from None

    settings_hash = config_hash()
    existing = db.find_reusable(repo.owner, repo.name, sha, settings_hash)
    if existing:
        limits.add_report(db, account.id, existing, started=False)
        response.status_code = 200
        return StartedAnalysis(id=existing, reused=True)
    # Nothing waits between this check and the new row, so two clicks at once cannot both pass it.
    most = limits_of(request).analyses_per_day
    if limits.analyses_today(db, account.id) >= most:
        raise HTTPException(429, f"You have used your {most} new analyses for today. {limits.STARTS_AGAIN} Existing reports still open.")
    analysis_id = uuid.uuid4().hex
    db.create_analysis(analysis_id, repo.owner, repo.name, sha, settings_hash, STAGES)
    limits.add_report(db, account.id, analysis_id, started=True)
    request.app.state.jobs.start(analysis_id, repo.clone_url, sha)
    return StartedAnalysis(id=analysis_id, reused=False)


def load_results(db: Database, analysis_id: str) -> dict:
    def artifact(name: str) -> dict | None:
        content = db.artifact(analysis_id, name)
        return json.loads(content) if content else None

    return {
        **load_progress(db, analysis_id),
        "files": db.files(analysis_id),
        "summary": artifact("summary"),
        "architecture": artifact("architecture"),
        "explanation": artifact("explanation"),
        "review": artifact("review"),
        "usage": db.model_usage(analysis_id),
    }


@router.get("/{analysis_id}")
def get_analysis(analysis_id: str, request: Request) -> dict:
    return load_results(request.app.state.db, analysis_id)


@router.post("/{analysis_id}/cancel")
async def cancel_analysis(analysis_id: str, request: Request, account: Account = Depends(signed_in)) -> dict:
    """Stop an analysis. One that has just finished stays finished, so the answer says how it ended."""
    db: Database = request.app.state.db
    if load_progress(db, analysis_id)["status"] not in FINISHED:
        if not limits.has_started(db, account.id, analysis_id):
            raise HTTPException(403, "Only the person who started this analysis can cancel it.")
        request.app.state.jobs.cancel(analysis_id)
    return {"status": load_progress(db, analysis_id)["status"]}


@router.get("/{analysis_id}/report.pdf")
def download_report(analysis_id: str, request: Request) -> Response:
    analysis = load_results(request.app.state.db, analysis_id)
    if analysis["status"] not in ("complete", "partial"):
        raise HTTPException(409, "Only a finished analysis has a report.")
    name = f"{analysis['owner']}-{analysis['name']}-{analysis['commit_sha'][:7]}.pdf"
    return Response(
        write_pdf(analysis),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Content-Type-Options": "nosniff"},
    )


@router.get("/{analysis_id}/events")
async def follow_analysis(analysis_id: str, request: Request) -> StreamingResponse:
    """Send progress as server-sent events. Reading it from SQLite means a page reload loses nothing."""
    db: Database = request.app.state.db
    load_progress(db, analysis_id)  # answer 404 before the stream starts

    async def events() -> AsyncIterator[str]:
        previous, quiet = None, 0.0
        while True:
            progress = load_progress(db, analysis_id)
            if progress != previous:
                yield f"event: progress\ndata: {json.dumps(progress)}\n\n"
                previous, quiet = progress, 0.0
            if progress["status"] in FINISHED:
                return
            await asyncio.sleep(POLL_SECONDS)
            quiet += POLL_SECONDS
            if quiet >= KEEP_ALIVE_SECONDS:
                yield ": still working\n\n"
                quiet = 0.0

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.get("/{analysis_id}/files/{path:path}")
def get_file(analysis_id: str, path: str, request: Request) -> dict:
    """Read a file from the database. No path on this computer is ever opened."""
    db: Database = request.app.state.db
    file = db.file(analysis_id, path)
    if file is None:
        raise HTTPException(404, "This file is not part of the analysis.")
    return file
