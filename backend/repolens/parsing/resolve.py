"""Works out which file in the repo an import refers to."""

import json
import posixpath
import re
import sys
from collections import defaultdict

from repolens.parsing.model import Import

# Strings come first, so "~/*" is recognised as a string and not as the start of a comment.
STRING_OR_COMMENT = re.compile(r'("(?:\\.|[^"\\])*")|/\*.*?\*/|//[^\n]*', re.DOTALL)
JS_SUFFIXES = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts")


class ImportResolver:
    def __init__(self, texts: dict[str, str]):
        self.paths = set(texts)
        # "core/tools" -> every Python file that could be imported by that ending.
        self.python_endings: dict[str, set[str]] = defaultdict(set)
        for path in self.paths:
            if path.endswith(".py"):
                parts = path.removesuffix(".py").removesuffix("/__init__").split("/")
                for i in range(len(parts)):
                    self.python_endings["/".join(parts[i:])].add(path)
        self.aliases = self.read_aliases(texts)

    def resolve(self, importer: str, item: Import) -> tuple[str | None, str | None]:
        """Return (file, name inside that file). A None name means the file itself."""
        if not importer.endswith(".py"):
            return self.javascript(importer, item.module), item.name
        if item.name and item.name != "*":
            # "from app.core import tools" may name a module rather than something inside one.
            separator = "" if item.module.endswith(".") else "."
            submodule = self.python(importer, item.module + separator + item.name)
            if submodule:
                return submodule, None
        return self.python(importer, item.module), item.name

    def python(self, importer: str, module: str) -> str | None:
        name = module.lstrip(".")
        level = len(module) - len(name)
        tail = name.replace(".", "/")
        folder = posixpath.dirname(importer)
        if level:
            for _ in range(level - 1):
                folder = posixpath.dirname(folder)
            return self.python_file(posixpath.join(folder, tail) if tail else folder)
        if name.split(".")[0] in sys.stdlib_module_names:
            return None
        while True:  # look beside the importer first, then in each parent folder
            found = self.python_file(posixpath.join(folder, tail))
            if found and found != importer:
                return found
            if not folder:
                break
            folder = posixpath.dirname(folder)
        matches = self.python_endings.get(tail, set()) - {importer}  # for example tests/ importing from src/
        return next(iter(matches)) if len(matches) == 1 else None

    def python_file(self, base: str) -> str | None:
        return next((p for p in (f"{base}.py", posixpath.join(base, "__init__.py")) if p in self.paths), None)

    def javascript(self, importer: str, module: str) -> str | None:
        if module.startswith("."):
            return self.js_file(posixpath.normpath(posixpath.join(posixpath.dirname(importer), module)))
        for folder, prefix, target in self.aliases:
            if module.startswith(prefix) and (not folder or importer.startswith(folder + "/")):
                found = self.js_file(posixpath.normpath(posixpath.join(folder, target + module[len(prefix) :])))
                if found:
                    return found
        return None

    def js_file(self, base: str) -> str | None:
        stem = re.sub(r"\.(m|c)?js$", "", base)  # TypeScript files are often imported as "./x.js"
        options = [base, *(base + s for s in JS_SUFFIXES), *(f"{base}/index{s}" for s in JS_SUFFIXES)]
        if stem != base:
            options += [stem + s for s in JS_SUFFIXES]
        return next((path for path in options if path in self.paths), None)

    @staticmethod
    def read_aliases(texts: dict[str, str]) -> list[tuple[str, str, str]]:
        """Read import shortcuts such as "@/*" from tsconfig.json and jsconfig.json."""
        found = []
        for path, text in texts.items():
            if posixpath.basename(path) not in ("tsconfig.json", "jsconfig.json", "tsconfig.app.json"):
                continue
            without_comments = STRING_OR_COMMENT.sub(lambda match: match.group(1) or "", text)
            try:
                options = json.loads(re.sub(r",(\s*[}\]])", r"\1", without_comments))["compilerOptions"]
                base = options.get("baseUrl", ".")
                for alias, targets in options.get("paths", {}).items():
                    target = posixpath.join(base, targets[0])
                    found.append((posixpath.dirname(path), alias.removesuffix("*"), target.removesuffix("*")))
            except (ValueError, KeyError, TypeError, AttributeError, IndexError):
                continue  # an unusual config only costs us some edges
        return found
