from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from generation.llm import ExtractiveGenerator, LLMError
from generation.pipeline import RAGPipeline
from generation.prompts import IDK
from ingestion.index import build_index
from retrieval.store import IndexNotReady, VectorStore
from tests.conftest import FakeEmbedder


@pytest.fixture
def store(settings):
    embedder = FakeEmbedder()
    vector_store = VectorStore(settings.index_dir, embedder)
    build_index(settings, embedder, vector_store)
    return vector_store


def pipeline_with(store, reply):
    generator = MagicMock()
    generator.name = "mock"
    generator.generate.return_value = reply
    return RAGPipeline(store, generator, top_k=2, min_similarity=0.2), generator


def test_search_ranks_the_relevant_document_first(store):
    hits = store.search("are secrets encrypted in etcd", top_k=2)
    assert hits[0].chunk.filename == "secrets.md"
    assert hits[0].score > hits[-1].score
    assert len({h.chunk.chunk_id for h in hits}) == len(hits)


def test_rebuild_does_not_duplicate(settings, store):
    build_index(settings, FakeEmbedder(), store)
    assert len(store.search("secrets", top_k=10)) == 2


def test_missing_index_raises(tmp_path):
    with pytest.raises(IndexNotReady):
        VectorStore(tmp_path / "empty", FakeEmbedder()).search("x", 1)


def test_changed_embedding_model_is_rejected(settings, store):
    other = FakeEmbedder()
    other.name = "fake:other"
    with pytest.raises(IndexNotReady, match="Index was built with"):
        VectorStore(settings.index_dir, other).search("x", 1)


def test_low_similarity_refuses_without_calling_the_llm(store):
    pipeline, generator = pipeline_with(store, "made up [1]")
    result = pipeline.ask("capital of France")
    assert (result.answered, result.reason, result.answer) == (False, "low_similarity", IDK)
    generator.generate.assert_not_called()


def test_only_valid_citations_are_marked(store):
    pipeline, _ = pipeline_with(store, "No, not by default [1][7].")
    result = pipeline.ask("are secrets encrypted in etcd")
    assert result.reason == "ok"
    assert [c.number for c in result.citations if c.cited] == [1]
    assert result.citations[0].section == "Secrets > Encryption"


@pytest.mark.parametrize("reply, answered, reason", [
    (IDK, False, "not_in_sources"),
    ("Yes they are.", True, "uncited"),
])
def test_model_refusal_and_uncited_answers(store, reply, answered, reason):
    pipeline, _ = pipeline_with(store, reply)
    result = pipeline.ask("are secrets encrypted in etcd")
    assert (result.answered, result.reason) == (answered, reason)


def test_blank_question_rejected(store):
    pipeline, _ = pipeline_with(store, "x")
    with pytest.raises(ValueError):
        pipeline.ask("   ")


def test_extractive_quotes_the_source(store):
    pipeline = RAGPipeline(store, ExtractiveGenerator(FakeEmbedder()), 2, 0.2)
    result = pipeline.ask("are secrets encrypted in etcd")
    assert "unencrypted in etcd" in result.answer
    assert result.reason == "ok"


def test_api_validation_and_errors(store, monkeypatch):
    from api import main

    pipeline, generator = pipeline_with(store, "Answer [1].")
    monkeypatch.setattr(main, "create_pipeline", lambda settings, **_: pipeline)
    with TestClient(main.app) as client:
        assert client.get("/health").status_code == 200
        ok = client.post("/ask", json={"question": "are secrets encrypted in etcd"})
        assert ok.status_code == 200 and ok.json()["citations"]
        assert client.post("/ask", json={"question": "  "}).status_code == 422
        generator.generate.side_effect = LLMError("LLM request failed")
        failed = client.post("/ask", json={"question": "are secrets encrypted in etcd"})
        assert failed.status_code == 502
