"""Measure retrieval quality and calibrate the confidence threshold.

Usage: python -m eval.evaluate   (builds a temporary index; does not touch data/index)
"""

import json
import re
import tempfile
from pathlib import Path

from config import get_settings
from ingestion.index import build_index
from retrieval.embeddings import build_embedder
from retrieval.store import VectorStore

QUESTIONS = Path(__file__).with_name("questions.json")


def evaluate(settings, embedder, label: str, questions: dict) -> VectorStore:
    store = VectorStore(Path(tempfile.mkdtemp()), embedder)
    stats = build_index(settings, embedder, store)
    hit1 = hit4 = reciprocal = passage = 0.0
    for item in questions["in_scope"]:
        hits = store.search(item["q"], 4)
        docs = [h.chunk.doc_id for h in hits]
        # Stricter than "right page": is the answer text actually in what the LLM would read?
        needle = item["answer_contains"].lower()
        passage += any(h.chunk.doc_id in item["doc"] and needle in h.chunk.text.lower()
                       for h in hits)
        ranks = [i for i, d in enumerate(docs, 1) if d in item["doc"]]
        hit1 += bool(ranks) and ranks[0] == 1
        hit4 += bool(ranks)
        reciprocal += 1 / ranks[0] if ranks else 0
    total = len(questions["in_scope"])
    print(f"{label:32s} vectors={stats['windows']:4d}  hit@1={hit1 / total:.2f}  "
          f"hit@4={hit4 / total:.2f}  MRR={reciprocal / total:.2f}  "
          f"passage@4={passage / total:.2f}")
    found, probes = tail_probe(store, embedder)
    print(f"{'':32s} tail probe: {found}/{probes} late sentences found their chunk")
    return store


def tail_probe(store: VectorStore, embedder) -> tuple[int, int]:
    """Mechanical check that text late in a chunk is searchable.

    For every chunk, take the first prose sentence starting after token 300 (beyond what
    MiniLM reads), search for it, and see whether that chunk comes back in the top 4.
    """
    found = total = 0
    for chunk in store.chunks():
        for match in re.finditer(r"[A-Z][^.!?\n`#|]{60,200}\.", chunk.text):
            if embedder.count_tokens(chunk.text[:match.start()]) > 300:
                total += 1
                found += any(h.chunk.chunk_id == chunk.chunk_id
                             for h in store.search(match.group(), 4))
                break
    return found, total


def main() -> None:
    settings = get_settings()
    embedder = build_embedder(settings)
    questions = json.loads(QUESTIONS.read_text())

    print(f"Embeddings: {embedder.name}; {len(questions['in_scope'])} in-scope questions\n")
    naive = settings.model_copy(update={"window_tokens": 100_000, "window_overlap": 0})
    evaluate(naive, embedder, "one vector per chunk (truncated)", questions)
    store = evaluate(settings, embedder, "windowed (this project)", questions)

    inside = [store.search(i["q"], 1)[0].score for i in questions["in_scope"]]
    outside = [(store.search(q, 1)[0].score, q) for q in questions["out_of_scope"]]
    print(f"\nTop similarity, in scope:     min={min(inside):.2f} "
          f"mean={sum(inside) / len(inside):.2f}")
    print("Top similarity, out of scope:")
    for score, question in sorted(outside, reverse=True):
        print(f"  {score:.2f}  {question}")
    print("\nthreshold  in-scope answered  out-of-scope refused")
    for threshold in (0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.55):
        answered = sum(s >= threshold for s in inside)
        refused = sum(s < threshold for s, _ in outside)
        print(f"   {threshold:.2f}        {answered:2d}/{len(inside)}              "
              f"{refused}/{len(outside)}")


if __name__ == "__main__":
    main()
