from repolens.parsing.model import clean_url
from repolens.parsing.parse import parse_file

PYTHON = '''import os
import numpy as np
from app.core import tools, helpers as h
from .local import *

router = APIRouter(prefix="/users")


class Store(Base):
    """Doc."""

    @property
    def size(self):
        return len(self.items)

    def save(self, item):
        def check():
            return h.valid(item)
        self.size()
        return check()


@router.post(
    "/{user_id}/notes",
)
async def add_note(user_id: int):
    return tools.write(user_id)


app.include_router(router, prefix="/api")

if __name__ == "__main__":
    requests.get(f"https://x.com/api/users/{uid}?a=1")
'''


def ranges(facts):
    return {s.qualname: (s.kind, s.start, s.end) for s in facts.symbols}


def test_python_symbols_have_exact_lines():
    assert ranges(parse_file("a.py", PYTHON)) == {
        "Store": ("class", 9, 20),
        "Store.size": ("method", 12, 14),  # includes the decorator
        "Store.save": ("method", 16, 20),
        "Store.save.check": ("function", 17, 18),
        "add_note": ("function", 23, 27),
    }


def test_python_imports_calls_routes_and_entry():
    facts = parse_file("a.py", PYTHON)
    assert [(i.local, i.module, i.name) for i in facts.imports] == [
        ("os", "os", None),
        ("np", "numpy", None),
        ("tools", "app.core", "tools"),
        ("h", "app.core", "helpers"),
        ("", ".local", "*"),
    ]
    calls = {(c.receiver, c.name, c.line, c.caller) for c in facts.calls}
    assert ("h", "valid", 18, "Store.save.check") in calls
    assert ("self", "size", 19, "Store.save") in calls
    assert ("tools", "write", 27, "add_note") in calls
    route = facts.routes[0]
    assert (route.method, route.path, route.handler, route.owner) == ("POST", "/{user_id}/notes", "add_note", "router")
    assert facts.router_prefixes == {"router": "/users"}
    assert (facts.mounts[0].owner, facts.mounts[0].target, facts.mounts[0].prefix) == ("app", "router", "/api")
    assert facts.entry_point == "runs as a script"
    http = facts.http_calls[0]
    assert (http.method, http.path, http.direct) == ("GET", "/api/users/{}", True)


def test_flask_routes_can_have_several_methods():
    facts = parse_file("a.py", 'app = Flask(__name__)\n@app.route("/x", methods=["GET", "POST"])\ndef x(): pass\n')
    assert [r.method for r in facts.routes] == ["GET", "POST"]
    assert facts.entry_point == "creates the Flask app"


JSX = """import React, { useState as state } from 'react'
import * as api from './api'
import Panel from './Panel.jsx'
export { helper } from './helper'

export const load = async (id) => {
  const res = await fetch(`${BASE}/api/users/${id}`, { method: 'POST' })
  return api.parse(res)
}

const Card = memo(function Card() {
  return <Panel title="x"><div /></Panel>
})

export default function App() {
  const onClick = () => load(1)
  return <Card onClick={onClick} />
}

class Box {
  open = () => this.close()
  close() {}
}
"""


def test_jsx_symbols_have_exact_lines():
    assert ranges(parse_file("a.jsx", JSX)) == {
        "load": ("function", 6, 9),
        "Card": ("function", 11, 13),
        "App": ("function", 15, 18),
        "App.onClick": ("function", 16, 16),
        "Box": ("class", 20, 23),
        "Box.open": ("method", 21, 21),
        "Box.close": ("method", 22, 22),
    }


def test_jsx_imports_calls_and_requests():
    facts = parse_file("a.jsx", JSX)
    assert [(i.local, i.module, i.name, i.reexport) for i in facts.imports] == [
        ("React", "react", "default", False),
        ("state", "react", "useState", False),
        ("api", "./api", None, False),
        ("Panel", "./Panel.jsx", "default", False),
        ("helper", "./helper", "helper", True),
    ]
    calls = {(c.receiver, c.name, c.caller) for c in facts.calls}
    assert {("api", "parse", "load"), (None, "Panel", "Card"), (None, "Card", "App"), ("this", "close", "Box.open")} <= calls
    assert (None, "div", "Card") not in calls
    http = facts.http_calls[0]
    assert (http.method, http.path, http.direct, http.line) == ("POST", "/api/users/{}", True, 7)
    assert facts.default_export == "App"


def test_typescript_and_tsx():
    code = "export interface User { id: number }\nexport type Id = string\nenum Role { A }\nabstract class Repo<T> { get(id: Id): T | null { return null } }\n"
    assert {k: v[0] for k, v in ranges(parse_file("a.ts", code)).items()} == {
        "User": "interface", "Id": "type", "Role": "enum", "Repo": "class", "Repo.get": "method",
    }  # fmt: skip
    tsx = parse_file("a.tsx", "export const A = ({ x }: Props) => <B<string> x={x} />\n")
    assert [s.name for s in tsx.symbols] == ["A"]
    assert tsx.problem is None


def test_express_routes_mounts_and_commonjs():
    code = """const express = require('express')
const { find, save: store } = require('./db')
const app = express()
app.use('/api/users', require('./routes/users'))
app.get('/health', (req, res) => res.send('ok'))
app.post('/x', handlers.create)
"""
    facts = parse_file("server.js", code)
    assert [(r.method, r.path, r.handler) for r in facts.routes] == [("GET", "/health", ""), ("POST", "/x", "handlers.create")]
    assert (facts.mounts[0].target, facts.mounts[0].prefix) == ("require:./routes/users", "/api/users")
    assert ("store", "./db", "save") in [(i.local, i.module, i.name) for i in facts.imports]
    assert facts.http_calls == []
    assert facts.entry_point == "creates the express app"


def test_project_request_helpers_are_marked_indirect():
    facts = parse_file("a.js", "apiRequest('/upload', options)\nnavigate('/login')\nclient.get('/items')\n")
    assert [(h.method, h.path, h.direct) for h in facts.http_calls] == [(None, "/upload", False), ("GET", "/items", False)]


def test_broken_and_unsupported_files():
    broken = parse_file("a.py", "def ok():\n    pass\n\ndef broken(:\n")
    assert broken.problem and "ok" in [s.name for s in broken.symbols]
    assert parse_file("README.md", "# hi") is None
    assert parse_file("deep.js", "x = " + "(" * 20000 + "1" + ")" * 20000).problem


def test_jsx_attributes_named_like_keywords():
    facts = parse_file("a.jsx", 'const Glow = () => (\n  <filter><feMergeNode in="blur" /></filter>\n)\n')
    assert facts.problem is None
    assert ranges(facts) == {"Glow": ("function", 1, 3)}


def test_lines_are_right_after_non_ascii_text():
    facts = parse_file("a.py", 'x = "नमस्ते 🎉"\n\ndef after():\n    pass\n')
    assert ranges(facts) == {"after": ("function", 3, 4)}


def test_clean_url():
    assert clean_url("http://localhost:8000/api/x?y=1") == "/api/x"
    assert clean_url("{}{}") is None
    assert clean_url("not a path") is None
