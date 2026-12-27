"""Tests for the diagram. An arrow must exist in the code, and a label must never become markup."""

import json
import re
from pathlib import Path

import pytest

from fakes import FakeModels
from repolens.architecture.architect import DiagramRejected, draw_architecture, list_links
from repolens.architecture.compiler import MAX_LABEL, clean, compile_mermaid, escape, short_path
from repolens.architecture.evidence import (
    MAX_ARROWS,
    MAX_EVIDENCE,
    MAX_NODES,
    Arrow,
    Component,
    Connection,
    Node,
    check_components,
    check_connections,
)
from repolens.db import Database
from repolens.llm.budget import Budget
from repolens.llm.router import LlmRouter
from repolens.parsing.graph import Edge
from test_limits import FakeClock

PATHS = {"F1": "app/main.py", "F2": "app/orders.py", "F3": "app/store.py", "F4": "web/api.js", "F5": "tests/test_app.py"}
IDS = {path: file_id for file_id, path in PATHS.items()}
EDGES = [
    Edge("app/main.py", "app/orders.py", "import", True, 1, detail="app.orders"),
    Edge("app/main.py", "app/orders.py", "call", True, 9, "start", "load"),
    Edge("app/orders.py", "app/store.py", "call", False, 20, "load", "Store.fetch_all"),
    Edge("web/api.js", "app/main.py", "http", True, 4, "getOrders", "orders", "GET /orders"),
    Edge("app/store.py", "app/store.py", "call", True, 7, "a", "b"),
    Edge("tests/test_app.py", "app/main.py", "import", True, 1),
]
SAMPLE = Path(__file__).parent / "samples" / "hostile.mmd"


def nodes_for(*ids):
    return check_components([Component(file=i, label=i, group="Core") for i in ids], PATHS)


def arrows_for(*pairs, nodes=("F1", "F2", "F3", "F4")):
    connections = [Connection(source=a, target=b, label="uses") for a, b in pairs]
    return check_connections(connections, nodes_for(*nodes), PATHS, EDGES)


def test_invented_and_repeated_files_are_not_drawn():
    assert [node.path for node in nodes_for("F1", "F99", "app/orders.py", "F1", "made/up.py")] == [
        "app/main.py",
        "app/orders.py",
    ]


@pytest.mark.parametrize(
    "pair",
    [
        ("F1", "F3"),  # both files are real, but nothing links them
        ("F2", "F1"),  # the link exists only the other way round
        ("F3", "F3"),  # a file that calls itself is not a connection
        ("F1", "F99"),  # no such file
    ],
)
def test_arrows_that_the_code_does_not_contain_are_dropped(pair):
    arrows, not_in_code, without_box = arrows_for(pair)
    assert arrows == [] and len(not_in_code) == 1 and without_box == []


@pytest.mark.parametrize("boxes", [("F1", "F3"), ("F2", "F3")])
def test_a_real_arrow_without_both_boxes_is_left_out_but_not_called_invented(boxes):
    assert arrows_for(("F1", "F2"), nodes=boxes) == ([], [], ["app/main.py -> app/orders.py"])


def test_certain_links_are_solid_and_guesses_are_dashed():
    arrows, *dropped = arrows_for(("F1", "F2"), ("F2", "F3"), ("F4", "F1"), ("F1", "F2"))
    assert [(a.source, a.target, a.exact) for a in arrows] == [("F1", "F2", True), ("F2", "F3", False), ("F4", "F1", True)]
    assert dropped == [[], []]  # the repeated arrow is drawn once
    text = compile_mermaid(nodes_for("F1", "F2", "F3", "F4"), arrows)
    assert 'F1 -->|"uses"| F2' in text and 'F2 -.->|"uses"| F3' in text


def test_the_clearest_evidence_comes_first():
    evidence = arrows_for(("F1", "F2"))[0][0].evidence
    assert [(e.kind, e.line) for e in evidence] == [("call", 9), ("import", 1)]


def test_a_line_is_shown_once():
    edges = [
        Edge("web/api.js", "app/main.py", "http", False, 4, "get", "a", "GET /orders"),
        Edge("web/api.js", "app/main.py", "http", False, 4, "get", "b", "POST /orders"),
        Edge("web/api.js", "app/main.py", "http", False, 7, "add", "b", "POST /orders"),
    ]
    arrows, *_ = check_connections([Connection(source="F4", target="F1")], nodes_for("F1", "F4"), PATHS, edges)
    assert [(e.line, e.detail) for e in arrows[0].evidence] == [(4, "GET /orders"), (7, "POST /orders")]


def test_one_certain_link_makes_the_arrow_solid():
    edges = [Edge("app/main.py", "app/store.py", "call", False, 3), Edge("app/main.py", "app/store.py", "import", True, 1)]
    arrows, *_ = check_connections([Connection(source="F1", target="F3")], nodes_for("F1", "F3"), PATHS, edges)
    assert arrows[0].exact and arrows[0].evidence[0].kind == "import"


def test_the_diagram_has_a_size_limit():
    paths = {f"F{i}": f"{i}.py" for i in range(60)}
    edges = [Edge("0.py", f"{i}.py", "call", True, line) for i in range(1, 60) for line in range(1, 6)]
    nodes = check_components([Component(file=i, label="x", group="y") for i in paths], paths)
    assert len(nodes) == MAX_NODES
    everything = [Node(i, path, "x", "y") for i, path in paths.items()]
    arrows, *_ = check_connections([Connection(source="F0", target=i) for i in paths if i != "F0"], everything, paths, edges)
    assert len(arrows) == MAX_ARROWS and all(len(a.evidence) == MAX_EVIDENCE for a in arrows)


HOSTILE = [
    Node("F1", 'src/<img src=x onerror=alert(1)>.py', '"] --> F9["<script>alert(1)</script>', 'Core"]\nend\nclick F1 "javascript:alert(1)"'),
    Node("F2", "src/#quot;.py", "`**bold**` %%{init: {'securityLevel': 'loose'}}%%", 'Core"]\nend\nclick F1 "javascript:alert(1)"'),
    Node("F3", "src/ok.py", "\u202egnp.exe\u200b\x00", "end"),
    Node("F4", "src/end.py", "", "end"),
    Node("F5", "alone.py", "Alone", "One file"),
]  # fmt: skip
HOSTILE_ARROWS = [
    Arrow("F1", "F2", 'a"| F2\nF2 --> F3\nstyle F1 fill:url(//x)', True, ()),
    Arrow("F2", "F3", "x --> y; z", False, ()),
]


def test_hostile_labels_stay_labels():
    """The frontend tests draw this same file with the real Mermaid."""
    text = compile_mermaid(HOSTILE, HOSTILE_ARROWS)
    assert text == SAMPLE.read_text(encoding="utf-8")
    quoted = re.findall(r'"([^"]*)"', text)
    assert len(quoted) == 2 + 5 + 2  # groups, boxes and arrows: a group of one file gets no frame
    for label in quoted:
        assert re.fullmatch(r"(?:\w|[ .\-/…]|#\d+;|<br/>)*", label), label
    outside = re.sub(r'"[^"]*"', '""', text)
    assert not re.search(r"click|style|init|script|%%|http|javascript", outside)


def test_escape_and_clean():
    assert escape('a"b<c>&#;|`') == "a#34;b#60;c#62;#38;#35;#59;#124;#96;"
    assert escape("Überblick 数据 a_b/c-d.py") == "Überblick 数据 a_b/c-d.py"
    assert clean("  two\n\tlines \u202e") == "two lines"
    assert len(clean("x" * 200)) == MAX_LABEL
    assert short_path("a/b/c/d.py") == "c/d.py"
    assert len(short_path("x" * 90 + "/main.py")) == MAX_LABEL and short_path("x" * 90 + "/main.py").endswith("/main.py")


def test_only_links_between_real_code_files_are_offered():
    assert list_links(IDS, EDGES).split("\n") == [
        "F1 -> F2: calls load, imports it",
        "F2 -> F3: calls Store.fetch_all",
        "F4 -> F1: requests GET /orders",
    ]
    many = [Edge("app/main.py", "app/orders.py", "call", True, i, "", "f" * 200 + str(i)) for i in range(9)]
    assert list_links(IDS, many).count("calls") == 3
    assert list_links(IDS, []) == ""


@pytest.fixture
def models(settings):
    return FakeModels(settings)


@pytest.fixture
def draw(settings, models, tmp_path):
    clock = FakeClock()
    router = LlmRouter(settings, Database(tmp_path / "test.db"), models.client(), clock, clock.sleep)
    return lambda: draw_architecture(router, Budget(5), "F1 app/main.py", list_links(IDS, EDGES), IDS, EDGES)


def proposal(*connections):
    components = [{"file": i, "label": f"Part\n{i}", "group": "Core"} for i in ("F1", "F2", "F3", "F42")]
    return json.dumps({"components": components, "connections": [{"source": a, "target": b} for a, b in connections]})


def test_the_diagram_keeps_what_is_real_and_counts_the_rest(draw, models, caplog):
    models.architecture = lambda user: proposal(("F1", "F2"), ("F1", "F3"), ("F42", "F1"), ("F4", "F1"))
    diagram, not_in_code, without_box = draw()
    assert (not_in_code, without_box) == (2, 1)
    assert "Dropped 2 arrows not in the code: app/main.py -> app/store.py" in caplog.text
    # F3 is a real file, but its only arrow was invented, so it is not drawn either.
    assert [(n["id"], n["path"], n["label"]) for n in diagram["nodes"]] == [
        ("F1", "app/main.py", "Part F1"),
        ("F2", "app/orders.py", "Part F2"),
    ]
    assert [(a["source"], a["target"]) for a in diagram["arrows"]] == [("F1", "F2")]
    place = diagram["arrows"][0]["evidence"][0]
    assert (place["src"], place["line"], place["kind"], place["dst_symbol"]) == ("app/main.py", 9, "call", "load")
    assert "F42" not in diagram["mermaid"]


def test_a_diagram_of_inventions_is_refused(draw, models):
    models.architecture = lambda user: proposal(("F1", "F3"))
    with pytest.raises(DiagramRejected):
        draw()


def test_the_model_sees_the_repository_only_as_data(draw, models):
    draw()
    system, user = (message["content"] for message in models.requests[0][1]["messages"])
    assert "app/main.py" not in system and "F4 -> F1: requests GET /orders" in user
    assert user.count("<repo-data id=") == 2 and user.rstrip().endswith("for the diagram.")
