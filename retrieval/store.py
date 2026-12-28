"""Chroma-backed store: many small embedded windows pointing to fewer, larger chunks."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaSettings

from config import Settings
from ingestion.chunking import Chunk, split_text
from retrieval.embeddings import Embedder

COLLECTION = "windows"


class IndexNotReady(RuntimeError):
    """The index is missing or was built with a different embedding model."""


@dataclass
class Hit:
    chunk: Chunk
    score: float  # cosine similarity of the best-matching window


class VectorStore:
    def __init__(self, index_dir: Path, embedder: Embedder):
        index_dir.mkdir(parents=True, exist_ok=True)
        self._chunks_path = index_dir / "chunks.json"
        self._client = chromadb.PersistentClient(
            path=str(index_dir), settings=ChromaSettings(anonymized_telemetry=False)
        )
        self._embedder = embedder
        self._chunks: dict[str, Chunk] | None = None

    def build(self, chunks: list[Chunk], settings: Settings) -> int:
        """Replace the whole index. Returns the number of embedded windows."""
        if not chunks:
            raise ValueError("No chunks to index")
        ids, texts, parents = [], [], []
        for chunk in chunks:
            windows = split_text(chunk.text, settings.window_tokens, settings.window_overlap,
                                 self._embedder.count_tokens)
            for number, window in enumerate(windows):
                ids.append(f"{chunk.chunk_id}:{number}")
                texts.append(f"{chunk.section}\n{window}")
                parents.append({"chunk_id": chunk.chunk_id})
        vectors = self._embedder.embed(texts)

        # Embed first, delete second: a failed embedding call leaves the old index intact.
        self._chunks_path.unlink(missing_ok=True)
        if any(c.name == COLLECTION for c in self._client.list_collections()):
            self._client.delete_collection(COLLECTION)
        collection = self._client.create_collection(
            COLLECTION,
            metadata={"hnsw:space": "cosine", "embedder": self._embedder.name},
            embedding_function=None,
        )
        batch = self._client.get_max_batch_size()
        for start in range(0, len(ids), batch):
            end = start + batch
            collection.add(ids=ids[start:end], embeddings=vectors[start:end],
                           metadatas=parents[start:end])
        temporary = self._chunks_path.with_suffix(".tmp")
        temporary.write_text(json.dumps([asdict(c) for c in chunks]), encoding="utf-8")
        temporary.replace(self._chunks_path)  # written last: marks the index complete
        self._chunks = {c.chunk_id: c for c in chunks}
        return len(ids)

    def chunks(self) -> list[Chunk]:
        self._open()
        return list(self._chunks.values())

    def is_ready(self) -> bool:
        try:
            self._open()
        except IndexNotReady:
            return False
        return True

    def _open(self):
        if not self._chunks_path.exists():
            raise IndexNotReady("Index not built. Run: python -m ingestion.index")
        collection = self._client.get_collection(COLLECTION, embedding_function=None)
        built_with = (collection.metadata or {}).get("embedder")
        if built_with != self._embedder.name:
            raise IndexNotReady(
                f"Index was built with {built_with}, but {self._embedder.name} is configured. "
                "Run: python -m ingestion.index"
            )
        if self._chunks is None:
            raw = json.loads(self._chunks_path.read_text(encoding="utf-8"))
            self._chunks = {item["chunk_id"]: Chunk(**item) for item in raw}
        return collection

    def search(self, query: str, top_k: int) -> list[Hit]:
        collection = self._open()
        result = collection.query(
            query_embeddings=self._embedder.embed([query]),
            n_results=min(top_k * 8, collection.count()),
            include=["metadatas", "distances"],
        )
        best: dict[str, float] = {}
        for metadata, distance in zip(result["metadatas"][0], result["distances"][0]):
            chunk_id = metadata["chunk_id"]
            best[chunk_id] = max(best.get(chunk_id, -1.0), 1.0 - distance)
        ranked = sorted(best.items(), key=lambda item: item[1], reverse=True)[:top_k]
        return [Hit(self._chunks[chunk_id], round(score, 4)) for chunk_id, score in ranked]
