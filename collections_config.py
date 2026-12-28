"""Knowledge bases. Pick one with COLLECTION; each has its own corpus, index and threshold."""

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Collection:
    key: str
    title: str
    subject: str  # used in the system prompt
    caption: str
    placeholder: str
    examples: tuple[str, ...]
    data_dir: Path
    index_dir: Path
    questions: Path
    min_similarity: float  # calibrated per collection with eval/evaluate.py


COLLECTIONS = {
    c.key: c
    for c in (
        Collection(
            key="kubernetes-security",
            title="Kubernetes Security Q&A",
            subject="Kubernetes security",
            caption="Answers from 21 official documentation pages, with the passages they came "
                    "from.",
            placeholder="Ask about RBAC, Secrets, network policies, admission control...",
            examples=(
                "Are Kubernetes Secrets encrypted by default?",
                "What is the difference between a Role and a ClusterRole?",
                "What happens when a pod has no NetworkPolicy selecting it?",
                "What is the capital of France?",
            ),
            data_dir=ROOT / "data" / "raw",
            index_dir=ROOT / "data" / "index",
            questions=ROOT / "eval" / "questions.json",
            min_similarity=0.45,
        ),
        Collection(
            key="architecture-patterns",
            title="Architecture & Design Patterns Q&A",
            subject="software architecture, system design and design patterns",
            caption="Answers from open documentation on cloud-native architecture, microservices, "
                    "system design and design patterns, with the passages they came from.",
            placeholder="Ask about patterns, microservices, caching, scaling, resiliency...",
            examples=(
                "When should I use the circuit breaker pattern?",
                "What is the difference between Strategy and State?",
                "What are the trade-offs of database sharding?",
                "What is the capital of France?",
            ),
            data_dir=ROOT / "data" / "collections" / "architecture-patterns",
            index_dir=ROOT / "data" / "index" / "architecture-patterns",
            questions=ROOT / "eval" / "questions_architecture.json",
            min_similarity=0.40,
        ),
    )
}
