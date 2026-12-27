"""Writes the overview of a repository. Every statement must cite a real file, or it is dropped."""

import posixpath
import re
from dataclasses import asdict

from pydantic import BaseModel, Field

from repolens.llm.budget import Budget
from repolens.llm.prompting import load_prompt, wrap_untrusted
from repolens.llm.router import LlmRequest, LlmRouter
from repolens.summary.sources import Source, SourceBook, count_lines, find_path

MAX_DOCUMENTS = 10
README_CHARS = 8000
MANIFEST_CHARS = 2000
MANIFESTS = re.compile(
    r"(package\.json|requirements[\w-]*\.txt|pyproject\.toml|setup\.py|pipfile|dockerfile|docker-compose\.ya?ml"
    r"|compose\.ya?ml|makefile|go\.mod|cargo\.toml|pom\.xml|build\.gradle|gemfile|composer\.json|\.env\.example)",
    re.IGNORECASE,
)


class Sentence(BaseModel):
    text: str
    sources: list[Source]


class Module(BaseModel):
    name: str
    text: str = Field(description="What this part does, in one or two sentences")
    sources: list[Source]


class Step(BaseModel):
    file: str = Field(description="A file ID")
    reason: str


class Summary(BaseModel):
    overview: list[Sentence] = Field(min_length=3, max_length=10)
    stack: list[Sentence]
    setup: list[Sentence]
    modules: list[Module]
    reading_order: list[Step]


class SummaryRejected(Exception):
    pass


def pick_documents(texts: dict[str, str]) -> list[str]:
    """The README first, then files that say how the project is built. Files near the top win."""

    def is_readme(path: str) -> bool:
        return posixpath.basename(path).lower().startswith("readme")

    wanted = [path for path in texts if is_readme(path) or MANIFESTS.fullmatch(posixpath.basename(path))]
    return sorted(wanted, key=lambda path: (path.count("/"), not is_readme(path), path))[:MAX_DOCUMENTS]


def write_summary(
    router: LlmRouter, budget: Budget, repo: str, repo_map: str, ids: dict[str, str], texts: dict[str, str]
) -> tuple[dict, int]:
    """Return the checked summary, and how many statements were dropped for lack of a real source."""
    document_ids = {path: f"D{i}" for i, path in enumerate(pick_documents(texts), start=1)}
    documents = []
    for path, file_id in document_ids.items():
        limit = README_CHARS if posixpath.basename(path).lower().startswith("readme") else MANIFEST_CHARS
        lines = texts[path][:limit].removesuffix("\n").split("\n")
        body = "\n".join(f"{n}| {line}" for n, line in enumerate(lines, start=1))
        documents.append(f"=== {file_id} {path} ===\n{body}")

    prompt = load_prompt("summary")
    user = f"Repository: {repo}\n\nFile index:\n{wrap_untrusted(repo_map)}\n\nDocuments:\n" + wrap_untrusted(
        "\n\n".join(documents) or "(none)"
    )
    user += "\n\nNow write the overview of this repository."  # after the data, so it is the last thing the model reads
    request = LlmRequest("summary", prompt.version, prompt.text, user, schema=Summary, max_output_tokens=4000)
    raw: Summary = router.ask(request, budget).data

    paths_by_id = {file_id: path for path, file_id in (ids | document_ids).items()}
    line_counts = {path: count_lines(texts[path]) for path in paths_by_id.values()}
    return check_summary(raw, SourceBook(paths_by_id, line_counts))


def check_summary(raw: Summary, book: SourceBook) -> tuple[dict, int]:
    dropped = 0

    def keep(items: list[Sentence] | list[Module]) -> list[dict]:
        nonlocal dropped
        kept = []
        for item in items:
            places = book.check(item.sources)
            if places and item.text.strip():
                kept.append(item.model_dump() | {"sources": [asdict(place) for place in places]})
            else:
                dropped += 1
        return kept

    result = {name: keep(getattr(raw, name)) for name in ("overview", "stack", "setup", "modules")}
    result["reading_order"], seen = [], set()
    for step in raw.reading_order:
        path = find_path(step.file, book.paths_by_id)
        if path is None:
            dropped += 1
        elif path not in seen:
            seen.add(path)
            result["reading_order"].append({"path": path, "reason": step.reason})
    if not result["overview"]:
        raise SummaryRejected("The model's summary did not cite any real file, so it was not used.")
    return result, dropped
