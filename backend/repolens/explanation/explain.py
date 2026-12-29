"""Writes the chapters of the detailed explanation, one model call for each.

Every paragraph must cite lines that the model was shown, and may only use code names that it
was shown. Other paragraphs are dropped, because the reader could not check them.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field

from pydantic import BaseModel, Field

from repolens.architecture.compiler import clean
from repolens.explanation.topics import Topic
from repolens.llm.budget import Budget, BudgetExhausted
from repolens.llm.prompting import load_prompt, wrap_untrusted
from repolens.llm.router import AllModelsFailed, LlmRequest, LlmRouter
from repolens.parsing.graph import Edge
from repolens.review.groups import Excerpt
from repolens.summary.sources import ModelText, Source, SourceBook, has_only_real_names, name_files

MAX_LINKS = 40


class Paragraph(BaseModel):
    text: ModelText
    sources: list[Source] = Field(description="The lines this paragraph is based on")


class Section(BaseModel):
    heading: str
    paragraphs: list[Paragraph]


class Sections(BaseModel):
    # Not shown. A model that lists the facts first leaves out fewer of them.
    facts: list[str] = Field(description="What the reader must learn from this chapter, with the real values")
    in_short: Paragraph = Field(description="The answer in everyday words, without code names")
    sections: list[Section] = Field(min_length=1)


@dataclass
class Explanation:
    topics: list[dict] = field(default_factory=list)  # what the page shows
    missing: list[str] = field(default_factory=list)  # topics without a text
    dropped: int = 0  # paragraphs that could not be checked
    problem: str | None = None


def describe_links(excerpts: list[Excerpt], edges: list[Edge]) -> str:
    """Say how this part is linked to the other files, so the model need not guess who uses it."""
    inside = {excerpt.path for excerpt in excerpts}
    lines = {}
    for edge in edges:
        if (edge.src in inside) != (edge.dst in inside):
            words = {"import": "imports", "call": f"calls {edge.dst_symbol} in", "http": f"requests {edge.detail} from"}
            lines[f"{edge.src} {words[edge.kind]} {edge.dst}"] = edge.kind == "import"  # says least, so it comes last
    return "\n".join(sorted(lines, key=lambda line: lines[line])[:MAX_LINKS]) or "(none)"


def write_request(
    topic: Topic, excerpts: list[Excerpt], ids: dict[str, str], edges: list[Edge], about: str, others: list[str]
) -> LlmRequest:
    code = "\n\n".join(
        f"=== {ids[one.path]} {one.path}{' (main file)' if one.path in topic.paths else ''}"
        f"{'' if one.complete else ' (only the beginning)'} ===\n{one.text}"
        for one in excerpts
    )
    task = (
        f"About the project: {about or '(unknown)'}\nTitle of your chapter: {topic.name}\n"
        f"Question it must answer: {topic.question or 'What does this part do, and how?'}\n"
        f"Other chapters, which explain their own subject: {'; '.join(others) or '(none)'}"
    )
    # Without this list, the model describes the first files well and leaves out the rest.
    main = ", ".join(ids[one.path] for one in excerpts if one.path in topic.paths)
    prompt = load_prompt("explanation")
    user = (
        f"{wrap_untrusted(task)}\n\nLinks to other files:\n{wrap_untrusted(describe_links(excerpts, edges))}\n\n"
        f"The code:\n{wrap_untrusted(code)}\n\n"
        f"Now write the chapter. Use what matters from each of these files: {main}. Say what happens and what it is good "
        "for before you name any code."
    )
    return LlmRequest("explainer", prompt.version, prompt.text, user, schema=Sections, max_output_tokens=7000)


def check_chapter(
    raw: Sections, excerpts: list[Excerpt], ids: dict[str, str], shown: str
) -> tuple[dict | None, list[dict], int]:
    """Return the short answer and the sections with only what can be checked, and how many paragraphs were dropped."""
    shown_lines = {one.path: one.text.count("\n") + 1 for one in excerpts}
    book = SourceBook({ids[path]: path for path in shown_lines}, shown_lines)

    def check(paragraph: Paragraph) -> dict | None:
        places = [place for place in book.check(paragraph.sources) if place.start]
        if not places or not paragraph.text.strip() or not has_only_real_names(paragraph.text, shown):
            return None
        return {"text": name_files(paragraph.text, book.paths_by_id), "sources": [asdict(place) for place in places]}

    in_short = check(raw.in_short)
    sections, dropped = [], int(in_short is None)
    for section in raw.sections:
        kept = [good for paragraph in section.paragraphs if (good := check(paragraph))]
        dropped += len(section.paragraphs) - len(kept)
        if kept:
            sections.append({"heading": clean(section.heading, 80), "paragraphs": kept})
    return in_short, sections, dropped


def explain(
    router: LlmRouter,
    budget: Budget,
    topics: list[Topic],
    code: list[list[Excerpt]],
    ids: dict[str, str],
    edges: list[Edge],
    about: str = "",
) -> Explanation:
    result = Explanation()
    wanted = [(topic, excerpts) for topic, excerpts in zip(topics, code) if excerpts]

    def write(job: tuple[Topic, list[Excerpt]]) -> tuple[dict | None, list[dict], int, str | None]:
        topic, excerpts = job
        others = [other.name for other, _ in wanted if other is not topic]
        request = write_request(topic, excerpts, ids, edges, about, others)
        try:
            reply = router.ask(request, budget)
        except (AllModelsFailed, BudgetExhausted) as error:
            return None, [], 0, str(error)
        return *check_chapter(reply.data, excerpts, ids, request.user), None

    with ThreadPoolExecutor(max(1, len(wanted))) as pool:
        for (topic, excerpts), (in_short, sections, dropped, problem) in zip(wanted, pool.map(write, wanted)):
            result.dropped += dropped
            result.problem = result.problem or problem
            if sections:
                files = [excerpt.path for excerpt in excerpts]
                result.topics.append(
                    {"name": topic.name, "question": topic.question, "in_short": in_short, "files": files, "sections": sections}
                )
            else:
                result.missing.append(topic.name)
    return result
