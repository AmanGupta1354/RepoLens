"""Tests for splitting code, searching by words and meaning, and choosing what the chat model sees."""

import httpx
import pytest

from fakes import FakeModels
from repolens.db import Database
from repolens.ingest.git_fetch import SourceFile
from repolens.llm.budget import Budget, BudgetExhausted
from repolens.llm.router import AllModelsFailed, Document, LlmRouter
from repolens.parsing.graph import GraphBuilder, rank_files
from repolens.parsing.parse import parse_file
from repolens.pipeline.save import save_facts, save_files, save_graph
from repolens.search.chunks import MAX_CHUNK_TOKENS, chunk_file
from repolens.search.index import index_meaning, index_words
from repolens.search.keyword import key_words, search_words
from repolens.search.retrieve import Retriever, merge_rankings, numbered
from repolens.search.vectors import VectorStore
from repolens.tokens import estimate_tokens
from test_limits import FakeClock

# --- splitting ---


def chunks_of(path, text):
    facts = parse_file(path, text)
    return chunk_file(path, text, facts.symbols if facts else None)


def spans(chunks):
    return [(c.symbol, c.start, c.end) for c in chunks]


def test_each_function_is_one_piece():
    text = "import os\n\n\ndef first():\n    return 1\n\n\n@cached\ndef second():\n    return 2\n"
    found = chunks_of("a.py", text)
    assert spans(found) == [("", 1, 3), ("first", 4, 5), ("second", 8, 10)]
    assert found[1].text == "def first():\n    return 1"


def test_a_big_class_is_opened_into_methods_and_every_line_is_kept_once():
    methods = "".join(f"    def m{i}(self):\n" + f"        value = {i} + 1\n" * 40 for i in range(6))
    text = "class Big:\n    limit = 5\n\n" + methods
    found = chunks_of("big.py", text)
    assert [c.symbol for c in found] == ["Big"] + [f"Big.m{i}" for i in range(6)]
    covered = [n for c in found for n in range(c.start, c.end + 1)]
    assert covered == list(range(1, text.count("\n") + 1))


def test_a_huge_function_is_cut_between_statements():
    body = "".join(f"    if x == {i}:\n        do_something_long_enough({i})\n        and_then_more({i})\n" for i in range(200))
    found = chunks_of("huge.py", f"def huge(x):\n{body}")
    assert len(found) > 3 and {c.symbol for c in found} == {"huge"}
    assert all(estimate_tokens(c.text) <= MAX_CHUNK_TOKENS + 5 for c in found)
    assert all(c.text.startswith("    if x ==") for c in found[1:])


def test_documents_split_at_headings_but_not_at_comments_in_code():
    text = "# App\nHello\n\n## Setup\n```\n# not a heading\nrun it\n```\n## Use\nClick\n"
    assert spans(chunks_of("README.md", text)) == [("App", 1, 3), ("Setup", 4, 8), ("Use", 9, 10)]


def test_one_enormous_line_does_not_become_an_enormous_piece():
    found = chunks_of("data.json", '{"a": "' + "x" * 500_000 + '"}')
    assert len(found) == 1 and estimate_tokens(found[0].text) <= MAX_CHUNK_TOKENS


# --- searching ---

CODE = {
    "app/auth.py": "from app.store import load_user\n\n\ndef check_password(name, given):\n    user = load_user(name)\n"
    "    return user.password == given\n",
    "app/store.py": "def load_user(name):\n    return TABLE[name]\n\n\ndef unrelated():\n    return 'weather'\n",
    "app/billing.py": "def sendInvoice(total):\n    return post('/invoice', total)\n",
    "README.md": "# Demo\nA small demo.\n",
}


class Library:
    """A small indexed repository."""

    def __init__(self, settings, folder, down=()):
        self.db = Database(folder / "test.db")
        self.models, self.clock = FakeModels(settings), FakeClock()
        self.models.down = set(down)
        self.router = LlmRouter(settings, self.db, self.models.client(), self.clock, self.clock.sleep)
        self.vectors = VectorStore(folder / "chroma")
        self.retriever = Retriever(self.db, self.router, self.vectors)
        self.budget = Budget(100, analysis_id="one", clock=self.clock)
        self.chunks = {}

    def add(self, analysis_id, code):
        self.db.create_analysis(analysis_id, "o", "r", "a" * 40, "hash", [])
        save_files(self.db, analysis_id, [SourceFile(p, len(t), t) for p, t in code.items()])
        facts = {p: f for p, t in code.items() if (f := parse_file(p, t))}
        save_facts(self.db, analysis_id, facts)
        edges, routes = GraphBuilder(facts, code).build()
        ranked = rank_files(facts, edges)
        save_graph(self.db, analysis_id, edges, routes, ranked)
        self.chunks[analysis_id] = index_words(self.db, analysis_id, "a" * 40, code, facts, [r.path for r in ranked])

    def embed(self, analysis_id="one"):
        return index_meaning(
            self.db, self.router, self.vectors, self.budget, analysis_id, self.chunks[analysis_id]
        )

    def names(self, ids):
        found = self.retriever.load(ids)
        return [found[i].symbol or found[i].path for i in ids]


@pytest.fixture
def library(settings, tmp_path):
    library = Library(settings, tmp_path)
    library.add("one", CODE)
    return library


def test_words_are_split_like_code():
    assert key_words("How does sendInvoice use load_user?") == ["send", "invoice", "load", "user"]


@pytest.mark.parametrize("question", ['"', "a AND OR NOT (", "name:x* ^", "what is the", "", "path NEAR/2 body"])
def test_no_question_can_break_the_search(library, question):
    search_words(library.db, "one", question, 5)


def test_words_find_functions_by_part_of_their_name(library):
    assert library.names(search_words(library.db, "one", "where are invoices sent?", 5))[0] == "sendInvoice"


def test_results_come_only_from_the_same_analysis(library):
    library.add("two", {"other.py": "def check_password():\n    return 'password'\n"})
    found = library.retriever.load(search_words(library.db, "one", "check password", 10))
    assert {c.path for c in found.values()} <= set(CODE)


def test_merging_prefers_what_both_searches_found():
    assert merge_rankings([[1, 2, 3], [4, 2, 5]])[0] == 2
    assert merge_rankings([[1, 2], []]) == [1, 2]


def test_retrieval_adds_the_function_that_the_result_calls(library):
    found = library.retriever.find("one", "check password", library.budget, 3000)
    names = [c.symbol for c in found]
    assert names[0] == "check_password" and "load_user" in names


def test_retrieval_stays_within_its_token_limit(library):
    found = library.retriever.find("one", "password user invoice weather", library.budget, 80)
    assert found and sum(estimate_tokens(numbered(c)) + 20 for c in found) <= 80


def test_lines_are_numbered_from_the_real_start(library):
    chunk = next(c for _, c in library.chunks["one"] if c.symbol == "check_password")
    assert numbered(chunk).split("\n")[0] == "4| def check_password(name, given):"


# --- vectors: one index, one model ---


def test_meaning_finds_what_words_miss(library):
    assert library.embed()[2] is None
    chunk_ids = library.retriever.search_meaning("one", "weather weather weather", library.budget)
    assert library.names(chunk_ids)[0] == "unrelated"


def test_the_next_model_is_used_only_before_the_index_has_started(settings, tmp_path):
    library = Library(settings, tmp_path, down={"nemotron_embed"})
    library.add("one", CODE)
    done, wanted, problem = library.embed()
    assert done == wanted and problem is None
    assert library.db.artifact("one", "embedding_model") == "gemini_embed"


def test_a_model_that_stops_halfway_is_not_replaced(library, monkeypatch):
    monkeypatch.setattr("repolens.llm.router.EMBED_BATCH", 2)
    batches = library.router.embed_documents([Document("t", f"text {i}") for i in range(6)], library.budget)
    assert next(batches)[0] == "nemotron_embed"
    library.models.down = {"nemotron_embed"}
    assert list(batches) == []
    assert {name for name, _ in library.models.requests} == {"nemotron_embed"}


def test_a_stopped_index_reports_what_is_missing(library, monkeypatch):
    monkeypatch.setattr("repolens.llm.router.EMBED_BATCH", 2)
    library.budget = Budget(1, clock=library.clock)
    done, wanted, problem = library.embed()
    assert (done, wanted) == (2, len(library.chunks["one"])) and "limit" in problem
    assert library.retriever.search_meaning("one", "password", Budget(5)) != []  # the first part is usable


def test_when_the_index_model_is_down_only_words_are_used(library):
    library.embed()
    library.models.down, library.models.requests = {"nemotron_embed"}, []
    found = library.retriever.find("one", "check password", library.budget, 3000)
    assert found[0].symbol == "check_password"
    assert {name for name, _ in library.models.requests} == {"nemotron_embed"}  # no other model was tried


def test_no_embedding_model_at_all(settings, tmp_path):
    library = Library(settings, tmp_path, down={"nemotron_embed", "gemini_embed"})
    library.add("one", CODE)
    with pytest.raises(AllModelsFailed):
        library.embed()
    assert library.retriever.find("one", "check password", library.budget, 3000)[0].symbol == "check_password"


def test_questions_and_code_are_embedded_with_their_own_format(settings, tmp_path):
    library = Library(settings, tmp_path, down={"nemotron_embed"})
    library.add("one", CODE)
    library.embed()
    library.retriever.search_meaning("one", "where is it?", library.budget)
    sent = [body["input"] for name, body in library.models.requests if name == "gemini_embed"]
    assert any(text.startswith("title: app/auth.py check_password | text: def check") for text in sent[0])
    assert sent[-1] == ["task: code retrieval | query: where is it?"]


def test_gemini_embeds_only_the_most_important_pieces(settings, tmp_path, monkeypatch):
    monkeypatch.setattr(settings.config.models["gemini_embed"], "max_texts", 2)
    library = Library(settings, tmp_path, down={"nemotron_embed"})
    library.add("one", CODE)
    assert library.embed() == (2, 2, None)
    sent = [body["input"] for name, body in library.models.requests if name == "gemini_embed"]
    assert len(sent[0]) == 2 and "README.md" in sent[0][0]


def test_every_text_counts_against_the_gemini_limit(settings, tmp_path):
    library = Library(settings, tmp_path, down={"nemotron_embed"})
    documents = [Document("", f"text number {i}") for i in range(150)]
    list(library.router.embed_documents(documents, Budget(100, clock=library.clock)))
    assert sum(library.clock.waits) >= 59  # 100 texts a minute, so the last 50 had to wait
    day = library.router.limiter.day("gemini_embed")
    assert library.db.usage(day, "model:gemini-embedding-2")[0] == 150


def test_vectors_stay_with_their_own_text(library):
    documents = [Document("", "password"), Document("", "invoice"), Document("", "weather")]
    [(_, _, vectors)] = library.router.embed_documents(documents, library.budget)
    assert vectors == [[2.0, 1.0, 1.0], [1.0, 2.0, 1.0], [1.0, 1.0, 2.0]]


def test_a_missing_vector_is_a_failure_not_a_mix_up(library, monkeypatch):
    whole = library.models.answer

    def one_short(request):
        body = whole(request).json()
        return httpx.Response(200, json=body | {"data": body["data"][1:]})

    for client in library.router.clients.values():
        monkeypatch.setattr(client._client, "_transport", httpx.MockTransport(one_short))
    with pytest.raises(AllModelsFailed, match="do not match the texts"):
        list(library.router.embed_documents([Document("", "a"), Document("", "b")], library.budget))


def test_the_same_text_is_embedded_once(library):
    documents = [Document("a", "same"), Document("a", "same")]
    list(library.router.embed_documents(documents, library.budget))
    list(library.router.embed_documents(documents, library.budget))
    assert [len(body["input"]) for _, body in library.models.requests] == [1]


def test_the_time_limit_stops_new_calls():
    clock = FakeClock()
    budget = Budget(40, max_seconds=600, clock=clock)
    assert budget.take("kimi")
    clock.sleep(601)
    with pytest.raises(BudgetExhausted, match="time limit"):
        budget.take("kimi")
