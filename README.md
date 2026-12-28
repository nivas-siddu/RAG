# Cited answers from security documentation

**Ask a question across 21 Kubernetes security documentation pages (about 60,000 words) and get an
answer with the passages it came from, instead of searching page by page.**

A platform or compliance team gets questions like *"Are our secrets encrypted by default?"* during
audits and design reviews. The facts exist, but they are spread across long pages. This tool returns
a short answer, shows the exact source text and section so a reviewer can check it, and says
**"I don't know"** when the documents do not cover the question.

Self-initiated demo on public data. See [CASE_STUDY.md](CASE_STUDY.md).

![Answer with expandable sources](docs/answer-with-sources.png)

## Quick start

With Docker:

```bash
docker compose up --build
```

UI: http://localhost:8501 · API docs: http://localhost:8000/docs

Without Docker (Python 3.11+):

```bash
pip install -r requirements.txt
```

```bash
streamlit run app/main.py
```

The first run downloads the embedding model and builds the index. The corpus is already in the repo.

**No API key is needed to start.** The default `extractive` mode quotes the most relevant sentences.
For generated answers, copy `.env.example` to `.env` and set `LLM_PROVIDER`:

| `LLM_PROVIDER` | What it does | Needs |
|---|---|---|
| `extractive` (default) | Quotes source sentences; cannot invent facts, but does not synthesise | nothing |
| `local` | `Qwen2.5-1.5B-Instruct` on CPU | about 3 GB download; slow (see below) |
| `openai` | `gpt-4o-mini` by default; `OPENAI_BASE_URL` for compatible servers | `OPENAI_API_KEY` |
| `azure` | Azure OpenAI deployment | key, endpoint, deployment name |

`EMBEDDING_PROVIDER` switches between `sentence-transformers` (default), `onnx` (same model, no
PyTorch), `openai` and `azure`. After changing it, run `python -m ingestion.index` and re-calibrate
`MIN_SIMILARITY`.

## Architecture

```
  data/raw/*.md|pdf|txt
          │
   ingestion/   load ─► clean ─► split by heading ─► chunks (≤900 tokens, 150 overlap)
          │                                              │
          │                     windows (≤220 tokens) ◄──┘  embed with all-MiniLM-L6-v2
          ▼                              │
   retrieval/   Chroma (window vectors) ─┘  +  chunks.json (full passages)
          │     question ─► best windows ─► their parent chunks, top 4
          ▼
   generation/  similarity < 0.40? ──yes──► "I don't know" (no LLM call)
          │            no
          │     LLM (extractive | local | OpenAI | Azure) with numbered sources
          │     check citations: drop invalid numbers, flag uncited answers
          ▼
   api/ (FastAPI)  ◄──HTTP──  app/ (Streamlit)     # app/ can also run the pipeline in-process
```

| Folder | Contents |
|---|---|
| `ingestion/` | corpus manifest, download, loaders, recursive splitter, index build |
| `retrieval/` | embedding providers, Chroma store |
| `generation/` | prompts, LLM providers, pipeline |
| `api/`, `app/` | HTTP service, chat UI |
| `eval/`, `tests/` | retrieval evaluation, unit tests |

## Two design decisions worth explaining

**1. Large chunks for the LLM, small windows for search.** `all-MiniLM-L6-v2` reads only the first
256 tokens of its input and drops the rest without an error. Embedding 900-token chunks directly
leaves most of each chunk unsearchable. Each chunk is therefore indexed as several windows that
point back to it. Measured with `python -m eval.evaluate`:

| | one vector per chunk | windowed |
|---|---|---|
| Sentences late in a chunk that retrieve it (top 4) | 33 / 121 (27%) | **92 / 121 (76%)** |
| Right page in top 4 (18 questions) | 0.94 | 0.94 |
| Answer passage in top 4 | 0.89 | 0.89 |
| Right page ranked first | **0.94** | 0.83 |

Windowing is not a free win: topic-level questions rank the right page first less often. It was
kept because text that cannot be found at all is the worse failure.

**2. Two layers of "I don't know".** A similarity gate rejects unrelated questions before any LLM
call. Near-domain questions can pass it (an AWS S3 question scores 0.41), so the prompt also tells
the model to refuse when the sources lack the answer.

| Threshold | In-scope answered | Out-of-scope refused |
|---|---|---|
| 0.30 | 17/18 | 6/8 |
| **0.40 (default)** | **17/18** | **7/8** |
| 0.45 | 17/18 | 8/8 |

The set is small and hand-written, so treat 0.40 as a starting point. It leaves room for real
questions phrased less like the documentation.

## API

```bash
curl -s localhost:8000/ask -H 'content-type: application/json' -d '{"question": "Are Kubernetes Secrets encrypted by default?"}'
```

The response holds `answer`, `answered`, `reason` (`ok`, `low_similarity`, `not_in_sources`,
`uncited`), `top_score`, and `citations[]` with document, section, page, URL, similarity, full
passage text and whether the answer cited it. `GET /health` reports readiness.

## Tests

```bash
pip install -r requirements-dev.txt
```

```bash
pytest
```

Tests run offline with a stand-in embedder.

## Your own documents

Put `.md`, `.pdf` or `.txt` files in `data/raw/` and run `python -m ingestion.index`. PDF citations
show page numbers. Update the UI title and prompt, which mention Kubernetes, and re-run the
evaluation with your own questions. `python -m ingestion.fetch` restores the original corpus.
