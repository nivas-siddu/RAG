"""Central configuration. Every value can be overridden by an env var or `.env`."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from collections_config import COLLECTIONS, Collection

ROOT = Path(__file__).resolve().parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Which knowledge base to serve (see collections_config.py)
    collection: Literal["kubernetes-security", "architecture-patterns"] = "kubernetes-security"
    # Default to the collection's own folders
    data_dir: Path | None = None
    index_dir: Path | None = None

    # Chunking (token counts come from the embedding model's tokenizer)
    chunk_size: int = 900
    chunk_overlap: int = 150

    # Embeddings
    embedding_provider: Literal["sentence-transformers", "onnx", "openai", "azure"] = (
        "sentence-transformers"
    )
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    openai_embedding_model: str = "text-embedding-3-small"
    azure_embedding_deployment: str = ""
    # Each chunk is embedded as overlapping windows no longer than the model can read.
    window_tokens: int = 220
    window_overlap: int = 40

    # Retrieval
    top_k: int = 4
    # Cosine similarity below which we refuse to answer. Calibrate with eval/evaluate.py.
    min_similarity: float | None = None  # defaults to the collection's value

    # Generation
    llm_provider: Literal["extractive", "openai", "azure", "local"] = "extractive"
    openai_api_key: SecretStr | None = None
    openai_base_url: str | None = None
    openai_model: str = "gpt-4o-mini"
    azure_openai_api_key: SecretStr | None = None
    azure_openai_endpoint: str = ""
    azure_openai_api_version: str = "2024-10-21"
    azure_openai_deployment: str = ""
    local_model: str = "Qwen/Qwen2.5-1.5B-Instruct"
    max_answer_tokens: int = 400

    @model_validator(mode="after")
    def _check_sizes(self) -> "Settings":
        chosen = COLLECTIONS[self.collection]
        self.data_dir = self.data_dir or chosen.data_dir
        self.index_dir = self.index_dir or chosen.index_dir
        if self.min_similarity is None:
            self.min_similarity = chosen.min_similarity
        if not 0 <= self.chunk_overlap < self.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be >= 0 and smaller than CHUNK_SIZE")
        if not 0 <= self.window_overlap < self.window_tokens:
            raise ValueError("WINDOW_OVERLAP must be >= 0 and smaller than WINDOW_TOKENS")
        return self


    @property
    def active(self) -> Collection:
        return COLLECTIONS[self.collection]


@lru_cache
def get_settings() -> Settings:
    return Settings()
