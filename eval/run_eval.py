"""Measure RepoLens on repositories with known bugs: python eval/run_eval.py

1. python eval/run_eval.py            analyse every repository that has no saved result yet (uses real quota)
2. Read the code of every finding, and fill in "judgement" and "why" in eval/expected/results/*.json
3. python eval/run_eval.py --score    write eval/RESULTS.md from the judged results (no models)

Name repositories to run only those. To measure one again, delete its result first.
"""

import argparse
import asyncio
import hashlib
import json
import sys
import time
import uuid
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from keys import EVAL, FIXTURES, RESULTS, Answer, Judged, Key, Result, check_key, load_keys, load_results, save_result  # noqa: E402
from scoring import NotJudged, is_near, is_right, write_results  # noqa: E402

from repolens.api.analyses import config_hash  # noqa: E402
from repolens.chat import chat  # noqa: E402
from repolens.db import Database  # noqa: E402
from repolens.ingest import file_filter, git_fetch  # noqa: E402
from repolens.ingest.git_fetch import SourceFile  # noqa: E402
from repolens.llm.budget import BudgetExhausted  # noqa: E402
from repolens.llm.limiter import RateLimiter  # noqa: E402
from repolens.llm.router import AllModelsFailed, LlmRouter  # noqa: E402
from repolens.pipeline.graph import STAGES  # noqa: E402
from repolens.pipeline.jobs import JobRunner  # noqa: E402
from repolens.search.retrieve import Retriever  # noqa: E402
from repolens.search.vectors import VectorStore  # noqa: E402
from repolens.settings import ROOT, load_settings  # noqa: E402

# A reader needs time too. Without a pause the free limits per minute would decide the result, not the chat.
SECONDS_BETWEEN_QUESTIONS = 20


def read_folder(folder: Path) -> list[SourceFile]:
    """Read a test repository the way a downloaded one is read, with the same rules for what to skip."""
    files = []
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        data = path.read_bytes()
        name = path.relative_to(folder).as_posix()
        reason = file_filter.skip_reason_by_path(name, len(data)) or file_filter.skip_reason_by_content(name, data)
        files.append(SourceFile(name, len(data), None if reason else file_filter.decode(data), reason))
    return files


def fingerprint(files: list[SourceFile]) -> str:
    """Stands in for the commit of a test repository, and shows later if its code was changed after a run."""
    content = json.dumps([(file.path, file.text) for file in files if file.text is not None])
    return hashlib.sha1(content.encode()).hexdigest()


class Evaluation:
    """Uses a new, empty database, so that no answer from an earlier run makes this one look faster or cheaper."""

    def __init__(self, settings, folder: Path, quota: Database, http_client=None, pause: float = SECONDS_BETWEEN_QUESTIONS):
        self.db = Database(folder / "repolens.db")
        self.router = LlmRouter(settings, self.db, http_client)
        # The daily limits belong to the keys, so count these requests together with those of the app.
        self.router.limiter = RateLimiter(settings.config, quota)
        vectors = VectorStore(folder / "chroma")
        self.retriever = Retriever(self.db, self.router, vectors)
        self.files: dict[str, list[SourceFile]] = {}
        self.jobs = JobRunner(self.db, self.router, vectors, lambda url, sha: self.files[url])
        self.pause = pause

    def run(self, key: Key) -> Result:
        started = time.monotonic()
        files = git_fetch.download(key.url, key.commit) if key.commit else read_folder(FIXTURES / key.name)
        download_seconds = time.monotonic() - started
        texts = {file.path: file.text for file in files if file.text is not None}
        check_key(key, texts)  # before any quota is used
        self.files[key.url] = files

        analysis_id, commit = uuid.uuid4().hex, key.commit or fingerprint(files)
        owner, name = key.url.split("/")[-2:]
        self.db.create_analysis(analysis_id, owner, name, commit, config_hash(), STAGES)
        started = time.monotonic()
        asyncio.run(self.jobs.run(analysis_id, key.url, commit))
        seconds = download_seconds + time.monotonic() - started

        progress = self.db.progress(analysis_id)
        code = [text for path, text in texts.items() if file_filter.language_of(path)]
        answers = self.ask(analysis_id, key)
        return Result(
            name=key.name, commit=commit, date=datetime.now().date().isoformat(), status=progress["status"],
            problems=[f"{s['name']}: {s['detail']}" for s in progress["stages"] if s["status"] != "done"],
            code_files=len(code), code_lines=sum(text.count("\n") for text in code),
            seconds=round(seconds, 1), **self.db.model_usage(analysis_id), models=self.models(analysis_id),
            findings=self.findings(analysis_id), answers=answers,
        )  # fmt: skip

    def ask(self, analysis_id: str, key: Key) -> list[Answer]:
        answers = []
        for number, question in enumerate(key.questions):
            time.sleep(self.pause if number else 0)
            try:
                reply = chat.ask(self.db, self.router, self.retriever, analysis_id, question.question)
            except (AllModelsFailed, BudgetExhausted) as error:
                reply = {"answered": False, "citations": [], "model": f"none: {error}"}
            cited = sorted({citation["path"] for citation in reply["citations"]})
            answers.append(
                Answer(question=question.question, answered=reply["answered"], cited=cited, model=reply["model"])
            )
        return answers

    def models(self, analysis_id: str) -> dict[str, dict[str, int]]:
        counts: dict[str, Counter] = defaultdict(Counter)
        for call in self.db.llm_calls(analysis_id):
            if call["status"] == "ok":
                counts[call["role"]][self.router.public_name(call["model"])] += 1
        return {role: dict(models) for role, models in sorted(counts.items())}

    def findings(self, analysis_id: str) -> list[Judged]:
        review = json.loads(self.db.artifact(analysis_id, "review") or '{"findings": []}')
        result = []
        for finding in review["findings"]:
            check = finding["check"] or {"verdict": "not checked", "reason": ""}
            result.append(
                Judged(
                    **{name: finding[name] for name in ("id", "label", "verified", "kind", "severity")},
                    **{name: finding[name] for name in ("path", "start", "end", "title", "explanation")},
                    found_by=[source["by"] for source in finding["sources"]],
                    second_model=f"{check['verdict']}: {check['reason']}",
                )
            )
        return result


def describe(key: Key, result: Result) -> str:
    """What a person needs to start judging."""
    lines = [f"{key.name}: {result.status}, {result.seconds:.0f} s, {result.calls} calls, {result.tokens:,} tokens"]
    lines += [f"  not finished: {problem}" for problem in result.problems]
    for finding in result.findings:
        near = [bug.id for bug in key.bugs if is_near(finding, bug)]
        place = f"{finding.path}:{finding.start}-{finding.end}"
        lines.append(f"  {finding.id:<4} {finding.label:<11} {place:<42} {finding.title}" + (f"  (near {', '.join(near)})" if near else ""))
    right = sum(is_right(question, answer) for question, answer in zip(key.questions, result.answers, strict=True))
    return "\n".join([*lines, f"  chat: {right} of {len(key.questions)} right"])


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # old Windows consoles
    keys = load_keys()
    parser = argparse.ArgumentParser(description="Measure RepoLens on repositories with known bugs.")
    parser.add_argument("names", nargs="*", help=f"any of: {', '.join(keys)}")
    parser.add_argument("--score", action="store_true", help="only write eval/RESULTS.md from the judged results")
    options = parser.parse_args()
    if unknown := set(options.names) - set(keys):
        parser.error(f"unknown repository: {', '.join(sorted(unknown))}")

    if options.score:
        try:
            page = write_results(keys, load_results(list(keys)))
        except (NotJudged, ValueError) as problem:
            print(problem)
            return 1
        (EVAL / "RESULTS.md").write_text(page, encoding="utf-8", newline="\n")
        print(page)
        return 0

    names = options.names or list(keys)
    if options.names and (done := load_results(names)):  # judging takes work, so never overwrite it
        parser.error(f"there is a result already. Delete it first: {', '.join(done)}")
    folder = ROOT / "data" / "eval" / datetime.now().strftime("%Y%m%d-%H%M%S")
    evaluation = Evaluation(load_settings(), folder, Database(ROOT / "data" / "repolens.db"))
    for name in names:
        if load_results([name]):
            print(f"{name}: has a result already")
            continue
        result = evaluation.run(keys[name])
        save_result(result)
        print(describe(keys[name], result), flush=True)
    print(f"\nNow judge the findings in {RESULTS.relative_to(ROOT).as_posix()}, then run: python eval/run_eval.py --score")
    return 0


if __name__ == "__main__":
    sys.exit(main())
