"""Makes the web page of a snippet."""

from datetime import UTC, datetime
from html import escape

from snippets.store import Snippet

PAGE = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>{title}</title></head>
<body>
<h1>{title}</h1>
<p>{lines}, available until {end} UTC</p>
<pre>{text}</pre>
</body>
</html>
"""


def count_lines(text: str) -> str:
    count = len(text.splitlines())
    return "1 line" if count == 1 else f"{count} lines"


def write_page(snippet: Snippet) -> str:
    """Everything that a user wrote is escaped."""
    end = datetime.fromtimestamp(snippet.expires_at, UTC)
    return PAGE.format(
        title=escape(snippet.title), lines=count_lines(snippet.text), end=f"{end:%d %B %Y, %H:%M}", text=escape(snippet.text)
    )
