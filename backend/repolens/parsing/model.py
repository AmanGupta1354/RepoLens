"""What the parsers extract from one file. Lines are 1-based and inclusive."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Symbol:
    path: str
    kind: str  # function, method, class, interface, type, enum
    name: str
    qualname: str  # "Class.method" or "outer.inner"
    start: int
    end: int


@dataclass(frozen=True)
class Import:
    local: str  # the name used in this file; "" when nothing is bound
    module: str  # as written: "app.core.x", "..x" or "./x"
    name: str | None  # imported name; None means the whole module; "*" means everything
    line: int
    reexport: bool = False


@dataclass(frozen=True)
class Call:
    name: str
    receiver: str | None  # "obj" in obj.name(); None for a plain call
    line: int
    caller: str  # qualname of the enclosing symbol, "" at module level


@dataclass(frozen=True)
class Route:
    method: str  # "GET", or "ANY"
    path: str
    handler: str
    line: int
    owner: str  # the app or router variable


@dataclass(frozen=True)
class Mount:
    """One router attached to another, for example app.include_router(users.router, prefix="/api")."""

    owner: str
    target: str
    prefix: str


@dataclass(frozen=True)
class HttpCall:
    method: str | None  # None when it could not be read from the code
    path: str  # "{}" marks a value filled in at run time
    line: int
    caller: str
    direct: bool  # True for fetch/axios/requests, False for a project's own helper


@dataclass
class FileFacts:
    path: str
    language: str
    symbols: list[Symbol] = field(default_factory=list)
    imports: list[Import] = field(default_factory=list)
    calls: list[Call] = field(default_factory=list)
    routes: list[Route] = field(default_factory=list)
    mounts: list[Mount] = field(default_factory=list)
    http_calls: list[HttpCall] = field(default_factory=list)
    router_prefixes: dict[str, str] = field(default_factory=dict)
    default_export: str | None = None
    entry_point: str | None = None  # the reason, or None
    problem: str | None = None  # set when the file could not be parsed cleanly


def clean_url(text: str) -> str | None:
    """Reduce a URL to its path. Returns None if it is not a usable path."""
    if "://" in text:
        text = "/" + text.split("://", 1)[1].partition("/")[2]
    while text.startswith("{}"):  # `${BASE_URL}/api/x`
        text = text[2:]
    path = text.split("?", 1)[0].split("#", 1)[0]
    has_words = any(part and "{}" not in part for part in path.split("/"))
    return path if path.startswith("/") and has_words else None
