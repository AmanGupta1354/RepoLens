"""Extracts symbols, imports, calls and routes from Python using Tree-sitter."""

import tree_sitter_python
from tree_sitter import Language, Node, Parser

from repolens.parsing.model import Call, FileFacts, HttpCall, Import, Mount, Route, Symbol, clean_url

LANGUAGE = Language(tree_sitter_python.language())
HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}
HTTP_LIBRARIES = {"requests", "httpx"}
APP_CLASSES = {"FastAPI", "Flask", "Starlette", "Quart", "Sanic"}
ROUTER_CLASSES = {"APIRouter": "prefix", "Blueprint": "url_prefix"}
MOUNT_CALLS = {"include_router": "prefix", "register_blueprint": "url_prefix"}


def text_of(node: Node | None) -> str:
    return node.text.decode("utf-8", "replace") if node else ""


def string_value(node: Node | None) -> str | None:
    """Return a string literal's text. Values inside f-strings become {}."""
    if node is None or node.type != "string":
        return None
    parts = {"string_content": text_of, "interpolation": lambda _: "{}"}
    return "".join(parts[child.type](child) for child in node.children if child.type in parts)


def arguments(call: Node) -> tuple[list[Node], dict[str, Node]]:
    positional, named = [], {}
    args = call.child_by_field_name("arguments")
    for child in args.named_children if args else []:
        if child.type == "keyword_argument":
            named[text_of(child.child_by_field_name("name"))] = child.child_by_field_name("value")
        elif child.type != "comment":
            positional.append(child)
    return positional, named


def callee(call: Node) -> tuple[str, str | None]:
    """Split obj.name(...) into ("name", "obj"). Returns ("", None) for anything unusual."""
    function = call.child_by_field_name("function")
    if function is None:
        return "", None
    if function.type == "identifier":
        return text_of(function), None
    if function.type == "attribute":
        return text_of(function.child_by_field_name("attribute")), text_of(function.child_by_field_name("object"))
    return "", None


class PythonVisitor:
    def __init__(self, path: str):
        self.facts = FileFacts(path, "python")

    def visit(self, node: Node, scope: tuple[str, ...] = (), in_class: bool = False) -> None:
        if node.type == "decorated_definition":
            self.definition(node, node.child_by_field_name("definition"), scope, in_class)
        elif node.type in ("function_definition", "class_definition"):
            self.definition(node, node, scope, in_class)
        elif node.type == "import_statement":
            self.import_statement(node)
        elif node.type == "import_from_statement":
            self.import_from(node)
        else:
            if node.type == "call":
                self.call(node, scope)
            elif node.type == "assignment":
                self.assignment(node)
            elif node.type == "if_statement" and "__name__" in text_of(node.child_by_field_name("condition")):
                self.facts.entry_point = "runs as a script"
            for child in node.named_children:
                self.visit(child, scope, in_class)

    def definition(self, outer: Node, node: Node, scope: tuple[str, ...], in_class: bool) -> None:
        """outer includes the decorators, so the line range does too."""
        name = text_of(node.child_by_field_name("name"))
        inner = (*scope, name)
        is_class = node.type == "class_definition"
        kind = "class" if is_class else "method" if in_class else "function"
        lines = outer.start_point.row + 1, outer.end_point.row + 1
        self.facts.symbols.append(Symbol(self.facts.path, kind, name, ".".join(inner), *lines))
        for decorator in outer.children:
            if decorator.type == "decorator":
                is_route = self.route(decorator, ".".join(inner))
                # @router.get("/x") declares a route. It is not a request, so only look inside it.
                self.visit(decorator.named_children[0].child_by_field_name("arguments") if is_route else decorator, scope)
        for child in node.named_children:
            self.visit(child, inner, is_class and child.type == "block")

    def route(self, decorator: Node, handler: str) -> bool:
        """Record a route if this decorator declares one."""
        call = decorator.named_children[0] if decorator.named_children else None
        if call is None or call.type != "call":
            return False
        name, owner = callee(call)
        positional, named = arguments(call)
        path = string_value(positional[0] if positional else named.get("path"))
        if owner is None or path is None or (path and not path.startswith("/")):
            return False
        if name in HTTP_METHODS:
            methods = [name.upper()]
        elif name in ("route", "api_route"):
            listed = named.get("methods")
            methods = [string_value(m) or "ANY" for m in listed.named_children] if listed else ["GET"]
        else:
            return False
        line = decorator.start_point.row + 1
        self.facts.routes += [Route(m.upper(), path, handler, line, owner) for m in methods]
        return True

    def import_statement(self, node: Node) -> None:
        line = node.start_point.row + 1
        for item in node.named_children:
            if item.type == "aliased_import":
                module, local = text_of(item.child_by_field_name("name")), text_of(item.child_by_field_name("alias"))
            else:
                module = local = text_of(item)
            self.facts.imports.append(Import(local, module, None, line))

    def import_from(self, node: Node) -> None:
        line = node.start_point.row + 1
        module = text_of(node.child_by_field_name("module_name"))
        for item in node.children_by_field_name("name"):
            if item.type == "aliased_import":
                name, local = text_of(item.child_by_field_name("name")), text_of(item.child_by_field_name("alias"))
            else:
                name = local = text_of(item)
            self.facts.imports.append(Import(local, module, name, line))
        if any(child.type == "wildcard_import" for child in node.children):
            self.facts.imports.append(Import("", module, "*", line))

    def assignment(self, node: Node) -> None:
        value = node.child_by_field_name("right")
        if value is None or value.type != "call":
            return
        name, _ = callee(value)
        if name in APP_CLASSES:
            self.facts.entry_point = f"creates the {name} app"
        elif name in ROUTER_CLASSES:
            prefix = string_value(arguments(value)[1].get(ROUTER_CLASSES[name])) or ""
            self.facts.router_prefixes[text_of(node.child_by_field_name("left"))] = prefix

    def call(self, node: Node, scope: tuple[str, ...]) -> None:
        name, receiver = callee(node)
        if not name:
            return
        line, caller = node.start_point.row + 1, ".".join(scope)
        self.facts.calls.append(Call(name, receiver, line, caller))

        positional, named = arguments(node)
        if name in MOUNT_CALLS and receiver and positional:
            prefix = string_value(named.get(MOUNT_CALLS[name])) or ""
            self.facts.mounts.append(Mount(receiver, text_of(positional[0]), prefix))
        elif name in HTTP_METHODS and receiver and positional:
            path = clean_url(string_value(positional[0]) or "")
            if path:
                direct = receiver in HTTP_LIBRARIES
                self.facts.http_calls.append(HttpCall(name.upper(), path, line, caller, direct))


def parse_python(path: str, text: str) -> FileFacts:
    visitor = PythonVisitor(path)
    root = Parser(LANGUAGE).parse(text.encode("utf-8")).root_node
    if root.has_error:
        visitor.facts.problem = "contains syntax this parser does not understand"
    visitor.visit(root)
    return visitor.facts
