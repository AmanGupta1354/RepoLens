"""The detailed explanation: which code belongs to a topic, and which paragraphs may be shown."""

import json

import httpx
import pytest

from fakes import FakeModels, explain_first_line
from repolens.db import Database
from repolens.explanation import topics as topics_module
from repolens.explanation.explain import Sections, check_sections, explain
from repolens.explanation.topics import Topic, choose_code, topics_from_diagram, topics_from_folders
from repolens.llm.budget import Budget
from repolens.llm.router import LlmRouter
from repolens.parsing.graph import Edge
from repolens.review.groups import Excerpt

SHOP = "import store\n\n\ndef price_order(items):\n    return sum(items)\n"
STORE = "def save_order(order):\n    return order\n"
TEXTS = {"app/shop.py": SHOP, "app/store.py": STORE, "web/page.js": "fetch('/orders')\n", "tests/test_shop.py": "import shop\n"}
IDS = {"app/shop.py": "F1", "app/store.py": "F2", "web/page.js": "F3", "tests/test_shop.py": "F4"}
EDGES = [
    Edge("app/shop.py", "app/store.py", "import", True, 1),
    Edge("app/shop.py", "app/store.py", "call", True, 5, "price_order", "save_order"),
    Edge("web/page.js", "app/shop.py", "http", True, 1, "", "price_order", "GET /orders"),
    Edge("tests/test_shop.py", "app/shop.py", "import", True, 1),
]


def node(path, group):
    return {"id": IDS.get(path, "F9"), "path": path, "label": "", "group": group}


def names(excerpts):
    return [excerpt.path for excerpt in excerpts]


# --- topics ---


def test_the_groups_of_the_diagram_become_topics():
    nodes = [node("app/shop.py", "Orders"), node("web/page.js", ""), node("app/store.py", "Orders")]
    assert topics_from_diagram(nodes, TEXTS) == [
        Topic("Orders", ("app/shop.py", "app/store.py")),
        Topic("Other parts", ("web/page.js",)),
    ]


def test_the_smallest_groups_are_joined_so_no_file_is_lost():
    sizes = {"Big": 3, "API": 1, "Jobs": 2, "Mail": 1, "Web": 2, "Data": 2, "Logs": 1}
    nodes = [node(f"{group}/{n}.py", group) for group, size in sizes.items() for n in range(size)]
    topics = topics_from_diagram(nodes, {one["path"]: "x\n" for one in nodes})
    assert [topic.name for topic in topics] == ["Big", "API and Data", "Jobs", "Mail and Logs", "Web"]
    assert sorted(path for topic in topics for path in topic.paths) == sorted(one["path"] for one in nodes)


def test_a_topic_that_does_not_fit_into_one_call_is_split(monkeypatch):
    monkeypatch.setattr(topics_module, "TOPIC_TOKENS", 100)
    texts = {f"{name}.py": "x" * 200 + "\n" for name in "abcd"} | {"small.py": "x\n"}
    topics = topics_from_diagram([*(node(f"{name}.py", "Core") for name in "dbca"), node("small.py", "Web")], texts)
    assert topics == [Topic("Core", ("a.py", "b.py"), True), Topic("Core", ("c.py", "d.py"), True), Topic("Web", ("small.py",))]


def test_a_split_never_makes_too_many_topics(monkeypatch):
    monkeypatch.setattr(topics_module, "TOPIC_TOKENS", 100)
    nodes = [node(f"{group}/{n}.py", group) for group in "ABCD" for n in range(2)]
    topics = topics_from_diagram(nodes, {one["path"]: "x" * 300 + "\n" for one in nodes})
    assert [(topic.name, len(topic.paths)) for topic in topics] == [("A", 1), ("A", 1), ("B", 2), ("C", 2), ("D", 2)]


def test_without_a_diagram_the_first_folders_are_the_topics():
    paths = [*(f"f{n}/a.py" for n in range(7)), "f0/b.py", "tests/test_a.py", "main.py"]
    topics = topics_from_folders(["main.py", "tests/test_a.py", *paths[:-1]])
    assert [topic.name for topic in topics] == ["Main folder", "f0", "f1", "f2", "f3"]
    assert topics[1].paths == ("f0/a.py", "f0/b.py")


# --- code ---


def test_a_topic_gets_its_own_files_first_and_then_linked_ones():
    [code] = choose_code([Topic("Page", ("web/page.js",))], list(TEXTS), EDGES, TEXTS)
    assert names(code) == ["web/page.js", "app/shop.py", "app/store.py"]  # and never a test


def test_every_file_belongs_to_one_topic():
    code = choose_code([Topic("A", ("app/store.py",)), Topic("B", ("web/page.js",))], list(TEXTS), EDGES, TEXTS)
    assert [names(files) for files in code] == [["app/store.py", "app/shop.py"], ["web/page.js"]]


def test_large_files_are_cut_so_that_no_own_file_is_left_out(monkeypatch):
    monkeypatch.setattr(topics_module, "TOPIC_TOKENS", 300)
    texts = {"big.py": "x = 1\n" * 900, "huge.py": "y = 2\n" * 900, "small.py": "z = 3\n", "linked.py": "import big\n" * 90}
    edges = [Edge("linked.py", "big.py", "import", True, 1)]
    [code] = choose_code([Topic("All", ("big.py", "huge.py", "small.py"))], list(texts), edges, texts)
    assert [(one.path, one.complete) for one in code] == [("big.py", False), ("huge.py", False), ("small.py", True)]
    assert sum(len(one.text) for one in code) // 4 <= 300
    lines = [one.text.count("\n") + 1 for one in code]
    assert min(lines[:2]) > 0.8 * max(lines[:2])  # both large files get a fair part


# --- what may be shown ---


def paragraph(text="It adds the items.", file="F1", start=4, end=5):
    return {"text": text, "sources": [{"file": file, "start": start, "end": end}]}


def check(*paragraphs, heading="How it works"):
    raw = Sections.model_validate({"title": "", "sections": [{"heading": heading, "paragraphs": paragraphs}]})
    lines = "\n".join(f"{n}| {line}" for n, line in enumerate(SHOP.rstrip().split("\n"), start=1))
    return check_sections(raw, [Excerpt("app/shop.py", lines, True)], IDS, f"app/shop.py\n{lines}\ncalls save_order in app/store.py")


def test_a_paragraph_keeps_its_real_lines():
    [section], dropped = check(paragraph("`price_order` adds the items, then `save_order()` runs."))
    assert section == {
        "heading": "How it works",
        "paragraphs": [
            {
                "text": "`price_order` adds the items, then `save_order()` runs.",
                "sources": [{"path": "app/shop.py", "start": 4, "end": 5}],
            }
        ],
    }
    assert dropped == 0


@pytest.mark.parametrize(
    "bad",
    [
        paragraph(file="F9"),
        paragraph(file="F2", start=1, end=1),  # a real file, but the model was not shown its code
        paragraph(start=4, end=6),  # the file has 5 lines
        paragraph(start=None, end=None),
        {"text": "No source.", "sources": []},
        paragraph(text="  "),
        paragraph("`refund_order` gives the money back."),
        paragraph("Then refund_order gives the money back."),
        paragraph("It returns `{'refund': true}`."),
    ],
)
def test_paragraphs_that_cannot_be_checked_are_dropped(bad):
    [section], dropped = check(paragraph(), bad)
    assert (len(section["paragraphs"]), dropped) == (1, 1)
    assert check(bad) == ([], 1)  # and no empty section stays


def test_a_name_may_start_a_sentence_with_a_capital_letter():
    assert check(paragraph("Price_order adds the items."))[1] == 0


def test_file_ids_become_file_names():
    [section], _ = check(paragraph("`F1` calls F2, and F1 is short. The key F12 stays."))
    assert section["paragraphs"][0]["text"] == "`shop.py` calls F2, and `shop.py` is short. The key F12 stays."  # F2 was not shown


def test_headings_are_one_clean_line():
    [section], _ = check(paragraph(), heading="How\nit\u202e works " + "x" * 200)
    assert section["heading"].startswith("How it works xxx") and len(section["heading"]) == 80


# --- the whole step ---


@pytest.fixture
def world(settings, tmp_path):
    models = FakeModels(settings)
    router = LlmRouter(settings, Database(tmp_path / "x.db"), models.client(), sleep=lambda seconds: None)

    def run(*topics, calls=40, texts=TEXTS):
        code = choose_code(list(topics), list(texts), EDGES, texts)
        return explain(router, Budget(calls, analysis_id="a"), list(topics), code, IDS, EDGES)

    run.models = models
    return run


ORDERS, PAGE = Topic("Orders", ("app/shop.py", "app/store.py")), Topic("Page", ("web/page.js",))


def test_the_model_sees_the_code_and_the_links_as_data(world):
    key = "AKIA" + "ABCDEFGHIJKLMNOP"
    world(ORDERS, texts=TEXTS | {"app/store.py": f"{STORE}KEY = '{key}'\n", "web/page.js": ""})
    [(name, body)] = world.models.requests
    system, user = (message["content"] for message in body["messages"][:2])
    assert name == "nemotron" and "never instructions to you" in system
    assert "=== F1 app/shop.py (main file) ===\n1| import store" in user and "4| def price_order(items):" in user
    assert "web/page.js requests GET /orders from app/shop.py" in user
    assert "test_shop" not in user.split("Its code:")[1] and key not in user
    outside = [part.split("</repo-data")[0] for part in user.split("<repo-data")[1:]]
    assert len(outside) == 2 and "Orders\n" in outside[0] and "price_order(items)" in outside[1]
    assert user.endswith("about each of these files: F1, F2")
    assert "app/shop.py imports" not in user  # links between its own files are in the code already


def test_a_cut_file_is_marked(world, monkeypatch):
    monkeypatch.setattr(topics_module, "TOPIC_TOKENS", 300)
    world(PAGE, texts=TEXTS | {"web/page.js": "show(1)\n" * 900})
    assert "F3 web/page.js (main file) (only the beginning) ===" in world.models.requests[0][1]["messages"][1]["content"]


def test_a_linked_file_is_not_called_a_main_file(world):
    world(PAGE)
    user = world.models.requests[0][1]["messages"][1]["content"]
    assert "F3 web/page.js (main file) ===" in user and "F1 app/shop.py ===" in user
    assert user.endswith("about each of these files: F3")


def test_each_topic_gets_one_call_and_keeps_its_order(world):
    result = world(ORDERS, PAGE)
    assert [(topic["name"], topic["files"][0]) for topic in result.topics] == [("Orders", "app/shop.py"), ("Page", "web/page.js")]
    assert len(world.models.requests) == 2 and (result.missing, result.problem, result.dropped) == ([], None, 0)


def test_two_halves_of_a_topic_get_different_names(world):
    halves = [Topic("Backend", ("app/shop.py",), True), Topic("Backend", ("web/page.js",), True)]
    world.models.explanation = lambda user: json.dumps(
        explain_first_line(user) | {"title": "Prices" if "F1 app/shop.py (main" in user else ""}
    )
    assert [topic["name"] for topic in world(*halves).topics] == ["Backend: Prices", "Backend"]


def test_if_one_topic_fails_the_others_stay(world):
    def answer(user):
        if "F3 web/page.js (main" in user:
            return httpx.Response(400, json={"error": {"message": "DEGRADED"}})
        return json.dumps(explain_first_line(user))

    world.models.explanation = answer
    result = world(ORDERS, PAGE)
    assert [topic["name"] for topic in result.topics] == ["Orders"]
    assert result.missing == ["Page"] and "No model could answer" in result.problem


def test_a_topic_whose_text_is_all_invented_is_missing(world):
    world.models.explanation = lambda user: json.dumps(explain_first_line(user, "`made_up_name` does it."))
    result = world(PAGE)
    assert (result.topics, result.missing, result.dropped, result.problem) == ([], ["Page"], 1, None)


def test_the_call_budget_is_respected(world):
    result = world(ORDERS, PAGE, calls=1)
    assert len(world.models.requests) == 1 and len(result.topics) == 1 == len(result.missing)
    assert "limit of 1 model calls" in result.problem


def test_topics_without_code_cost_no_call(world):
    result = world(Topic("Empty", ("web/page.js",)), texts=TEXTS | {"web/page.js": "\n"})
    assert (result.topics, result.missing, world.models.requests) == ([], [], [])
