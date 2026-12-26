"""See the model router work with your real keys: python scripts/try_router.py

Asks one small question through several roles at the same time, then asks again to show
the cache. The log at the end shows every request, retry and fallback. Uses a little quota.
Choose roles with: python scripts/try_router.py chat reviewer
"""

import argparse
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from pydantic import BaseModel  # noqa: E402

from repolens.db import Database  # noqa: E402
from repolens.llm.budget import Budget  # noqa: E402
from repolens.llm.router import AllModelsFailed, LlmRequest, LlmRouter  # noqa: E402
from repolens.settings import ROOT, load_settings  # noqa: E402

CODE = "def average(numbers):\n    return sum(numbers) / len(numbers)"


class Note(BaseModel):
    purpose: str
    risky_input: str


def main() -> int:
    settings = load_settings()
    roles = [role for role in settings.config.roles if role != "embeddings"]
    parser = argparse.ArgumentParser(description="Try the model router with real models.")
    parser.add_argument("roles", nargs="*", help=f"any of: {', '.join(roles)}")
    chosen = parser.parse_args().roles or ["chat", "file_notes", "reviewer", "verifier"]
    if unknown := set(chosen) - set(roles):
        parser.error(f"unknown role: {', '.join(unknown)}")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    db = Database(ROOT / "data" / "repolens.db")
    router = LlmRouter(settings, db)
    run = f"try-{uuid.uuid4().hex}"
    budget = Budget(max_calls=20, analysis_id=run)

    def ask(role: str) -> str:
        started = time.monotonic()
        # The run id makes this a new question every time, so the first round is never cached.
        question = f"Run {run}. In at most 12 words each: what is this for, and which input breaks it?\n\n{CODE}"
        request = LlmRequest(role, "try-1", "You explain code briefly.", question, schema=Note, max_output_tokens=300)
        try:
            reply = router.ask(request, budget)
        except AllModelsFailed as failure:
            return f"  {role:<11} FAILED   {failure}"
        source = "cache" if reply.cached else reply.model
        seconds = time.monotonic() - started
        return f"  {role:<11} {source:<10} {seconds:6.1f}s  {reply.data.purpose} | breaks on: {reply.data.risky_input}"

    for title in ("FIRST TIME (all roles at once)", "SAME QUESTIONS AGAIN"):
        print(title, flush=True)
        with ThreadPoolExecutor(len(chosen)) as pool:
            for job in as_completed([pool.submit(ask, role) for role in chosen]):
                print(job.result(), flush=True)

    print("LOG")
    for row in db.llm_calls(run):
        tokens = f"{row['input_tokens']}+{row['output_tokens']}"
        print(f"  {row['role']:<11} {row['model']:<10} {row['status']:<9} {row['seconds']:6.1f}s {tokens:>9}  {row['reason']}")
    print(f"Requests sent: {budget.calls}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
