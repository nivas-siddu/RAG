"""Answer generators, selected with LLM_PROVIDER."""

import re
from typing import Protocol

from config import Settings
from generation.prompts import (
    CLOSING_CITATIONS,
    IDK,
    build_user_prompt,
    system_prompt,
)
from retrieval.embeddings import Embedder
from retrieval.store import Hit


class LLMError(RuntimeError):
    """The model could not be loaded or called."""


class Generator(Protocol):
    name: str

    def generate(self, question: str, hits: list[Hit]) -> str: ...


def openai_client(settings: Settings, provider: str):
    from openai import AzureOpenAI, OpenAI

    if provider == "azure":
        key = settings.azure_openai_api_key
        if not key or not settings.azure_openai_endpoint:
            raise LLMError("Set AZURE_OPENAI_API_KEY and AZURE_OPENAI_ENDPOINT in .env")
        return AzureOpenAI(
            api_key=key.get_secret_value(), azure_endpoint=settings.azure_openai_endpoint,
            api_version=settings.azure_openai_api_version, timeout=60, max_retries=2,
        )
    key = settings.openai_api_key
    if not key:
        raise LLMError("Set OPENAI_API_KEY in .env (or use LLM_PROVIDER=local / extractive)")
    return OpenAI(api_key=key.get_secret_value(), base_url=settings.openai_base_url or None,
                  timeout=60, max_retries=2)


class OpenAIGenerator:
    def __init__(self, client, model: str, max_tokens: int, subject: str,
                 provider: str = "openai"):
        self._system = system_prompt(subject)
        self._client = client
        self._model = model
        self._max_tokens = max_tokens
        self.name = f"{provider}:{model}"

    def generate(self, question: str, hits: list[Hit]) -> str:
        from openai import OpenAIError

        try:
            response = self._client.chat.completions.create(
                model=self._model,
                temperature=0,
                max_tokens=self._max_tokens,
                messages=[
                    {"role": "system", "content": self._system},
                    {"role": "user", "content": build_user_prompt(question, hits)},
                ],
            )
        except OpenAIError as exc:
            raise LLMError(f"LLM request failed: {type(exc).__name__}") from exc
        return (response.choices[0].message.content or "").strip()


class LocalGenerator:
    """A small instruct model run in-process with transformers. No API key, CPU friendly."""

    def __init__(self, model: str, max_tokens: int, subject: str):
        self._system = system_prompt(subject)
        self.name = f"local:{model}"
        self._model_name = model
        self._max_tokens = max_tokens
        self._pipeline = None

    def _load(self):
        if self._pipeline is None:
            try:
                from transformers import pipeline

                self._pipeline = pipeline("text-generation", model=self._model_name,
                                          dtype="auto")
            except (ImportError, OSError, ValueError) as exc:
                raise LLMError(f"Could not load local model {self._model_name}") from exc
        return self._pipeline

    def generate(self, question: str, hits: list[Hit]) -> str:
        messages = [
            {"role": "system", "content": self._system},
            {"role": "user",
             "content": build_user_prompt(question, hits, CLOSING_CITATIONS)},
        ]
        output = self._load()(messages, max_new_tokens=self._max_tokens, do_sample=False,
                              return_full_text=False)
        return output[0]["generated_text"].strip()


class ExtractiveGenerator:
    """No LLM: quote the sentences closest to the question. Cannot invent facts."""

    name = "extractive"

    def __init__(self, embedder: Embedder, max_sentences: int = 3):
        self._embedder = embedder
        self._max_sentences = max_sentences

    def generate(self, question: str, hits: list[Hit]) -> str:
        candidates: list[tuple[int, str]] = []
        seen: set[str] = set()
        for number, hit in enumerate(hits, start=1):
            prose = re.sub(r"```.*?(```|$)", "", hit.chunk.text, flags=re.DOTALL)
            blocks = re.split(r"\n\s*\n|\n(?=\s*(?:[-*]|\d+\.)\s|#|\|)", prose)
            for block in blocks:
                if block.lstrip().startswith(("#", "|")):
                    continue
                flat = " ".join(block.split())
                for sentence in re.split(r"(?<=[.!?])\s+", flat):
                    sentence = re.sub(r"^(?:[-*]|\d+\.)\s+", "", sentence)
                    lead_in = sentence.endswith(":")  # introduces a list; says nothing alone
                    if 40 <= len(sentence) <= 400 and not lead_in and sentence not in seen:
                        seen.add(sentence)
                        candidates.append((number, sentence))
        if not candidates:
            return IDK
        vectors = self._embedder.embed([question, *(s for _, s in candidates)])
        query = vectors[0]
        scores = [sum(a * b for a, b in zip(query, vector)) for vector in vectors[1:]]
        ranked = sorted(range(len(candidates)), key=scores.__getitem__, reverse=True)
        return "\n".join(
            f"- {candidates[i][1]} [{candidates[i][0]}]" for i in ranked[: self._max_sentences]
        )


def build_generator(settings: Settings, embedder: Embedder) -> Generator:
    if settings.llm_provider == "extractive":
        return ExtractiveGenerator(embedder)
    if settings.llm_provider == "local":
        return LocalGenerator(settings.local_model, settings.max_answer_tokens,
                              settings.active.subject)
    provider = settings.llm_provider
    model = settings.openai_model
    if provider == "azure":
        model = settings.azure_openai_deployment
        if not model:
            raise LLMError("Set AZURE_OPENAI_DEPLOYMENT in .env")
    return OpenAIGenerator(openai_client(settings, provider), model,
                           settings.max_answer_tokens, settings.active.subject, provider)
