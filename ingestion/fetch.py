"""Download the corpus into data/raw. Usage: python -m ingestion.fetch"""

import hashlib
import json
import sys
from pathlib import Path

import requests

from config import get_settings
from ingestion.sources import BASE_URL, COMMIT, PAGES, SITE_URL, doc_id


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


def fetch_all(data_dir: Path) -> int:
    data_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    with requests.Session() as session:
        for page in PAGES:
            content = download(f"{BASE_URL}/{page}.md", session)
            filename = f"{doc_id(page)}.md"
            (data_dir / filename).write_bytes(content)
            manifest.append(
                {
                    "file": filename,
                    "url": f"{SITE_URL}/{page}/",
                    "sha256": hashlib.sha256(content).hexdigest(),
                }
            )
            print(f"  {filename:45s} {len(content):>8,} bytes")
    (data_dir / "manifest.json").write_text(
        json.dumps({"commit": COMMIT, "license": "CC BY 4.0", "documents": manifest}, indent=2)
    )
    return len(manifest)


if __name__ == "__main__":
    try:
        count = fetch_all(get_settings().data_dir)
    except requests.RequestException as exc:
        sys.exit(f"Download failed: {exc}")
    print(f"Fetched {count} documents.")
