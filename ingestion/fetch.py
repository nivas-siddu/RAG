"""Download the active collection. Usage: COLLECTION=<name> python -m ingestion.fetch"""

import hashlib
import json
import sys
from pathlib import Path

import requests

from config import get_settings
from ingestion.sources import LICENCE_FILES, SOURCES


def download(url: str, session: requests.Session, retries: int = 3) -> bytes:
    for attempt in range(1, retries + 1):
        try:
            response = session.get(url, timeout=30)
            response.raise_for_status()
            return response.content
        except requests.RequestException:
            if attempt == retries:
                raise
    raise AssertionError("unreachable")


def fetch_all(collection: str, data_dir: Path) -> list[str]:
    """Download every document. A missing page is reported, not fatal. Returns failures."""
    data_dir.mkdir(parents=True, exist_ok=True)
    manifest, failed = [], []
    with requests.Session() as session:
        for source in SOURCES[collection]():
            try:
                content = download(source.download, session)
            except requests.RequestException:
                failed.append(source.filename)
                continue
            (data_dir / source.filename).write_bytes(content)
            manifest.append({"file": source.filename, "url": source.url,
                             "sha256": hashlib.sha256(content).hexdigest()})
        for name, url in LICENCE_FILES.get(collection, {}).items():
            (data_dir / "licenses").mkdir(exist_ok=True)
            (data_dir / "licenses" / name).write_bytes(download(url, session))
    (data_dir / "manifest.json").write_text(json.dumps({"documents": manifest}, indent=2))
    print(f"Fetched {len(manifest)} documents into {data_dir}.")
    return failed


if __name__ == "__main__":
    settings = get_settings()
    missing = fetch_all(settings.collection, settings.data_dir)
    if missing:
        sys.exit(f"Download failed for: {', '.join(missing)}")
