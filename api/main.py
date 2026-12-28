"""HTTP API. Usage: uvicorn api.main:app"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from config import get_settings
from generation.llm import LLMError
from generation.pipeline import create_pipeline
from retrieval.store import IndexNotReady

logger = logging.getLogger(__name__)


class Question(BaseModel):
    question: str = Field(max_length=1000)
    top_k: int | None = Field(default=None, ge=1, le=10)

    @field_validator("question")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("question must not be blank")
        return value.strip()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    # Fail fast on bad configuration (e.g. missing API key).
    app.state.pipeline = create_pipeline(get_settings(), build_if_missing=True)
    yield


app = FastAPI(title="Cited document Q&A", version="1.0.0", lifespan=lifespan)


@app.get("/health")
def health(request: Request) -> dict:
    pipeline = request.app.state.pipeline
    ready = pipeline.store.is_ready()
    if not ready:
        raise HTTPException(503, "Index not ready. Run: python -m ingestion.index")
    return {"status": "ok", "generator": pipeline.generator.name}


# Sync def on purpose: FastAPI runs it in a thread pool, so model calls don't block the loop.
@app.post("/ask")
def ask(body: Question, request: Request) -> dict:
    try:
        return request.app.state.pipeline.ask(body.question, body.top_k).to_dict()
    except IndexNotReady as exc:
        raise HTTPException(503, str(exc)) from exc
    except LLMError as exc:
        logger.error("Generation failed: %s", exc)
        raise HTTPException(502, str(exc)) from exc
    except Exception as exc:
        logger.exception("Unhandled error")
        raise HTTPException(500, "Internal error") from exc
