"""Extracts symbols, imports, calls and routes from JavaScript, TypeScript, JSX and TSX."""

import re

import tree_sitter_javascript
import tree_sitter_typescript
from tree_sitter import Language, Node, Parser

from repolens.parsing.model import Call, FileFacts, HttpCall, Import, Mount, Route, Symbol, clean_url
from repolens.parsing.python_parser import HTTP_METHODS, text_of

LANGUAGES = {
    "javascript": Language(tree_sitter_javascript.language()),  # also handles JSX
    "typescript": Language(tree_sitter_typescript.language_typescript()),
    "tsx": Language(tree_sitter_typescript.language_tsx()),
}
FUNCTIONS = {"arrow_function", "function_expression", "generator_function"}
DECLARATIONS = {
    "function_declaration": "function",
    "generator_function_declaration": "function",
    "class_declaration": "class",
    "abstract_class_declaration": "class",
    "interface_declaration": "interface",
    "type_alias_declaration": "type",
    "enum_declaration": "enum",
}
COMPONENT_WRAPPERS = {"memo", "forwardRef", "lazy"}
SERVER_FACTORIES = {"express", "Router", "fastify", "Fastify", "Hono", "Koa"}
REQUEST_HELPER = re.compile(r"fetch|request|axios|api|http", re.IGNORECASE)


def literal(node: Node | None) -> str | None:
    """Return the text of a string, template or concatenation. Unknown parts become {}."""
    if node is None:
        return None
    if node.type == "string":
        return "".join(text_of(c) for c in node.children if c.type in ("string_fragment", "escape_sequence"))
    if node.type == "template_string":
        parts = {"string_fragment": text_of, "template_substitution": lambda _: "{}"}
        return "".join(parts[c.type](c) for c in node.children if c.type in parts)
    if node.type == "binary_expression" and text_of(node.child_by_field_name("operator")) == "+":
        left, right = literal(node.child_by_field_name("left")), literal(node.child_by_field_name("right"))
        if left is None and right is None:
            return None
        return (left if left is not None else "{}") + (right if right is not None else "{}")
    return None


def callee(function: Node | None) -> tuple[str, str | None]:
    if function is None:
        return "", None
    if function.type == "identifier":
        return text_of(function), None
    if function.type == "member_expression":
        return text_of(function.child_by_field_name("property")), text_of(function.child_by_field_name("object"))
    return "", None


def arguments(call: Node) -> list[Node]:
    args = call.child_by_field_name("arguments")
    if args is None or args.type != "arguments":
        return []
    return [child for child in args.named_children if child.type != "comment"]


def required_module(node: Node | None) -> str | None:
    """Return "./x" for require("./x")."""
    if node is not None and node.type == "call_expression" and callee(node.child_by_field_name("function"))[0] == "require":
        args = arguments(node)
        return literal(args[0]) if args else None
    return None


class JsVisitor:
    def __init__(self, path: str, language: str):
        self.facts = FileFacts(path, language)
        self.servers: set[str] = set()  # variables holding an express app or router

    def add_symbol(self, node: Node, kind: str, scope: tuple[str, ...]) -> None:
        lines = node.start_point.row + 1, node.end_point.row + 1
        self.facts.symbols.append(Symbol(self.facts.path, kind, scope[-1], ".".join(scope), *lines))

    def visit(self, node: Node, scope: tuple[str, ...] = (), outer: Node | None = None) -> None:
        """outer is the surrounding "export" or "const" statement, so line ranges include it."""
        kind = node.type
        if kind in DECLARATIONS:
            inner = (*scope, text_of(node.child_by_field_name("name")))
            self.add_symbol(outer or node, DECLARATIONS[kind], inner)
            self.visit_children(node, inner)
        elif kind == "method_definition":
            inner = (*scope, text_of(node.child_by_field_name("name")))
            self.add_symbol(node, "method", inner)
            self.visit_children(node, inner)
        elif kind in ("field_definition", "public_field_definition"):
            self.class_field(node, scope)
        elif kind == "import_statement":
            self.import_statement(node)
        elif kind == "export_statement":
            self.export_statement(node, scope)
        elif kind in ("lexical_declaration", "variable_declaration"):
            for child in node.named_children:
                self.visit(child, scope, outer or node)
        elif kind == "variable_declarator":
            self.variable(node, scope, outer or node)
        else:
            if kind in ("call_expression", "new_expression"):
                self.call(node, scope)
            elif kind in ("jsx_opening_element", "jsx_self_closing_element"):
                self.component_use(node, scope)
            self.visit_children(node, scope)

    def visit_children(self, node: Node, scope: tuple[str, ...]) -> None:
        for child in node.named_children:
            self.visit(child, scope)

    def class_field(self, node: Node, scope: tuple[str, ...]) -> None:
        value = node.child_by_field_name("value")
        name = text_of(node.child_by_field_name("property") or node.child_by_field_name("name"))
        if value is not None and value.type in FUNCTIONS and name:
            scope = (*scope, name)
            self.add_symbol(node, "method", scope)
        self.visit_children(node, scope)

    def variable(self, node: Node, scope: tuple[str, ...], outer: Node) -> None:
        target, value = node.child_by_field_name("name"), node.child_by_field_name("value")
        if target is None or value is None:
            return
        module = required_module(value)
        if module is not None:
            self.require(target, module, node.start_point.row + 1)
            return
        name = text_of(target)
        function = value
        if value.type in ("call_expression", "new_expression"):
            made_by = callee(value.child_by_field_name("function") or value.child_by_field_name("constructor"))[0]
            if made_by in SERVER_FACTORIES:
                self.servers.add(name)
                if made_by not in ("Router",):
                    self.facts.entry_point = f"creates the {made_by} app"
            args = arguments(value)
            if made_by in COMPONENT_WRAPPERS and args:
                function = args[0]
        if target.type == "identifier" and function.type in FUNCTIONS:
            # Several variables in one statement each keep their own lines.
            several = sum(child.type == "variable_declarator" for child in (node.parent or node).named_children) > 1
            scope = (*scope, name)
            self.add_symbol(node if several else outer, "function", scope)
        self.visit(value, scope)

    def require(self, target: Node, module: str, line: int) -> None:
        if target.type == "identifier":
            self.facts.imports.append(Import(text_of(target), module, None, line))
            return
        for item in target.named_children:  # const { a, b: c } = require("./x")
            name = text_of(item.child_by_field_name("key") or item)
            local = text_of(item.child_by_field_name("value") or item)
            self.facts.imports.append(Import(local, module, name, line))

    def import_statement(self, node: Node) -> None:
        module, line = literal(node.child_by_field_name("source")), node.start_point.row + 1
        if module is None:
            return
        clause = next((c for c in node.named_children if c.type == "import_clause"), None)
        if clause is None:
            self.facts.imports.append(Import("", module, None, line))
            return
        for item in clause.named_children:
            if item.type == "identifier":
                self.facts.imports.append(Import(text_of(item), module, "default", line))
            elif item.type == "namespace_import":
                self.facts.imports.append(Import(text_of(item.named_children[0]), module, None, line))
            elif item.type == "named_imports":
                self.named(item, "import_specifier", module, line, reexport=False)

    def named(self, group: Node, kind: str, module: str, line: int, reexport: bool) -> None:
        for spec in group.named_children:
            if spec.type == kind:
                name = text_of(spec.child_by_field_name("name"))
                local = text_of(spec.child_by_field_name("alias")) or name
                self.facts.imports.append(Import(local, module, name, line, reexport))

    def export_statement(self, node: Node, scope: tuple[str, ...]) -> None:
        module, line = literal(node.child_by_field_name("source")), node.start_point.row + 1
        if module is not None:
            clause = next((c for c in node.named_children if c.type == "export_clause"), None)
            if clause is None:
                self.facts.imports.append(Import("", module, "*", line, reexport=True))
            else:
                self.named(clause, "export_specifier", module, line, reexport=True)
            return
        is_default = any(child.type == "default" for child in node.children)
        value = node.child_by_field_name("declaration") or node.child_by_field_name("value")
        if is_default and value is not None:
            if value.type in ("call_expression",) and arguments(value):
                inner = arguments(value)[0]  # export default memo(App)
                self.facts.default_export = text_of(inner) if inner.type == "identifier" else None
            elif value.type == "identifier":
                self.facts.default_export = text_of(value)
            else:
                name = text_of(value.child_by_field_name("name"))
                self.facts.default_export = name or "default"
                if not name and value.type in FUNCTIONS | {"class"}:
                    scope = (*scope, "default")
                    self.add_symbol(node, "class" if value.type == "class" else "function", scope)
        for child in node.named_children:
            self.visit(child, scope, node)

    def component_use(self, node: Node, scope: tuple[str, ...]) -> None:
        """<Panel /> runs Panel, so it counts as a call. Lowercase tags are plain HTML."""
        name = text_of(node.child_by_field_name("name"))
        if name[:1].isupper():
            receiver, _, last = name.rpartition(".")
            self.facts.calls.append(Call(last, receiver or None, node.start_point.row + 1, ".".join(scope)))

    def call(self, node: Node, scope: tuple[str, ...]) -> None:
        function = node.child_by_field_name("function") or node.child_by_field_name("constructor")
        args, line, caller = arguments(node), node.start_point.row + 1, ".".join(scope)
        if function is not None and function.type == "import" and args:  # import("./x")
            module = literal(args[0])
            if module:
                self.facts.imports.append(Import("", module, None, line))
            return
        name, receiver = callee(function)
        if not name:
            return
        if name == "require" and receiver is None:
            module = required_module(node)
            if module:
                self.facts.imports.append(Import("", module, None, line))
            return
        self.facts.calls.append(Call(name, receiver, line, caller))
        if receiver in self.servers and args:
            self.server_call(name, receiver, args, line)
        elif node.type == "call_expression" and args:
            self.http_call(name, receiver, args, line, caller)

    def server_call(self, name: str, receiver: str, args: list[Node], line: int) -> None:
        path = literal(args[0])
        if name in HTTP_METHODS | {"all"} and path is not None and len(args) > 1:
            handler = text_of(args[-1]) if args[-1].type in ("identifier", "member_expression") else ""
            method = "ANY" if name == "all" else name.upper()
            self.facts.routes.append(Route(method, path, handler, line, receiver))
        elif name == "use":
            module = required_module(args[-1])
            target = f"require:{module}" if module else text_of(args[-1])
            self.facts.mounts.append(Mount(receiver, target, path or ""))

    def http_call(self, name: str, receiver: str | None, args: list[Node], line: int, caller: str) -> None:
        path = clean_url(literal(args[0]) or "")
        verb = name.lower() if name.lower() in HTTP_METHODS else None
        direct = (name in ("fetch", "axios") and receiver in (None, "window")) or receiver == "axios"
        if not path or not (direct or verb or REQUEST_HELPER.search(name)):
            return
        options = next((arg for arg in args[1:] if arg.type == "object"), None)
        if verb:
            method = verb.upper()
        elif options is not None:
            method = self.method_option(options)
        else:
            method = "GET" if direct and len(args) == 1 else None
        self.facts.http_calls.append(HttpCall(method, path, line, caller, direct))

    @staticmethod
    def method_option(options: Node) -> str | None:
        for pair in options.named_children:
            if pair.type == "spread_element" or pair.type == "shorthand_property_identifier":
                if "method" in text_of(pair) or pair.type == "spread_element":
                    return None  # the method comes from somewhere else
            elif pair.type == "pair" and text_of(pair.child_by_field_name("key")).strip("'\"") == "method":
                value = literal(pair.child_by_field_name("value"))
                return value.upper() if value else None
        return "GET"


def parse_javascript(path: str, text: str, language: str) -> FileFacts:
    visitor = JsVisitor(path, language)
    root = Parser(LANGUAGES[language]).parse(text.encode("utf-8")).root_node
    if root.has_error and language == "javascript":
        # The JavaScript grammar rejects some valid JSX, such as <feMergeNode in="x" />. The TSX one accepts it.
        retry = Parser(LANGUAGES["tsx"]).parse(text.encode("utf-8")).root_node
        root = root if retry.has_error else retry
    if root.has_error:
        visitor.facts.problem = "contains syntax this parser does not understand"
    visitor.visit(root)
    if re.search(r"\b(createRoot|hydrateRoot|ReactDOM\.render)\s*\(", text):
        visitor.facts.entry_point = "starts the React app"
    return visitor.facts
