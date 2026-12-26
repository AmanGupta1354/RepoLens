"""Asks a fast model for one sentence about each important file."""

from concurrent.futures import ThreadPoolExecutor

from pydantic import BaseModel, Field

from repolens.llm.budget import Budget, BudgetExhausted
from repolens.llm.prompting import load_prompt, wrap_untrusted
from repolens.llm.router import AllModelsFailed, LlmRequest, LlmRouter
from repolens.summary.sources import find_path
from repolens.tokens import estimate_tokens

MAX_CALLS = 6
TOKENS_PER_CALL = 10_000
TOKENS_PER_FILE = 1500


class FileNote(BaseModel):
    file: str = Field(description="The file ID you were given, such as F12, not the path")
    note: str


class FileNotes(BaseModel):
    notes: list[FileNote]


def pack_files(paths: list[str], texts: dict[str, str]) -> list[list[tuple[str, str]]]:
    """Fill up to MAX_CALLS batches in order of importance. Files that do not fit get no note."""
    batches: list[list[tuple[str, str]]] = [[]]
    used = 0
    for path in paths:
        excerpt = texts[path][: TOKENS_PER_FILE * 4]
        if not excerpt.strip():
            continue
        cost = estimate_tokens(excerpt) + 20
        if used + cost > TOKENS_PER_CALL:
            if len(batches) == MAX_CALLS:
                break
            batches.append([])
            used = 0
        batches[-1].append((path, excerpt))
        used += cost
    return [batch for batch in batches if batch]


def write_notes(
    router: LlmRouter, budget: Budget, ids: dict[str, str], texts: dict[str, str]
) -> tuple[dict[str, str], str | None]:
    """Return {path: note}, and a problem if some calls failed. ids must be in order of importance."""
    prompt = load_prompt("file_notes")
    batches = pack_files(list(ids), texts)

    def ask(batch: list[tuple[str, str]]) -> dict[str, str]:
        files = "\n\n".join(f"=== {ids[path]} {path} ===\n{excerpt}" for path, excerpt in batch)
        # The task comes after the data, so a sentence inside a file is not the last thing the model reads.
        user = f"{wrap_untrusted(files)}\n\nNow write one note for each of these: {', '.join(ids[p] for p, _ in batch)}"
        request = LlmRequest("file_notes", prompt.version, prompt.text, user, schema=FileNotes, max_output_tokens=3000)
        asked = {ids[path]: path for path, _ in batch}
        found = [(find_path(n.file, asked), n.note) for n in router.ask(request, budget).data.notes]
        return {path: " ".join(note.split())[:300] for path, note in found if path}

    notes, problem = {}, None
    with ThreadPoolExecutor(MAX_CALLS) as pool:
        for job in [pool.submit(ask, batch) for batch in batches]:
            try:
                notes |= job.result()
            except (AllModelsFailed, BudgetExhausted) as error:
                problem = str(error)
    if batches and not notes and problem is None:
        problem = "The model's notes did not match any file."
    return notes, problem
