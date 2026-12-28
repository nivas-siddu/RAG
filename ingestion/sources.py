"""Corpus manifests. Pinned to exact commits so corpus and eval numbers are reproducible."""

from dataclasses import dataclass

COMMIT = "d443828423edf828d2ce50f05c2d394357c99bf9"  # release-1.37 branch
BASE_URL = f"https://raw.githubusercontent.com/kubernetes/website/{COMMIT}/content/en/docs"
SITE_URL = "https://kubernetes.io/docs"

PAGES = [
    "concepts/security/cloud-native-security",
    "concepts/security/pod-security-standards",
    "concepts/security/pod-security-admission",
    "concepts/security/service-accounts",
    "concepts/security/pod-security-policy",
    "concepts/security/controlling-access",
    "concepts/security/rbac-good-practices",
    "concepts/security/secrets-good-practices",
    "concepts/security/multi-tenancy",
    "concepts/security/hardening-guide/authentication-mechanisms",
    "concepts/security/api-server-bypass-risks",
    "concepts/security/linux-kernel-security-constraints",
    "concepts/security/security-checklist",
    "concepts/security/application-security-checklist",
    "concepts/configuration/secret",
    "concepts/services-networking/network-policies",
    "reference/access-authn-authz/rbac",
    "reference/access-authn-authz/authentication",
    "reference/access-authn-authz/authorization",
    "reference/access-authn-authz/admission-controllers",
    "tasks/administer-cluster/encrypt-data",
]


def doc_id(page: str) -> str:
    return page.rsplit("/", 1)[-1]


@dataclass(frozen=True)
class Source:
    filename: str
    download: str  # pinned raw URL
    url: str  # page a reader can open


def _kubernetes() -> list[Source]:
    return [Source(f"{doc_id(p)}.md", f"{BASE_URL}/{p}.md", f"{SITE_URL}/{p}/") for p in PAGES]


DOTNET = "25862682b8bbf636580ab70f6b28eb39bac8b08a"
PRIMER = "ae9bbd7b02d90b9866215de185217d33f39ab733"
PATTERNS = "4cabb204f240240bea319605a5ffa46ded728001"

CLOUD_NATIVE = [
    "definition", "scale-applications", "communication-patterns",
    "service-to-service-communication", "service-mesh-communication-infrastructure",
    "distributed-data", "relational-vs-nosql-data", "azure-caching", "resiliency",
    "application-resiliency-patterns", "resilient-communications", "observability-patterns",
    "identity", "infrastructure-as-code", "devops", "feature-flags",
]
_ARCH = "architect-microservice-container-applications"
_DDD = "microservice-ddd-cqrs-patterns"
_RESILIENT = "implement-resilient-applications"
MICROSERVICES = [
    f"{_ARCH}/microservices-architecture",
    f"{_ARCH}/data-sovereignty-per-microservice",
    f"{_ARCH}/identify-microservice-domain-model-boundaries",
    f"{_ARCH}/direct-client-to-microservice-communication-versus-the-api-gateway-pattern",
    f"{_ARCH}/communication-in-microservice-architecture",
    f"{_ARCH}/asynchronous-message-based-communication",
    f"{_DDD}/apply-simplified-microservice-cqrs-ddd-patterns",
    f"{_DDD}/ddd-oriented-microservice",
    f"{_DDD}/domain-events-design-implementation",
    f"{_RESILIENT}/partial-failure-strategies",
    f"{_RESILIENT}/implement-retries-exponential-backoff",
    f"{_RESILIENT}/implement-circuit-breaker-pattern",
]
DESIGN_PATTERNS = [
    "singleton", "factory-method", "abstract-factory", "builder", "adapter", "decorator",
    "facade", "proxy", "composite", "bridge", "flyweight", "observer", "strategy", "command",
    "state", "template-method", "chain-of-responsibility", "iterator", "mediator", "memento",
    "visitor", "dependency-injection", "repository", "unit-of-work", "circuit-breaker", "saga",
    "event-sourcing", "command-query-responsibility-segregation", "retry", "throttling",
    "sharding",
]


def _architecture() -> list[Source]:
    sources = []
    for folder, pages in (("cloud-native", CLOUD_NATIVE), ("microservices", MICROSERVICES)):
        for page in pages:
            path = f"docs/architecture/{folder}/{page}"
            sources.append(Source(
                f"{folder}-{doc_id(page)}.md",
                f"https://raw.githubusercontent.com/dotnet/docs/{DOTNET}/{path}.md",
                f"https://github.com/dotnet/docs/blob/{DOTNET}/{path}.md",
            ))
    for name in DESIGN_PATTERNS:
        sources.append(Source(
            f"pattern-{name}.md",
            f"https://raw.githubusercontent.com/iluwatar/java-design-patterns/{PATTERNS}/{name}/README.md",
            f"https://github.com/iluwatar/java-design-patterns/blob/{PATTERNS}/{name}/README.md",
        ))
    sources.append(Source(
        "system-design-primer.md",
        f"https://raw.githubusercontent.com/donnemartin/system-design-primer/{PRIMER}/README.md",
        f"https://github.com/donnemartin/system-design-primer/blob/{PRIMER}/README.md",
    ))
    return sources


LICENCE_FILES = {
    "architecture-patterns": {
        "dotnet-docs.txt": f"https://raw.githubusercontent.com/dotnet/docs/{DOTNET}/LICENSE",
        "java-design-patterns.txt":
            f"https://raw.githubusercontent.com/iluwatar/java-design-patterns/{PATTERNS}/LICENSE.md",
        "system-design-primer.txt":
            f"https://raw.githubusercontent.com/donnemartin/system-design-primer/{PRIMER}/LICENSE.txt",
    },
}
SOURCES = {"kubernetes-security": _kubernetes, "architecture-patterns": _architecture}
