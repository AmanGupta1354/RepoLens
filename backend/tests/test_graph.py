import pytest

from repolens.parsing.graph import GraphBuilder, is_test, match_url, rank_files, sensitive_reason
from repolens.parsing.parse import parse_file
from repolens.parsing.repo_map import build_repo_map
from repolens.tokens import estimate_tokens

REPO = {
    "backend/app/main.py": (
        "from app.routers import users\nfrom app.routers.notes import router as notes_router\n"
        'app = FastAPI()\napp.include_router(users.router, prefix="/api")\napp.include_router(notes_router)\n'
    ),
    "backend/app/__init__.py": "",
    "backend/app/routers/__init__.py": "",
    "backend/app/routers/users.py": (
        "from app.core import Store\nfrom ..core import tools\nimport logging\n"
        'router = APIRouter(prefix="/users")\n\n@router.get("/{user_id}")\ndef get_user(user_id):\n'
        "    logging.info(1)\n    return tools.load_user(user_id)\n\n"
        '@router.post("")\ndef add_user(store):\n    helper()\n    store.persist_user()\n    store.get()\n\n'
        "def helper():\n    return Store.build()\n"
    ),
    "backend/app/routers/notes.py": 'router = APIRouter()\n@router.get("/notes")\ndef notes(): pass\n',
    "backend/app/core/__init__.py": "from .store import Store\n",
    "backend/app/core/store.py": (
        "class Store:\n    def build(cls):\n        return cls.persist_user()\n"
        "    def persist_user(self):\n        pass\n    def get(self):\n        pass\n"
    ),
    "backend/app/core/tools.py": "def load_user(i):\n    return i\n",
    "backend/tests/test_users.py": "from app.core.tools import load_user\ndef test_it():\n    load_user(1)\n",
    "web/src/api.js": (
        "export const getUser = (id) => fetch(`${BASE}/api/users/${id}`)\n"
        "export const addUser = (u) => request('/users', { method: 'POST' })\n"
        "export const lost = () => fetch('/api/missing')\n"
    ),
    "web/src/App.jsx": "import { getUser } from '@/api'\nimport Card from './Card'\nexport default function App() { getUser(1); return <Card/> }\n",
    "web/src/Card.tsx": "const Card = () => <p/>\nexport default Card\n",
    "web/tsconfig.json": '{\n  /* Path "aliases" */ // shortcut\n  "compilerOptions": { "paths": { "@/*": ["./src/*"], } }\n}',
}


@pytest.fixture(scope="module")
def graph():
    facts = {path: f for path, text in REPO.items() if (f := parse_file(path, text))}
    edges, routes = GraphBuilder(facts, REPO).build()
    return facts, edges, routes


def find(edges, kind, src, dst):
    return [e for e in edges if e.kind == kind and e.src.endswith(src) and e.dst.endswith(dst)]


def test_imports_resolve_to_files(graph):
    _, edges, _ = graph
    assert find(edges, "import", "main.py", "routers/users.py")
    assert find(edges, "import", "users.py", "core/tools.py")  # relative import
    assert find(edges, "import", "test_users.py", "core/tools.py")
    assert find(edges, "import", "App.jsx", "src/api.js")  # "@/" shortcut
    assert find(edges, "import", "App.jsx", "Card.tsx")
    assert not [e for e in edges if e.detail == "logging"]


def test_calls_are_exact_or_ambiguous(graph):
    _, edges, _ = graph

    def call(src, dst_symbol):
        return [e for e in edges if e.kind == "call" and e.src.endswith(src) and e.dst_symbol == dst_symbol]

    load = call("users.py", "load_user")[0]
    assert (load.exact, load.src_symbol, load.line) == (True, "get_user", 9)
    build = call("users.py", "Store.build")[0]  # Store arrives through core/__init__.py
    assert build.exact and build.dst.endswith("core/store.py")
    assert call("users.py", "helper")[0].exact
    assert call("store.py", "Store.persist_user")[0].exact  # cls.persist_user()
    assert call("users.py", "Store.persist_user")[0].exact is False  # type of "store" is unknown
    assert not call("users.py", "Store.get")  # too common a name to guess
    assert call("App.jsx", "getUser")[0].exact
    assert call("App.jsx", "Card")[0].exact


def test_routes_include_every_prefix(graph):
    _, _, routes = graph
    assert {(r.method, r.url, r.handler) for r in routes} == {
        ("GET", "/api/users/{user_id}", "get_user"),
        ("POST", "/api/users", "add_user"),
        ("GET", "/notes", "notes"),
    }


def test_http_calls_link_frontend_to_backend(graph):
    _, edges, _ = graph
    links = {e.detail: e for e in find(edges, "http", "api.js", "users.py")}
    assert links["GET /api/users/{user_id}"].exact is True
    assert links["POST /api/users"].exact is False  # own helper, and only the ending matches
    assert len(links) == 2  # /api/missing has no route, so there is no edge


def test_match_url():
    assert match_url("/api/users/{}", "/api/users/{id}") == "full"
    assert match_url("/api/users/7", "/api/users/:id") == "full"
    assert match_url("/users", "/api/users") == "ending"
    assert match_url("/api/users", "/users") is None
    assert match_url("/api/{}", "/api/users") is None
    assert match_url("/orders", "/api/users") is None


def test_ranking_boosts_and_explains(graph):
    facts, edges, _ = graph
    ranked = {r.path: r for r in rank_files(facts, edges)}
    assert "entry point: creates the FastAPI app" in ranked["backend/app/main.py"].reasons
    assert "handles HTTP requests" in ranked["backend/app/routers/users.py"].reasons
    assert ranked["backend/tests/test_users.py"].reasons == ["test file"]
    assert ranked["backend/app/core/tools.py"].score > ranked["backend/tests/test_users.py"].score
    assert [r.path for r in rank_files(facts, edges)] == [r.path for r in rank_files(facts, edges)]


def test_is_test():
    assert is_test("tests/a.py") and is_test("a/test_b.py") and is_test("src/App.test.jsx")
    assert not is_test("app/latest.py") and not is_test("app/contest/x.py")


def test_repo_map_stays_in_budget_and_uses_ids(graph):
    facts, edges, routes = graph
    ranked = rank_files(facts, edges)
    full = build_repo_map(ranked, facts, edges, routes)
    assert full.startswith("F1 ")
    assert "routes: GET /api/users/{user_id}, POST /api/users" in full
    assert "load_user:1-2" in full
    small = build_repo_map(ranked, facts, edges, routes, max_tokens=150)
    assert estimate_tokens(small) <= 150
    assert "less important files are not shown" in small


def test_empty_repo_has_no_ranking():
    assert rank_files({}, []) == []


def test_only_real_risky_calls_count_as_security_sensitive():
    assert sensitive_reason(parse_file("a.py", "import re\nre.compile('x')\njson.loads(x)\n")) is None
    assert sensitive_reason(parse_file("a.py", "exec(code)\npickle.loads(x)\n")) == "calls exec, loads"
    assert sensitive_reason(parse_file("a.js", "pattern.exec(text)\n")) is None
