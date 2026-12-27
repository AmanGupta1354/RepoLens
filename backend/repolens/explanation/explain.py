"""Writes the detailed explanation, one model call for each topic.

Every paragraph must cite lines that the model was shown, and may only use code names that it
was shown. Other paragraphs are dropped, because the reader could not check them.
"""

import posixpath
import re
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
from repolens.summary.sources import Source, SourceBook

MAX_LINKS = 40
CODE_NAME = re.compile(r"`([^`\n]+)`")
WORD = re.compile(r"[^\W\d]\w{2,}")
FILE_ID = re.compile(r"`?\b(F\d+)\b`?")
SNAKE_CASE = re.compile(r"\w+_\w+")  # surely a code name, even without backticks


class Paragraph(BaseModel):
    text: str
    sources: list[Source] = Field(description="The lines this paragraph describes")


class Section(BaseModel):
    heading: str
    paragraphs: list[Paragraph]


class Sections(BaseModel):
    title: str = Field(description="What these files do together, in 2 to 4 plain words")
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


def write_request(topic: Topic, excerpts: list[Excerpt], ids: dict[str, str], edges: list[Edge]) -> LlmRequest:
    code = "\n\n".join(
        f"=== {ids[one.path]} {one.path}{' (main file)' if one.path in topic.paths else ''}"
        f"{'' if one.complete else ' (only the beginning)'} ===\n{one.text}"
        for one in excerpts
    )
    links = f"{topic.name}\n{describe_links(excerpts, edges)}"
    # Without this list, the model describes the first files well and leaves out the rest.
    main = ", ".join(ids[one.path] for one in excerpts if one.path in topic.paths)
    prompt = load_prompt("explanation")
    user = (
        f"Name of the part and its links to other files:\n{wrap_untrusted(links)}\n\n"
        f"Its code:\n{wrap_untrusted(code)}\n\n"
        f"Now explain this part in detail. Write at least one section about each of these files: {main}"
    )
    return LlmRequest("explainer", prompt.version, prompt.text, user, schema=Sections, max_output_tokens=6000)


def has_only_real_names(text: str, shown: str) -> bool:
    """Every code name must be somewhere in what the model was shown."""
    words = [word for name in CODE_NAME.findall(text) for word in WORD.findall(name)]
    shown = shown.lower()  # a name can start a sentence
    return all(word.lower() in shown for word in [*words, *SNAKE_CASE.findall(text)])


def check_sections(raw: Sections, excerpts: list[Excerpt], ids: dict[str, str], shown: str) -> tuple[list[dict], int]:
    """Return the sections with only the paragraphs that can be checked, and how many were dropped."""
    shown_lines = {one.path: one.text.count("\n") + 1 for one in excerpts}
    book = SourceBook({ids[path]: path for path in shown_lines}, shown_lines)
    names = {ids[path]: f"`{posixpath.basename(path)}`" for path in shown_lines}
    sections, dropped = [], 0
    for section in raw.sections:
        kept = []
        for paragraph in section.paragraphs:
            places = [place for place in book.check(paragraph.sources) if place.start]
            if places and paragraph.text.strip() and has_only_real_names(paragraph.text, shown):
                text = FILE_ID.sub(lambda found: names.get(found[1], found[0]), paragraph.text)  # no reader knows F3
                kept.append({"text": text.strip(), "sources": [asdict(place) for place in places]})
            else:
                dropped += 1
        if kept:
            sections.append({"heading": clean(section.heading, 80), "paragraphs": kept})
    return sections, dropped


def explain(
    router: LlmRouter,
    budget: Budget,
    topics: list[Topic],
    code: list[list[Excerpt]],
    ids: dict[str, str],
    edges: list[Edge],
) -> Explanation:
    result = Explanation()
    wanted = [(topic, excerpts) for topic, excerpts in zip(topics, code) if excerpts]

    def write(job: tuple[Topic, list[Excerpt]]) -> tuple[str, list[dict], int, str | None]:
        topic, excerpts = job
        request = write_request(topic, excerpts, ids, edges)
        try:
            reply = router.ask(request, budget)
        except (AllModelsFailed, BudgetExhausted) as error:
            return "", [], 0, str(error)
        return clean(reply.data.title), *check_sections(reply.data, excerpts, ids, request.user), None

    with ThreadPoolExecutor(max(1, len(wanted))) as pool:
        for (topic, excerpts), (title, sections, dropped, problem) in zip(wanted, pool.map(write, wanted)):
            result.dropped += dropped
            result.problem = result.problem or problem
            if sections:
                files = [excerpt.path for excerpt in excerpts]
                name = f"{topic.name}: {title}" if topic.is_half and title else topic.name
                result.topics.append({"name": name, "files": files, "sections": sections})
            else:
                result.missing.append(topic.name)
    return result
