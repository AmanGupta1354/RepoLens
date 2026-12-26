"""Finds code by meaning, using embeddings stored in ChromaDB."""

import threading
from pathlib import Path


class VectorStore:
    """One collection per analysis and embedding model, so vectors from two models never meet."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.lock = threading.Lock()
        self.client = None

    def collection(self, analysis_id: str, model: str):
        with self.lock:
            if self.client is None:
                import chromadb  # slow to import, so only when it is first needed

                self.client = chromadb.PersistentClient(
                    str(self.folder), settings=chromadb.Settings(anonymized_telemetry=False)
                )
            return self.client.get_or_create_collection(
                f"{analysis_id}-{model}",
                embedding_function=None,  # we always bring our own vectors
                configuration={"hnsw": {"space": "cosine"}},
            )

    def add(self, analysis_id: str, model: str, chunk_ids: list[int], vectors: list[list[float]]) -> None:
        self.collection(analysis_id, model).upsert(ids=[str(i) for i in chunk_ids], embeddings=vectors)

    def search(self, analysis_id: str, model: str, vector: list[float], limit: int) -> list[int]:
        found = self.collection(analysis_id, model).query(query_embeddings=[vector], n_results=limit, include=[])
        return [int(i) for i in found["ids"][0]]
