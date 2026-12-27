"""Runs analyses in the background, one at a time, so they do not compete for the same free quota."""

import asyncio
import logging
from collections.abc import Callable

from repolens.db import Database
from repolens.ingest.git_fetch import IngestError
from repolens.llm.budget import Budget
from repolens.llm.router import LlmRouter
from repolens.pipeline.graph import build_pipeline
from repolens.search.vectors import VectorStore

log = logging.getLogger("repolens")


class JobRunner:
    def __init__(self, db: Database, router: LlmRouter, vectors: VectorStore, fetch: Callable | None = None):
        self.db, self.config = db, router.settings.config
        self.pipeline = build_pipeline(db, router, vectors, fetch)
        self.one_at_a_time = asyncio.Lock()
        self.tasks: set[asyncio.Task] = set()  # asyncio forgets tasks that nobody holds
        self.budgets: list[Budget] = []  # of the running analysis

    def start(self, analysis_id: str, url: str, sha: str) -> None:
        task = asyncio.create_task(self.run(analysis_id, url, sha))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def stop(self) -> None:
        """Let the server shut down. The next start marks these analyses as interrupted."""
        for task in self.tasks:
            task.cancel()
        for budget in self.budgets:
            budget.end_now()  # the worker thread cannot be cancelled, but it stops at its next model call

    async def run(self, analysis_id: str, url: str, sha: str) -> None:
        async with self.one_at_a_time:
            self.db.set_status(analysis_id, "running")
            # Created here, not when queued, because the time limit starts now.
            budget = Budget.for_analysis(self.config, analysis_id)
            embedding_budget = Budget.for_embeddings(self.config, analysis_id)
            self.budgets = [budget, embedding_budget]
            state = {
                "analysis_id": analysis_id, "url": url, "sha": sha,
                "budget": budget, "embedding_budget": embedding_budget,
            }  # fmt: skip
            try:
                # The stages are ordinary blocking code, so they run in a worker thread.
                await asyncio.to_thread(self.pipeline.invoke, state)
                stages = self.db.progress(analysis_id)["stages"]
                finished = all(stage["status"] == "done" for stage in stages)
                self.db.set_status(analysis_id, "complete" if finished else "partial")
            except IngestError as error:
                self.db.set_status(analysis_id, "failed", str(error))
            except Exception:
                log.exception("Analysis %s failed", analysis_id)
                self.db.set_status(analysis_id, "failed", "Something went wrong inside RepoLens. See the server log.")
