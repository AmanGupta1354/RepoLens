"""Picks the right parser for a file."""

from repolens.ingest.file_filter import language_of
from repolens.parsing.js_parser import parse_javascript
from repolens.parsing.model import FileFacts
from repolens.parsing.python_parser import parse_python


def parse_file(path: str, text: str) -> FileFacts | None:
    """Return the facts for a file, or None if the language is not supported."""
    language = language_of(path)
    if language is None:
        return None
    try:
        return parse_python(path, text) if language == "python" else parse_javascript(path, text, language)
    except RecursionError:
        return FileFacts(path, language, problem="too deeply nested to parse")
