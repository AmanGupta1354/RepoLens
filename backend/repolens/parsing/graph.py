"""Builds the dependency graph and ranks files by importance.

An edge is "exact" when the code states it directly, and "ambiguous" when we matched
it by name only. The architecture stage draws ambiguous edges as dashed lines.
"""

import re
from collections import defaultdict
from dataclasses import dataclass, field

import networkx as nx

from repolens.parsing.model import Call, FileFacts, HttpCall, Symbol
from repolens.parsing.resolve import ImportResolver


@dataclass(frozen=True)
class Edge:
    src: str
    dst: str
    kind: str  # import, call, http
    exact: bool
    line: int  # line in src
    src_symbol: str = ""
    dst_symbol: str = ""
    detail: str = ""


@dataclass(frozen=True)
class FullRoute:
    """A route with every router prefix applied."""

    path: str
    method: str
    url: str
    handler: str
    line: int


@dataclass
class RankedFile:
    path: str
    score: float
    reasons: list[str] = field(default_factory=list)


# Methods every string, list, dict, array or promise has. Matching these by name alone means nothing.
COMMON_METHODS = {name for kind in (str, list, dict, set, bytes, int) for name in dir(kind)} | {
    "map", "filter", "reduce", "forEach", "push", "slice", "splice", "concat", "then", "catch", "finally",
    "set", "has", "delete", "test", "exec", "toString", "trim", "includes", "some", "every", "find", "log",
    "error", "warn", "info", "debug", "open", "close", "read", "write", "send", "run", "start", "stop", "call",
    "apply", "bind", "json", "text", "post", "put", "patch", "execute", "commit", "connect", "render",
}  # fmt: skip
MAX_REEXPORTS = 5


class GraphBuilder:
    def __init__(self, facts: dict[str, FileFacts], texts: dict[str, str]):
        self.facts = facts
        self.resolver = ImportResolver(texts)
        self.symbols = {path: {s.qualname: s for s in f.symbols} for path, f in facts.items()}
        self.by_name: dict[str, list[Symbol]] = defaultdict(list)
        for f in facts.values():
            for symbol in f.symbols:
                self.by_name[symbol.name].append(symbol)
        # What each imported name refers to: file -> local name -> (target file, name in it).
        self.bindings: dict[str, dict[str, tuple[str, str | None]]] = defaultdict(dict)
        self.star_imports: dict[str, list[str]] = defaultdict(list)
        self.edges: dict[tuple, Edge] = {}

    def add(self, edge: Edge) -> None:
        key = (edge.src, edge.dst, edge.kind, edge.src_symbol, edge.dst_symbol)
        if key not in self.edges or (edge.exact and not self.edges[key].exact):
            self.edges[key] = edge

    def build(self) -> tuple[list[Edge], list[FullRoute]]:
        for path, facts in self.facts.items():
            self.link_imports(path, facts)
        for path, facts in self.facts.items():
            for call in facts.calls:
                self.link_call(path, call)
        routes = self.full_routes()
        for path, facts in self.facts.items():
            for http_call in facts.http_calls:
                self.link_http(path, http_call, routes)
        return list(self.edges.values()), routes

    def link_imports(self, path: str, facts: FileFacts) -> None:
        for item in facts.imports:
            target, name = self.resolver.resolve(path, item)
            if target is None or target == path:
                continue
            self.add(Edge(path, target, "import", True, item.line, detail=item.module))
            if name == "*":
                self.star_imports[path].append(target)
            elif item.local:
                self.bindings[path][item.local] = (target, name)

    def lookup(self, path: str, name: str | None, depth: int = 0) -> Symbol | None:
        """Find a symbol in a file, following re-exports such as those in __init__.py."""
        if name == "default" and path in self.facts:
            name = self.facts[path].default_export
        if not name or depth > MAX_REEXPORTS:
            return None
        found = self.symbols.get(path, {}).get(name)
        if found:
            return found
        if name in self.bindings[path]:
            target, inner = self.bindings[path][name]
            return self.lookup(target, inner, depth + 1)
        for target in self.star_imports[path]:
            found = self.lookup(target, name, depth + 1)
            if found:
                return found
        return None

    def link_call(self, path: str, call: Call) -> None:
        symbol, exact = self.find_target(path, call)
        if symbol and not (symbol.path == path and symbol.qualname == call.caller):
            self.add(Edge(path, symbol.path, "call", exact, call.line, call.caller, symbol.qualname))

    def find_target(self, path: str, call: Call) -> tuple[Symbol | None, bool]:
        if call.receiver is None:
            # A function defined inside the caller hides one with the same name further out.
            scope = call.caller.split(".") if call.caller else []
            for i in range(len(scope), 0, -1):
                nested = self.symbols[path].get(".".join([*scope[:i], call.name]))
                if nested and nested.kind != "method":
                    return nested, True
            return self.lookup(path, call.name), True
        if call.receiver in ("self", "cls", "this"):
            scope = call.caller.split(".")
            for i in range(len(scope) - 1, 0, -1):
                method = self.symbols[path].get(".".join([*scope[:i], call.name]))
                if method:
                    return method, True
        elif call.receiver in self.bindings[path]:
            target, name = self.bindings[path][call.receiver]
            if name is None:  # module.function()
                return self.lookup(target, call.name), True
            owner = self.lookup(target, name)
            if owner:  # Class.method()
                return self.symbols[owner.path].get(f"{owner.qualname}.{call.name}"), True
            return None, False
        elif call.receiver in self.symbols[path]:
            return self.symbols[path].get(f"{call.receiver}.{call.name}"), True
        # obj.method(): we do not know obj's type, so accept only a name used once in the whole repo.
        candidates = self.by_name.get(call.name, [])
        if len(candidates) == 1 and candidates[0].kind == "method" and call.name not in COMMON_METHODS:
            return candidates[0], False
        return None, False

    def full_routes(self) -> list[FullRoute]:
        parents: dict[tuple[str, str], tuple[str, str, str]] = {}
        for path, facts in self.facts.items():
            for mount in facts.mounts:
                child = self.mounted_router(path, mount.target)
                if child:
                    parents.setdefault(child, (path, mount.owner, mount.prefix))

        routes = []
        for path, facts in self.facts.items():
            for route in facts.routes:
                prefix, here, seen = "", (path, route.owner), set()
                while here not in seen:
                    seen.add(here)
                    file, owner = here
                    prefix = self.facts[file].router_prefixes.get(owner, "") + prefix if file in self.facts else prefix
                    parent = parents.get(here) or parents.get((file, "*"))
                    if parent is None:
                        break
                    prefix, here = parent[2] + prefix, (parent[0], parent[1])
                url = re.sub(r"/{2,}", "/", prefix + route.path) or "/"
                routes.append(FullRoute(path, route.method, url, route.handler, route.line))
        return routes

    def mounted_router(self, path: str, target: str) -> tuple[str, str] | None:
        """Find the (file, variable) of a mounted router. "*" means any router in the file."""
        if target.startswith("require:"):
            file = self.resolver.javascript(path, target.removeprefix("require:"))
            return (file, "*") if file else None
        owner, _, attribute = target.rpartition(".")
        if owner in self.bindings[path]:  # users.router
            return self.bindings[path][owner][0], attribute
        if target in self.bindings[path]:
            file, name = self.bindings[path][target]
            return file, name if file.endswith(".py") and name else "*"
        return path, target

    def link_http(self, path: str, call: HttpCall, routes: list[FullRoute]) -> None:
        matches = []
        for route in routes:
            how = match_url(call.path, route.url)
            if how and (call.method is None or route.method in ("ANY", call.method)):
                matches.append((how == "full" and call.direct and call.method is not None, route))
        for exact, route in matches:
            if exact or len({m.path for _, m in matches}) == 1:  # do not guess between several files
                detail = f"{route.method} {route.url}"
                self.add(Edge(path, route.path, "http", exact, call.line, call.caller, route.handler, detail))


def match_url(called: str, route: str) -> str | None:
    """Compare a requested path with a route: "full", "ending" or None."""

    def parts(url: str) -> list[str]:
        cleaned = re.sub(r"<[^>]+>|\{[^}]*\}|:[A-Za-z_]\w*", "{}", url)
        return [p for p in cleaned.split("/") if p]

    a, b = parts(called), parts(route)
    if not a or len(a) > len(b):
        return None
    same = all(x == y or y == "{}" for x, y in zip(a, b[len(b) - len(a) :]))
    if not same:
        return None
    if len(a) == len(b):
        return "full"
    return "ending" if any(part != "{}" for part in a) else None


ENTRY_NAMES = re.compile(r"(^|/)(main|app|server|index|manage|wsgi|asgi|cli|__main__)\.(py|jsx?|tsx?|mjs|cjs)$")
TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|spec|e2e)/|(^|/)(test_[^/]*|conftest)\.py$|[._](test|spec)\.\w+$|_test\.py$")
SENSITIVE_WORDS = re.compile(
    r"auth|login|passw|token|secret|crypt|session|permission|sql|upload|sanitiz|validat|payment|admin", re.IGNORECASE
)
# Which object the call must be on. None means a plain call: exec() is risky, but regex.exec() is not.
SENSITIVE_CALLS = {
    "eval": {None}, "exec": {None}, "compile": {None}, "Function": {None}, "__import__": {None},
    "system": {"os"}, "popen": {"os"},
    "run": {"subprocess"}, "Popen": {None, "subprocess"}, "call": {"subprocess"}, "check_output": {None, "subprocess"},
    "loads": {"pickle", "marshal", "dill"}, "load": {"pickle", "marshal", "dill", "yaml"},
}  # fmt: skip

WEIGHTS = {("import", True): 1.0, ("call", True): 1.0, ("http", True): 1.0}
AMBIGUOUS_WEIGHT = 0.3


def is_test(path: str) -> bool:
    return bool(TEST_PATH.search(path))


def rank_files(facts: dict[str, FileFacts], edges: list[Edge]) -> list[RankedFile]:
    """PageRank: a file matters when files that matter depend on it. Then apply simple boosts."""
    graph = nx.DiGraph()
    graph.add_nodes_from(sorted(facts))
    for edge in edges:
        if edge.src != edge.dst and edge.src in facts and edge.dst in facts:
            weight = WEIGHTS.get((edge.kind, edge.exact), AMBIGUOUS_WEIGHT)
            previous = graph.get_edge_data(edge.src, edge.dst, {"weight": 0.0})["weight"]
            graph.add_edge(edge.src, edge.dst, weight=previous + weight)
    scores = nx.pagerank(graph, weight="weight") if len(graph) else {}

    ranked = []
    for path, score in scores.items():
        file, reasons = facts[path], []
        if is_test(path):
            score *= 0.3
            reasons.append("test file")
        else:
            entry = file.entry_point or ("entry point by name" if ENTRY_NAMES.search(path) else None)
            if entry:
                score *= 2.0
                reasons.append(f"entry point: {entry}" if file.entry_point else entry)
            if file.routes:
                score *= 1.5
                reasons.append("handles HTTP requests")
            sensitive = sensitive_reason(file)
            if sensitive:
                score *= 1.5
                reasons.append(f"security-sensitive: {sensitive}")
        ranked.append(RankedFile(path, score, reasons))
    return sorted(ranked, key=lambda r: (-r.score, r.path))


def sensitive_reason(facts: FileFacts) -> str | None:
    risky = sorted({call.name for call in facts.calls if call.receiver in SENSITIVE_CALLS.get(call.name, ())})
    if risky:
        return "calls " + ", ".join(risky)
    names = [facts.path.rpartition("/")[2], *(s.name for s in facts.symbols)]
    return next((f'name "{name}"' for name in names if SENSITIVE_WORDS.search(name)), None)
