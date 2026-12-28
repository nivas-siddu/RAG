"""Offline fixtures: a bag-of-words embedder stands in for the real model."""

import math
import re
import zlib

import pytest

from config import Settings
from ingestion.chunking import approx_tokens


class FakeEmbedder:
    name = "fake:bow"

    def embed(self, texts):
        vectors = []
        for text in texts:
            vector = [0.0] * 512
            for word in re.findall(r"[a-z]{3,}", text.lower()):
                vector[zlib.crc32(word.rstrip("s").encode()) % 512] += 1.0
            norm = math.sqrt(sum(v * v for v in vector)) or 1.0
            vectors.append([v / norm for v in vector])
        return vectors

    def count_tokens(self, text):
        return approx_tokens(text)


@pytest.fixture
def settings(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "secrets.md").write_text(
        "---\ntitle: Secrets\n---\n## Encryption\n\nSecrets are stored unencrypted in etcd "
        "by default. Enable encryption at rest to protect secrets.\n"
    )
    (data / "network.md").write_text(
        "---\ntitle: Network Policies\n---\n## Isolation\n\nBy default a pod is non-isolated "
        "for ingress; all inbound connections are allowed.\n"
    )
    return Settings(_env_file=None, data_dir=data, index_dir=tmp_path / "index",
                    min_similarity=0.2)
