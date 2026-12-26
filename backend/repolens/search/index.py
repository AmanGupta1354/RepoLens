"""Makes a repository searchable: first by words, then by meaning."""

import posixpath

from repolens.db import Database
from repolens.llm.budget import Budget, BudgetExhausted
from repolens.llm.prompting import mask_secrets
from repolens.llm.router import Document, LlmRouter
from repolens.parsing.model import FileFacts
from repolens.search.chunks import Chunk, chunk_file
from repolens.search.keyword import save_chunks
from repolens.search.vectors import VectorStore


def index_words(
    db: Database, analysis_id: str, sha: str, texts: dict[str, str], facts: dict[str, FileFacts], ranked: list[str]
) -> list[tuple[int, Chunk]]:
    """Split every file and store the pieces. Returns (id, chunk) pairs, most important first."""
    place = {path: i for i, path in enumerate(ranked)}

    def importance(path: str) -> tuple:
        is_main_readme = "/" not in path and posixpath.basename(path).lower().startswith("readme")
        return not is_main_readme, place.get(path, len(place)), path

    chunks = []
    for path in sorted(texts, key=importance):
        chunks += chunk_file(path, texts[path], facts[path].symbols if path in facts else None)
    return list(zip(save_chunks(db, analysis_id, sha, chunks), chunks))


def index_meaning(
    db: Database,
    router: LlmRouter,
    vectors: VectorStore,
    budget: Budget,
    analysis_id: str,
    chunks: list[tuple[int, Chunk]],
) -> tuple[int, int, str | None]:
    """Return (pieces embedded, pieces wanted, problem). Whatever was embedded stays usable."""
    documents = [Document(f"{c.path} {c.symbol}".strip(), mask_secrets(c.text)) for _, c in chunks]
    done, wanted, problem = 0, len(documents), None
    try:
        for model, start, batch in router.embed_documents(documents, budget):
            ids = [chunk_id for chunk_id, _ in chunks[start : start + len(batch)]]
            vectors.add(analysis_id, model, ids, batch)
            # Searches must use the same model as the index, so remember which one it was.
            db.save_artifact(analysis_id, "embedding_model", model)
            done += len(batch)
            wanted = min(len(documents), router.settings.config.models[model].max_texts or len(documents))
    except BudgetExhausted as error:
        problem = str(error)
    if done < wanted and problem is None:
        problem = "The embedding model stopped answering."
    return done, wanted, problem
