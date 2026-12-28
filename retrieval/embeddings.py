"""Swappable embedding providers, selected with EMBEDDING_PROVIDER."""

from typing import Protocol

from config import Settings
from ingestion.chunking import approx_tokens


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...

    def count_tokens(self, text: str) -> int: ...


class SentenceTransformerEmbedder:
    def __init__(self, model: str):
        from sentence_transformers import SentenceTransformer

        self.name = f"sentence-transformers:{model}"
        self._model = SentenceTransformer(model)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self._model.encode(texts, normalize_embeddings=True, batch_size=64).tolist()

    def count_tokens(self, text: str) -> int:
        # verbose=False: counting long text is fine, so skip the "longer than 256" warning.
        ids = self._model.tokenizer(text, add_special_tokens=False, verbose=False)["input_ids"]
        return len(ids)


class OnnxMiniLMEmbedder:
    """all-MiniLM-L6-v2 on ONNX Runtime (bundled with Chroma): same model, no PyTorch."""

    name = "onnx:all-MiniLM-L6-v2"

    def __init__(self):
        from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2
        from tokenizers import Tokenizer

        self._fn = ONNXMiniLM_L6_V2()
        self._fn(["warm up"])  # downloads the model on first use
        path = self._fn.DOWNLOAD_PATH / self._fn.EXTRACTED_FOLDER_NAME / "tokenizer.json"
        self._tokenizer = Tokenizer.from_file(str(path))
        self._tokenizer.no_truncation()
        self._tokenizer.no_padding()

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[float(x) for x in vector] for vector in self._fn(texts)]

    def count_tokens(self, text: str) -> int:
        return len(self._tokenizer.encode(text, add_special_tokens=False).ids)


class OpenAIEmbedder:
    """OpenAI, Azure OpenAI, or any OpenAI-compatible endpoint."""

    def __init__(self, client, model: str, name: str):
        self._client = client
        self._model = model
        self.name = f"{name}:{model}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), 100):
            response = self._client.embeddings.create(
                model=self._model, input=texts[start:start + 100]
            )
            vectors.extend(item.embedding for item in response.data)
        return vectors

    def count_tokens(self, text: str) -> int:
        return approx_tokens(text)


def build_embedder(settings: Settings) -> Embedder:
    provider = settings.embedding_provider
    if provider == "sentence-transformers":
        return SentenceTransformerEmbedder(settings.embedding_model)
    if provider == "onnx":
        return OnnxMiniLMEmbedder()

    from generation.llm import openai_client

    client = openai_client(settings, provider)
    if provider == "azure":
        if not settings.azure_embedding_deployment:
            raise ValueError("Set AZURE_EMBEDDING_DEPLOYMENT in .env")
        return OpenAIEmbedder(client, settings.azure_embedding_deployment, "azure")
    return OpenAIEmbedder(client, settings.openai_embedding_model, "openai")
