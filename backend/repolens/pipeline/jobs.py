"""Runs analyses in the background, one at a time, so they do not compete for the same free quota."""

import asyncio
import logging

from repolens.db import Database
from repolens.ingest.git_fetch import IngestError
from repolens.pipeline.graph import build_pipeline

log = logging.getLogger("repolens")


class JobRunner:
    def __init__(self, db: Database):
        self.db = db
        self.pipeline = build_pipeline(db)
        self.one_at_a_time = asyncio.Lock()
        self.tasks: set[asyncio.Task] = set()  # asyncio forgets tasks that nobody holds

    def start(self, analysis_id: str, url: str, sha: str) -> None:
        task = asyncio.create_task(self.run(analysis_id, url, sha))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def run(self, analysis_id: str, url: str, sha: str) -> None:
        async with self.one_at_a_time:
            self.db.set_status(analysis_id, "running")
            try:
                # The stages are ordinary blocking code, so they run in a worker thread.
                await asyncio.to_thread(self.pipeline.invoke, {"analysis_id": analysis_id, "url": url, "sha": sha})
                self.db.set_status(analysis_id, "complete")
            except IngestError as error:
                self.db.set_status(analysis_id, "failed", str(error))
            except Exception:
                log.exception("Analysis %s failed", analysis_id)
                self.db.set_status(analysis_id, "failed", "Something went wrong inside RepoLens. See the server log.")
