"""retrieve -> confidence gate -> generate -> attach citations."""

import logging
import re
from dataclasses import asdict, dataclass

from config import Settings
from generation.llm import Generator, build_generator
from generation.prompts import IDK
from ingestion.index import build_index
from retrieval.embeddings import build_embedder
from retrieval.store import Hit, VectorStore

logger = logging.getLogger(__name__)


@dataclass
class Citation:
    number: int
    document: str
    filename: str
    section: str
    page: int | None
    url: str
    score: float
    text: str
    cited: bool  # True when the answer text actually references this source


@dataclass
class Answer:
    question: str
    answer: str
    answered: bool
    reason: str  # "ok" | "low_similarity" | "not_in_sources" | "uncited"
    top_score: float
    generator: str
    citations: list[Citation]

    def to_dict(self) -> dict:
        return asdict(self)


def _citations(hits: list[Hit], used: set[int]) -> list[Citation]:
    result = []
    for number, hit in enumerate(hits, start=1):
        chunk = hit.chunk
        url = f"{chunk.url}#{chunk.anchor}" if chunk.url and chunk.anchor else chunk.url
        result.append(Citation(number, chunk.title, chunk.filename, chunk.section, chunk.page,
                               url, hit.score, chunk.text, number in used))
    return result


class RAGPipeline:
    def __init__(self, store: VectorStore, generator: Generator, top_k: int,
                 min_similarity: float):
        self.store = store
        self.generator = generator
        self.top_k = top_k
        self.min_similarity = min_similarity

    def ask(self, question: str, top_k: int | None = None) -> Answer:
        question = question.strip()
        if not question:
            raise ValueError("Question must not be empty")
        hits = self.store.search(question, top_k or self.top_k)
        top_score = hits[0].score if hits else 0.0

        def build(text: str, answered: bool, reason: str, used: set[int]) -> Answer:
            return Answer(question, text, answered, reason, top_score, self.generator.name,
                          _citations(hits, used))

        # Gate before the LLM call: no tokens spent, nothing to hallucinate from.
        if top_score < self.min_similarity:
            return build(IDK, False, "low_similarity", set())

        # Sources below the threshold are noise; do not hand them to the model.
        hits = [h for h in hits if h.score >= self.min_similarity]
        text = self.generator.generate(question, hits)

        if not text or IDK.lower().rstrip(".") in text.lower():
            return build(IDK, False, "not_in_sources", set())

        used = {int(n) for n in re.findall(r"\[(\d+)\]", text)} & set(range(1, len(hits) + 1))
        if not used:
            logger.warning("Model answered without a valid citation")
            return build(text, True, "uncited", used)
        return build(text, True, "ok", used)


def create_pipeline(settings: Settings, build_if_missing: bool = False) -> RAGPipeline:
    embedder = build_embedder(settings)
    store = VectorStore(settings.index_dir, embedder)
    if build_if_missing and not store.is_ready():
        logger.info("Index missing; building it now")
        build_index(settings, embedder, store)
    return RAGPipeline(store, build_generator(settings, embedder), settings.top_k,
                       settings.min_similarity)
