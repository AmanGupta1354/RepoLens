"""Makes text safe to put into the PDF report.

Models that have read a stranger's code wrote most of the report. ReportLab, which draws the PDF, reads tags such as
<a href> and <img src> in every text. So all text goes through this module, which escapes it. Only this module and our
own layout write tags, and every web address is made by address().
"""

import posixpath
import re
from html import escape
from itertools import groupby
from urllib.parse import quote

from repolens.architecture.compiler import clean
from repolens.report.fonts import CODE, MISSING, TEXT, font_for

WORD = re.compile(r"`[^`]+`|[^\s`]+|`")
NAME = re.compile(r"[^\W_]_\w")  # inside names_like_this
SAME = str.maketrans({"\u2010": "-", "\u2011": "-", "\u202f": " ", "\u00a0": " "})  # only special ways to break a line
PAGES = (".md", ".markdown", ".rst", ".adoc", ".ipynb")  # GitHub shows these as pages, which have no line numbers


def one_line(text: str) -> str:
    return clean(text, len(text) + 1)


def show(text: str, font: str = TEXT) -> str:
    """Escape the text. Characters that the font lacks come from another font."""
    parts = []
    for found, chars in groupby(text.translate(SAME), key=lambda char: font_for(char, font)):
        run = "".join(chars)
        if found is None:
            parts.append(f'<font name="{CODE}">{MISSING * len(run)}</font>')
        else:
            parts.append(escape(run) if found == font else f'<font name="{found}">{escape(run)}</font>')
    return "".join(parts)


def code(text: str, size: float) -> str:
    """A name from the code, inside a text of this size. The code font is wide, so it is set a little smaller."""
    return f'<font name="{CODE}" size="{size * 0.88:.1f}">{show(one_line(text), CODE)}</font>'


def plain(text: str, size: float = 10, font: str = TEXT) -> str:
    """One line of ordinary text. Code names keep their look, and nothing else gets any."""

    def word(found: re.Match) -> str:
        word = found[0]
        if len(word) > 1 and word[0] == "`":
            return code(word[1:-1], size)
        if not NAME.search(word):
            return show(word, font)
        name = word.lstrip("([\"'").rstrip(")]\"'.,;:!?")
        before, _, after = word.partition(name)
        if name.count("(") > name.count(")") and after.startswith(")"):  # as in run_all()
            name, after = name + ")", after[1:]
        return show(before, font) + code(name, size) + show(after, font)

    return WORD.sub(word, one_line(text))


def lines_of(source: dict) -> str:
    start, end = source.get("start"), source.get("end")
    return "" if not start else f"line {start}" if start == end else f"lines {start} to {end}"


def address(repo_url: str, sha: str, source: dict) -> str:
    """The exact lines on GitHub, at the commit that was read, so the link stays right."""
    path, start, end = source["path"], source.get("start"), source.get("end")
    url = f"{repo_url}/blob/{sha}/{quote(path)}"
    if not start:
        return url
    as_text = "?plain=1" if posixpath.splitext(path)[1].lower() in PAGES else ""
    return f"{url}{as_text}#L{start}" + ("" if start == end else f"-L{end}")


def link(url: str, inside: str) -> str:
    """`url` is made by address() or names a place in this PDF. `inside` is already safe."""
    return f'<a href="{escape(url)}">{inside}</a>'
