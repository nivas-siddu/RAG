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

## Knowledge bases

The same code serves separate knowledge bases, each with its own corpus, index and threshold.

| `COLLECTION` | Contents | Threshold | Eval: right page in top 4 |
|---|---|---|---|
| `kubernetes-security` (default) | 21 Kubernetes security pages | 0.45 | 17/18 |
| `architecture-patterns` | 60 documents: cloud-native and microservices (.NET docs), 31 design patterns, system design primer | 0.40 | 17/18 |

```bash
streamlit run app/architecture.py
```

With Docker: `COLLECTION=architecture-patterns docker compose up --build`.

For `architecture-patterns`, in-scope questions scored at least 0.48 and out-of-scope ones at most
0.30. Those out-of-scope questions are far from the topic; a closer one may pass the gate. The
default `extractive` mode often quotes definitions for "when should I" questions, so use an LLM for
advice and comparisons. This collection has not been tested with the local or hosted LLMs.

To add a collection, register it in `collections_config.py`, list its pinned sources in
`ingestion/sources.py`, run `python -m ingestion.fetch`, and calibrate it with
`python -m eval.evaluate`.

## Host it on Streamlit Community Cloud

At [share.streamlit.io](https://share.streamlit.io), create an app from this repository with
entrypoint `app/main.py`, choose Python 3.13 under *Advanced settings*, and paste into *Secrets*:

```toml
EMBEDDING_PROVIDER = "onnx"
LLM_PROVIDER = "extractive"
```

To host the architecture collection, create a second app with entrypoint `app/architecture.py`.

For generated answers use `LLM_PROVIDER = "openai"` and add `OPENAI_API_KEY`. The app then spends
your API credit for anyone who can open it, so set a spending limit or keep the app private.
The `local` provider is not supported there. Community Cloud installs `app/requirements.txt`,
which leaves out PyTorch.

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
   generation/  similarity < 0.45? ──yes──► "I don't know" (no LLM call)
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
| 0.40 | 17/18 | 7/8 |
| **0.45 (default)** | **17/18** | **8/8** |
| 0.55 | 13/18 | 8/8 |

The set is small and hand-written, so treat 0.45 as a starting point. A question about horizontal
pod autoscaling, which the corpus does not cover, scores 0.54 and passes the gate; only an LLM can
refuse it. **The default `extractive` mode will answer it with loosely related quotes.**

## Example answers

Real output from `LLM_PROVIDER=local` (`Qwen2.5-1.5B-Instruct`, 4 CPU cores, about 100–110 seconds
per generated answer), default embeddings and threshold.

> **Q: Are Kubernetes Secrets encrypted by default?**
> Yes, Kubernetes Secrets are stored unencrypted in etcd by default. To enable encryption at rest,
> you should configure encryption of your Secret data in `etcd`. Sources: [1]
>
> `[1]` secrets-good-practices.md, *Configure least-privilege access to Secrets*

(The leading "Yes" is the small model's mistake: the correct answer is "No". The rest of the
sentence and the source are right.)

> **Q: What is the difference between a Role and a ClusterRole?**
> A Role and a ClusterRole differ primarily in their scope. A Role applies permissions within a
> specific namespace, while a ClusterRole applies permissions across all namespaces or
> cluster-scoped resources. Sources: [1], [2].
>
> `[1]` rbac.md, *User-facing roles* · `[2]` rbac.md, *ClusterRoleBinding example*

> **Q: What happens to traffic when no NetworkPolicy selects a pod?**
> When no NetworkPolicy selects a pod, all outbound connections are allowed by default for egress
> isolation, and all inbound connections are allowed by default for ingress isolation. This means
> that pods are non-isolated for egress and ingress by default. Sources: [1]
>
> `[1]` network-policies.md, *Pod lifecycle*

> **Q: What are the three Pod Security Standards profiles?**
> **Privileged** (unrestricted), **Baseline** (minimally restrictive, prevents known privilege
> escalations) and **Restricted** (heavily restricted). Sources: [1], [2], [3]
> *(reformatted for length)*

> **Q: How do I configure an AWS S3 bucket lifecycle rule?**
> I don't know based on the indexed documents. *(similarity 0.41, below the gate)*

![Refusal for an unrelated question](docs/refusal.png)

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

## Limitations, and what I would improve for production

**Answer quality**
- A valid citation number does not prove the source supports the claim. During testing the 1.5B
  model once answered an AWS S3 question from its own knowledge and cited Kubernetes pages; another
  time it copied an example sentence from the prompt as its answer. Both passed the citation check.
  Prompt changes fixed those cases, but a prompt is not a guarantee. **Next: a groundedness check
  (entailment model or LLM judge) on every answer, and a faithfulness metric in the evaluation.**
- The local model is for running without a key, not for real use: slow on CPU and sensitive to
  prompt wording. Use a hosted or larger model for anything real.
- The OpenAI and Azure paths are implemented but **have not been run against a live API**.

**Retrieval**
- Dense search only. Exact identifiers (flags, API field names) would benefit from BM25 hybrid
  search plus a cross-encoder re-ranker, which should also recover the hit@1 lost to windowing.
- Single-turn: follow-up questions like "and for ClusterRoles?" are not rewritten with history.
- The evaluation has 18 + 8 hand-written questions. A real deployment needs a larger set from
  actual user questions.

**Operations and security**
- No authentication, rate limiting or per-document access control. Do not expose the API publicly.
- Indexing rebuilds everything. Production needs incremental updates, versioned indexes and a
  re-sync when source documents change (the API does not detect edited files by itself).
- Chroma runs embedded in one process; use a server-based vector store to scale horizontally.
- No tracing, latency or cost metrics, or user feedback capture.
- Retrieved text goes into the prompt. The system prompt says to ignore instructions inside it,
  which is weak protection against prompt injection from untrusted documents.

## Licence

Corpus: Kubernetes documentation, CC BY 4.0 (see [data/README.md](data/README.md)).
