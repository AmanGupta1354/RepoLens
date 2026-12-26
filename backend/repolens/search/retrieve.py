"""Chooses which code to show the chat model for one question.

1. Search by words and by meaning, and merge the two lists.
2. Follow the dependency graph from the best results to the code that calls them or that they call.
3. Take as much as fits in the token limit.
"""

import logging
from collections import defaultdict

from repolens.db import Database
from repolens.llm.budget import Budget, BudgetExhausted
from repolens.llm.router import LlmRouter, ModelFailed
from repolens.search.chunks import Chunk
from repolens.search.keyword import search_words
from repolens.search.vectors import VectorStore
from repolens.tokens import estimate_tokens

log = logging.getLogger("repolens.search")

RESULTS_PER_SEARCH = 15
FOLLOW_TOP = 4  # how many results to follow through the graph
SHARE_FOR_RESULTS = 0.65  # the rest of the space is for their neighbours
RANK_CONSTANT = 60  # the usual value for reciprocal rank fusion


def merge_rankings(rankings: list[list[int]]) -> list[int]:
    """Reciprocal rank fusion: a result scores 1/(60 + place) in each list it appears in.

    It needs only the order, so word scores and vector distances never have to be compared.
    """
    scores: dict[int, float] = defaultdict(float)
    for ranking in rankings:
        for place, item in enumerate(ranking, start=1):
            scores[item] += 1 / (RANK_CONSTANT + place)
    return sorted(scores, key=lambda item: -scores[item])


def numbered(chunk: Chunk) -> str:
    """The form the model sees. Line numbers in front make its citations exact."""
    return "\n".join(f"{n}| {line}" for n, line in enumerate(chunk.text.split("\n"), start=chunk.start))


class Retriever:
    def __init__(self, db: Database, router: LlmRouter, vectors: VectorStore):
        self.db, self.router, self.vectors = db, router, vectors

    def find(self, analysis_id: str, question: str, budget: Budget, max_tokens: int) -> list[Chunk]:
        ranked = self.search(analysis_id, question, budget)
        neighbours = [n for n in self.neighbours(analysis_id, ranked[:FOLLOW_TOP]) if n not in ranked[:FOLLOW_TOP]]
        chunks = self.load(ranked + neighbours)

        chosen, used = [], 0
        for ids, limit in (
            (ranked, max_tokens * SHARE_FOR_RESULTS),
            (neighbours, max_tokens),
            (ranked, max_tokens),  # fill what the neighbours left free
        ):
            for i in ids:
                cost = estimate_tokens(numbered(chunks[i])) + 20
                if i not in chosen and used + cost <= limit:
                    chosen.append(i)
                    used += cost
        return [chunks[i] for i in chosen]

    def search(self, analysis_id: str, question: str, budget: Budget) -> list[int]:
        by_words = search_words(self.db, analysis_id, question, RESULTS_PER_SEARCH)
        return merge_rankings([by_words, self.search_meaning(analysis_id, question, budget)])

    def search_meaning(self, analysis_id: str, question: str, budget: Budget) -> list[int]:
        """Return nothing if the embedding model is unavailable. Word search still works then."""
        model = self.db.artifact(analysis_id, "embedding_model")
        if model is None:
            return []
        try:
            vector = self.router.embed_question(model, question, budget, max_wait=3)
        except (ModelFailed, BudgetExhausted) as problem:
            log.warning("Searching by words only: %s", problem)
            return []
        return self.vectors.search(analysis_id, model, vector, RESULTS_PER_SEARCH)

    def neighbours(self, analysis_id: str, chunk_ids: list[int]) -> list[int]:
        """Find chunks that call, or are called by, the functions in these chunks."""
        found = []
        with self.db.connect() as db:
            for i in chunk_ids:
                rows = db.execute(
                    # Which functions are in this chunk, which edges touch them, and which chunk is at the other end?
                    "WITH here AS (SELECT s.path, s.qualname FROM chunks c JOIN symbols s ON s.analysis_id ="
                    "  c.analysis_id AND s.path = c.path AND s.start_line <= c.end_line AND s.end_line >= c.start_line"
                    "  WHERE c.id = :chunk),"
                    " linked AS ("
                    "  SELECT dst AS path, dst_symbol AS symbol, exact FROM edges JOIN here ON src = path AND"
                    "   src_symbol = qualname WHERE analysis_id = :analysis AND dst_symbol != ''"
                    "  UNION SELECT src, src_symbol, exact FROM edges JOIN here ON dst = path AND dst_symbol = qualname"
                    "   WHERE analysis_id = :analysis AND src_symbol != '')"
                    " SELECT DISTINCT c.id FROM linked l JOIN symbols s ON s.analysis_id = :analysis AND"
                    "  s.path = l.path AND s.qualname = l.symbol JOIN chunks c ON c.analysis_id = :analysis AND"
                    "  c.path = s.path AND s.start_line BETWEEN c.start_line AND c.end_line"
                    " WHERE c.id != :chunk ORDER BY l.exact DESC, c.id LIMIT 6",
                    {"chunk": i, "analysis": analysis_id},
                ).fetchall()
                found += [row["id"] for row in rows]
        return list(dict.fromkeys(found))

    def load(self, ids: list[int]) -> dict[int, Chunk]:
        marks = ",".join("?" * len(ids))
        with self.db.connect() as db:
            rows = db.execute(f"SELECT * FROM chunks WHERE id IN ({marks})", ids).fetchall()
        return {
            r["id"]: Chunk(r["path"], r["symbol"], r["kind"], r["start_line"], r["end_line"], r["text"]) for r in rows
        }
