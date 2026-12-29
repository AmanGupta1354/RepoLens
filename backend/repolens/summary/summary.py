"""Writes the opening page of a report. Every statement must cite a real file, or it is dropped.

It takes two calls. The "story" says what the project is, which problem it solves and how it works. It is written
from the finished chapters of the explanation, because file names alone only show how a project is built. The
second call writes the technical facts: main parts, tools, setup and where to start reading.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict

from pydantic import BaseModel, Field

from repolens.llm.budget import Budget, BudgetExhausted
from repolens.llm.prompting import load_prompt, wrap_untrusted
from repolens.llm.router import AllModelsFailed, LlmRequest, LlmRouter
from repolens.summary.material import Material
from repolens.summary.sources import ModelText, Source, SourceBook, count_lines, find_path, has_only_real_names, name_files

STORY_PARTS = ("overview", "problem", "features", "flow", "ideas", "limits")
FACT_PARTS = ("stack", "setup", "modules")


class Statement(BaseModel):
    text: ModelText
    sources: list[Source]


class Named(BaseModel):
    name: str
    text: ModelText
    sources: list[Source]


class Story(BaseModel):
    overview: list[Statement] = Field(min_length=1)
    problem: list[Statement] = Field(min_length=1)
    problem_is_stated: bool
    features: list[Named] = Field(min_length=1)
    flow: list[Named] = Field(min_length=1)
    ideas: list[Named]
    limits: list[Statement]


class Step(BaseModel):
    file: str = Field(description="A file ID")
    reason: str


class Facts(BaseModel):
    modules: list[Named]
    stack: list[Statement]
    setup: list[Statement]
    reading_order: list[Step]


class SummaryRejected(Exception):
    pass


def describe_chapters(topics: list[dict], ids: dict[str, str]) -> str:
    """The checked explanation as text, with its sources, so that the opening page can cite the same lines."""

    def line(paragraph: dict) -> str:
        places = ", ".join(f"{ids[one['path']]}:{one['start']}-{one['end']}" for one in paragraph["sources"])
        return f"{paragraph['text']} [{places}]"

    parts = []
    for topic in topics:
        parts.append(f"# {topic['name']}")
        parts += [line(topic["in_short"])] if topic["in_short"] else []
        for section in topic["sections"]:
            parts += [f"## {section['heading']}", *map(line, section["paragraphs"])]
    return "\n".join(parts)


def write_summary(
    router: LlmRouter, budget: Budget, repo: str, repo_map: str, material: Material, topics: list[dict], texts: dict[str, str]
) -> tuple[dict, int, str | None]:
    """Return the checked summary, how many statements had no real source, and what went wrong with the second half."""
    chapters = wrap_untrusted(describe_chapters(topics, material.ids) or "(none)")
    index, documents = wrap_untrusted(repo_map), wrap_untrusted(material.documents or "(none)")
    story, facts = load_prompt("story"), load_prompt("summary")
    # The task comes after the data, so it is the last thing the model reads.
    requests = [
        LlmRequest(
            "story", story.version, story.text,
            f"Project: {repo}\n\n{material.as_data()}\n\nFinished chapters:\n{chapters}\n\nNow write the opening page.",
            schema=Story, max_output_tokens=8000,
        ),
        LlmRequest(
            "summary", facts.version, facts.text,
            f"Repository: {repo}\n\nFile index:\n{index}\n\nDocuments:\n{documents}\n\nNow write the technical overview.",
            schema=Facts, max_output_tokens=4000,
        ),
    ]  # fmt: skip
    paths_by_id = {file_id: path for path, file_id in material.ids.items()}
    book = SourceBook(paths_by_id, {path: count_lines(texts[path]) for path in material.ids})

    with ThreadPoolExecutor(2) as pool:
        first, second = [pool.submit(router.ask, request, budget) for request in requests]
        summary, dropped = check_story(first.result().data, book, requests[0].user)
        try:
            more, more_dropped = check_facts(second.result().data, book, requests[1].user)
        except (AllModelsFailed, BudgetExhausted) as error:
            return summary | dict.fromkeys((*FACT_PARTS, "reading_order"), []), dropped, str(error)
    return summary | more, dropped + more_dropped, None


def keep(items: list[Statement] | list[Named], book: SourceBook, shown: str) -> list[dict]:
    """Drop what has no real source or names code that the model was not shown."""
    kept = []
    for item in items:
        places = book.check(item.sources)
        if places and item.text.strip() and has_only_real_names(item.text, shown):
            text = name_files(item.text, book.paths_by_id)
            kept.append(item.model_dump() | {"text": text, "sources": [asdict(place) for place in places]})
    return kept


def check_story(raw: Story, book: SourceBook, shown: str) -> tuple[dict, int]:
    story = {part: keep(getattr(raw, part), book, shown) for part in STORY_PARTS}
    if not story["overview"]:
        raise SummaryRejected("The model's summary did not cite any real file, so it was not used.")
    dropped = sum(len(getattr(raw, part)) - len(story[part]) for part in STORY_PARTS)
    return story | {"problem_is_stated": raw.problem_is_stated}, dropped


def check_facts(raw: Facts, book: SourceBook, shown: str) -> tuple[dict, int]:
    facts = {part: keep(getattr(raw, part), book, shown) for part in FACT_PARTS}
    dropped = sum(len(getattr(raw, part)) - len(facts[part]) for part in FACT_PARTS)
    order = {}
    for step in raw.reading_order:
        path = find_path(step.file, book.paths_by_id)
        if path is None:
            dropped += 1
        else:
            order.setdefault(path, step.reason)
    return facts | {"reading_order": [{"path": path, "reason": reason} for path, reason in order.items()]}, dropped
