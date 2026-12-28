# Case study: cited answers over security documentation

*Self-initiated demo project on public data.*

**Problem.** Security questions such as "are our secrets encrypted by default?" take time to answer by hand, because the facts are spread across many long documentation pages. A fluent chatbot answer is not enough; a reviewer needs to see the source.

**Approach.** I built a question-answering service over 21 Kubernetes security pages. Every answer comes with the exact passages behind it, and the system says "I don't know" when retrieval is weak. While testing I found that the embedding model silently reads only the first 256 tokens of each chunk. I indexed small windows that point back to larger passages, then measured both designs.

**Stack.** Python, FastAPI, Streamlit, Chroma, sentence-transformers (all-MiniLM-L6-v2), a swappable LLM layer (local Qwen, OpenAI or Azure), pytest and Docker.

**Outcome.** On text late in a passage, search success rose from 33 to 92 out of 121 probes. On 18 topic-level questions, both designs found the right page in the top four 94% of the time. It is a working demo, not a production deployment.

## What this demonstrates

- **End-to-end delivery:** I can scope and ship a RAG system from ingestion to API, UI and container.
- **Grounding, not just an LLM wrapper:** answers carry checkable citations, and invalid or missing citations are detected.
- **Production thinking:** confidence thresholds are measured, failures are handled, and limitations are written down.
