"""Makes text safe to put into a Markdown file.

Models that have read a stranger's code wrote most of the report. Their text may not add links,
images, HTML or headings, so everything that means something to Markdown is escaped.
"""

import posixpath
import re
from urllib.parse import quote

from repolens.architecture.compiler import clean

WORD = re.compile(r"`[^`]+`|[^\s`]+|`")
# GitHub makes links, mentions and formulas of such words, even of escaped ones, but never inside code.
ONLY_AS_CODE = ("://", "www.", "@", "$")
NAME = re.compile(r"[^\W_]_\w")  # inside names_like_this
SPECIAL = re.compile(r"[\\`*_\[\]~|]")
FIRST = re.compile(r"^(\d*)([-+=>#.)])")  # would start a list, a quote or a heading
PAGES = (".md", ".markdown", ".rst", ".adoc", ".ipynb")  # GitHub shows these as pages, which have no line numbers


def one_line(text: str) -> str:
    return clean(text, len(text) + 1)


def longest_run(text: str) -> int:
    return max((len(run) for run in re.findall("`+", text)), default=0)


def code(text: str) -> str:
    """Show text as code. The marks around it are longer than any inside, so the text cannot end it early."""
    text = one_line(text)
    marks = "`" * (longest_run(text) + 1)
    space = " " if text[:1] == "`" or text[-1:] == "`" else ""
    return f"{marks}{space}{text}{space}{marks}" if text else ""


def code_block(text: str, language: str = "") -> str:
    fence = "`" * max(3, longest_run(text) + 1)
    return f"{fence}{language}\n{text}\n{fence}"


def escape(text: str) -> str:
    text = SPECIAL.sub(r"\\\g<0>", text)
    return text.replace("&", "&amp;").replace("<", "&lt;")


def code_word(word: str) -> str:
    """Show one word as code, but not the brackets and commas around it."""
    name = word.lstrip("([\"'").rstrip(")]\"'.,;:!?")
    before, _, after = word.partition(name)
    if name.count("(") > name.count(")") and after.startswith(")"):  # as in run_all()
        name, after = name + ")", after[1:]
    return escape(before) + code(name) + escape(after)


def plain(text: str) -> str:
    """One line of ordinary text. Code names keep their look, and nothing else gets any."""

    def show(found: re.Match) -> str:
        word = found[0]
        if len(word) > 1 and word[0] == "`":
            return code(word[1:-1])
        if NAME.search(word) or any(mark in word for mark in ONLY_AS_CODE):
            return code_word(word)
        return escape(word)

    return FIRST.sub(r"\1\\\2", WORD.sub(show, one_line(text)))


def link(repo_url: str, sha: str, source: dict, full: bool = False) -> str:
    """Link to the exact lines on GitHub, at the commit that was read, so the link stays right."""
    path, start, end = source["path"], source.get("start"), source.get("end")
    name = path if full else "/".join(path.split("/")[-2:])
    url = f"{repo_url}/blob/{sha}/{quote(path)}"
    if start:
        name += f":{start}" if start == end else f":{start}-{end}"
        as_text = "?plain=1" if posixpath.splitext(path)[1].lower() in PAGES else ""
        url += f"{as_text}#L{start}" + ("" if start == end else f"-L{end}")
    return f"[{code(name)}]({url})"
