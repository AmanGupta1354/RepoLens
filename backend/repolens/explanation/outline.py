"""Plans the chapters of the explanation by what the project does, and not by its folders.

A reader wants to know what the project is for and how that works. The model therefore reads the project's own
words first, and says which files hold the answer to each question. Our code then gives it the code of those files.
"""

from pydantic import BaseModel, Field

from repolens.architecture.compiler import clean
from repolens.explanation.topics import MAX_TOPICS, Topic
from repolens.llm.budget import Budget
from repolens.llm.prompting import load_prompt, wrap_untrusted
from repolens.llm.router import LlmRequest, LlmRouter
from repolens.summary.material import Material
from repolens.summary.sources import find_path

MAX_FILES = 10  # of one chapter


class Chapter(BaseModel):
    title: str
    question: str = Field(description="The question that this chapter answers for the reader")
    files: list[str] = Field(description="File IDs such as F3, the most important first")


class Outline(BaseModel):
    about: str = Field(description="What the project is, who uses it and what they get from it")
    # Not shown. Writing these two lists first is what makes the model plan by purpose and not by folder.
    uses: list[str] = Field(description="What people do with the project, in the order in which they do it")
    methods: list[str] = Field(description="The calculations, models, rules and checks that make it work")
    chapters: list[Chapter] = Field(min_length=1)


def plan_chapters(
    router: LlmRouter, budget: Budget, repo: str, repo_map: str, material: Material, ids: dict[str, str]
) -> tuple[str, list[Topic]]:
    """Return what the project is about, and the chapters. A chapter without a real code file is left out."""
    prompt = load_prompt("outline")
    user = (
        f"Project: {repo}\n\n{material.as_data()}\n\nIndex of its code files:\n{wrap_untrusted(repo_map)}\n\n"
        "Now plan the chapters of the guide to this project."
    )
    request = LlmRequest("outline", prompt.version, prompt.text, user, schema=Outline, max_output_tokens=2500)
    outline: Outline = router.ask(request, budget).data

    paths_by_id = {file_id: path for path, file_id in ids.items()}
    topics = []
    for chapter in outline.chapters[:MAX_TOPICS]:
        paths = dict.fromkeys(path for name in chapter.files if (path := find_path(name, paths_by_id)))
        if paths and clean(chapter.title):
            topics.append(Topic(clean(chapter.title, 80), tuple(paths)[:MAX_FILES], clean(chapter.question, 200)))
    return " ".join(outline.about.split()), topics
