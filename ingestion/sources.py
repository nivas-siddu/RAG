"""Corpus manifest: Kubernetes security documentation (CC BY 4.0).

Pinned to one commit so the corpus, and therefore the eval numbers, are reproducible.
"""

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
