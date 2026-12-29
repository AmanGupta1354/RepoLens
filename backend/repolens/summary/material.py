"""Collects what a repository says about itself: its documents, and the sentences inside its files.

File and function names only show how a project is built. What it is for stands in its words, and many
repositories have no README. Then the texts on their pages say it best.
"""

import posixpath
import re
from dataclasses import dataclass

from repolens.llm.prompting import wrap_untrusted
from repolens.parsing.graph import is_test
from repolens.tokens import estimate_tokens

MAX_DOCUMENTS = 12
MAX_DEPTH = 2  # deeper documents are about examples and test data
README_CHARS = 14_000
DOCUMENT_CHARS = 6000
MANIFEST_CHARS = 2000
WORD_TOKENS = 7000
SENTENCES_PER_FILE = 25
FIRST_LINES = 15  # where authors say what a file is for

MANIFESTS = re.compile(
    r"(package\.json|requirements[\w-]*\.txt|pyproject\.toml|setup\.py|pipfile|dockerfile|docker-compose\.ya?ml"
    r"|compose\.ya?ml|makefile|go\.mod|cargo\.toml|pom\.xml|build\.gradle|gemfile|composer\.json|\.env\.example|index\.html)",
    re.IGNORECASE,
)
ABOUT_WORKING_TOGETHER = re.compile(r"(license|licence|changelog|contributing|code_of_conduct|security|history)\b.*", re.IGNORECASE)
PAGES = (".jsx", ".tsx", ".js", ".html", ".vue", ".svelte", ".ejs", ".hbs", ".php", ".erb")  # words stand between tags
OTHERS_WITH_WORDS = (*PAGES, ".ipynb")

CLASSES = re.compile(r"""\bclass(?:Name)?=(?:"[^"]*"|'[^']*'|\{`[^`]*`\})""")  # styling looks like words, but is not
QUOTED = re.compile(r'"([^"]+)"|\'([^\']+)\'|`([^`]+)`')
BETWEEN_TAGS = re.compile(r">([^<>{}]+)<")
COMMENT = re.compile(r'\s*(?:#+|//+|/?\*+|"""|<!--|\{/\*)\s*')
COMMENT_END = re.compile(r'\s*(?:"""|\*/\}?|-->)\s*$')
IMPORT = re.compile(r"\s*(?:import|from|export|use|using|package|require)\b")
PLAIN_WORD = re.compile(r"[(\"']?(?:[^\W\d_]{2,}(?:['’][a-z]+)?|[aAI&])[.,:;!?…)\"']*")
NO_WORD = re.compile(r"[\d\W]+")  # numbers and dashes say nothing about whether this is a sentence


@dataclass(frozen=True)
class Material:
    ids: dict[str, str]  # path -> ID of every file in it: F for code, D for everything else
    documents: str
    words: str

    def as_data(self) -> str:
        return (
            f"Its documents:\n{wrap_untrusted(self.documents or '(none)')}\n\n"
            f"Sentences found inside its files:\n{wrap_untrusted(self.words or '(none)')}"
        )


def kind_of(path: str) -> int | None:
    """0 is a README, 1 another document, 2 a file that says how the project is built."""
    name = posixpath.basename(path)
    if name.lower().startswith("readme"):
        return 0
    if MANIFESTS.fullmatch(name):
        return 2
    is_document = name.lower().endswith((".md", ".mdx", ".rst")) and not ABOUT_WORKING_TOGETHER.fullmatch(name)
    return 1 if is_document and ("/" not in path or path.lower().startswith(("doc/", "docs/"))) else None


def pick_documents(texts: dict[str, str]) -> list[str]:
    """Files near the top win. Among those the README comes first."""
    wanted = [p for p in texts if p.count("/") <= MAX_DEPTH and kind_of(p) is not None and texts[p].strip()]
    return sorted(wanted, key=lambda path: (path.count("/"), kind_of(path), path))[:MAX_DOCUMENTS]


def is_sentence(text: str) -> bool:
    words = [word for word in text.split() if not NO_WORD.fullmatch(word) or word == "&"]
    plain = sum(PLAIN_WORD.fullmatch(word) is not None for word in words)
    return plain >= 3 and plain >= 0.8 * len(words)


def sentences_of(path: str, text: str) -> list[tuple[int, str]]:
    """Return (line number, sentence) for texts that people read: on pages, in messages and at the top of a file."""
    found = []
    for number, line in enumerate(text.split("\n"), start=1):
        comment = COMMENT.match(line)
        if IMPORT.match(line) or (comment and number > FIRST_LINES):
            continue
        line = CLASSES.sub("", line[:2000])
        candidates = ["".join(groups) for groups in QUOTED.findall(line)]
        if path.endswith(PAGES):
            candidates += BETWEEN_TAGS.findall(line)
        if path.endswith(PAGES) or number <= FIRST_LINES:
            candidates.append(COMMENT_END.sub("", line[comment.end() :]) if comment else line)
        sentences = [" ".join(one.split())[:250] for one in candidates if is_sentence(one)]
        if sentences:
            found.append((number, max(sentences, key=len)))
    return found


def collect(ids: dict[str, str], texts: dict[str, str]) -> Material:
    documents = pick_documents(texts)
    sentences = {
        path: sentences_of(path, text)[:SENTENCES_PER_FILE]
        for path, text in texts.items()
        if (path in ids or path.endswith(OTHERS_WITH_WORDS)) and path not in documents and not is_test(path)
    }
    names = dict(ids)
    for path in [*documents, *(path for path, found in sentences.items() if found)]:
        names.setdefault(path, f"D{len(names) - len(ids) + 1}")

    parts = []
    for path in documents:
        limit = {0: README_CHARS, 1: DOCUMENT_CHARS, 2: MANIFEST_CHARS}[kind_of(path)]
        lines = texts[path][:limit].removesuffix("\n").split("\n")
        parts.append(f"=== {names[path]} {path} ===\n" + "\n".join(f"{n}| {line}" for n, line in enumerate(lines, start=1)))

    blocks, used = [], 0
    for path in sorted(sentences, key=lambda path: -len(sentences[path])):  # files with much text say most about the product
        block = f"=== {names[path]} {path} ===\n" + "\n".join(f"{number}| {text}" for number, text in sentences[path])
        used += estimate_tokens(block)
        if not sentences[path] or used > WORD_TOKENS:
            break
        blocks.append(block)
    return Material(names, "\n\n".join(parts), "\n\n".join(blocks))
