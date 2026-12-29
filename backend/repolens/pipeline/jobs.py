"""Runs analyses in the background, one at a time, so they do not compete for the same free quota."""

import asyncio
import logging
from collections.abc import Callable

from repolens.db import Database
from repolens.ingest.git_fetch import IngestError
from repolens.llm.budget import Budget
from repolens.llm.router import LlmRouter
from repolens.pipeline.graph import Cancelled, build_pipeline
from repolens.search.vectors import VectorStore

log = logging.getLogger("repolens")

CANCELLED = "You cancelled this analysis."


class JobRunner:
    def __init__(self, db: Database, router: LlmRouter, vectors: VectorStore, fetch: Callable | None = None):
        self.db, self.config = db, router.settings.config
        self.pipeline = build_pipeline(db, router, vectors, fetch)
        self.one_at_a_time = asyncio.Lock()
        self.tasks: dict[str, asyncio.Task] = {}  # by analysis; asyncio forgets tasks that nobody holds
        self.running: str | None = None  # the analysis whose turn it is
        self.budgets: list[Budget] = []  # of the running analysis

    def start(self, analysis_id: str, url: str, sha: str) -> None:
        task = asyncio.create_task(self.run(analysis_id, url, sha))
        self.tasks[analysis_id] = task
        task.add_done_callback(lambda _: self.tasks.pop(analysis_id))

    def cancel(self, analysis_id: str) -> None:
        """Stop one analysis that has not finished. The caller checks that."""
        if analysis_id == self.running:
            self.end_calls()
        elif analysis_id in self.tasks:
            self.tasks[analysis_id].cancel()  # it is still waiting for its turn
        self.db.set_status(analysis_id, "cancelled", CANCELLED)

    def stop(self) -> None:
        """Let the server shut down. The next start marks these analyses as interrupted."""
        for task in self.tasks.values():
            task.cancel()
        self.end_calls()

    def end_calls(self) -> None:
        """A worker thread cannot be cancelled, but it stops at its next model call or stage."""
        for budget in self.budgets:
            budget.end_now()

    async def run(self, analysis_id: str, url: str, sha: str) -> None:
        async with self.one_at_a_time:
            self.running = analysis_id
            self.db.set_status(analysis_id, "running")
            # Created here, not when queued, because the time limit starts now.
            budget = Budget.for_analysis(self.config, analysis_id)
            embedding_budget = Budget.for_embeddings(self.config, analysis_id)
            self.budgets = [budget, embedding_budget]
            state = {
                "analysis_id": analysis_id, "url": url, "sha": sha,
                "budget": budget, "embedding_budget": embedding_budget,
            }  # fmt: skip
            status, error = await self.run_stages(state)
            if budget.ended:  # whatever it ended with, the reader was already told that it is cancelled
                status, error = "cancelled", CANCELLED
            self.db.set_status(analysis_id, status, error)
            self.running = None

    async def run_stages(self, state: dict) -> tuple[str, str | None]:
        """Returns how the analysis ended, and why if it failed."""
        analysis_id = state["analysis_id"]
        try:
            # The stages are ordinary blocking code, so they run in a worker thread.
            await asyncio.to_thread(self.pipeline.invoke, state)
        except Cancelled:
            return "cancelled", CANCELLED
        except IngestError as error:
            return "failed", str(error)
        except Exception:
            log.exception("Analysis %s failed", analysis_id)
            return "failed", "Something went wrong inside RepoLens. See the server log."
        stages = self.db.progress(analysis_id)["stages"]
        return ("complete" if all(stage["status"] == "done" for stage in stages) else "partial"), None
