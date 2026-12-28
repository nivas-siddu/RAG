"""Build the vector index. Usage: python -m ingestion.index"""

import logging
import sys

from config import Settings, get_settings
from ingestion.chunking import chunk_document
from ingestion.loaders import load_directory
from retrieval.embeddings import Embedder, build_embedder
from retrieval.store import VectorStore

logger = logging.getLogger(__name__)


def build_index(settings: Settings, embedder: Embedder, store: VectorStore) -> dict[str, int]:
    documents = load_directory(settings.data_dir)
    if not documents:
        raise FileNotFoundError(
            f"No documents in {settings.data_dir}. Run: python -m ingestion.fetch"
        )
    chunks = [
        chunk
        for document in documents
        for chunk in chunk_document(document, settings.chunk_size, settings.chunk_overlap,
                                    embedder.count_tokens)
    ]
    windows = store.build(chunks, settings)
    return {"documents": len(documents), "chunks": len(chunks), "windows": windows}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    settings = get_settings()
    try:
        embedder = build_embedder(settings)
        stats = build_index(settings, embedder, VectorStore(settings.index_dir, embedder))
    except Exception as exc:
        logger.debug("Indexing failed", exc_info=True)
        sys.exit(f"Indexing failed: {exc}")
    print("Indexed {documents} documents, {chunks} chunks, {windows} windows.".format(**stats))


if __name__ == "__main__":
    main()
