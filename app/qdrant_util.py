"""Qdrant client factory.

QDRANT_URL=http://host:6333 -> server mode (docker compose).
QDRANT_URL=local (or unset)  -> embedded local mode, stored under .runtime/qdrant —
no Docker needed for local development. Local mode is single-process: don't run
ingest and the dashboard against it at the same time.
"""

import os

from qdrant_client import QdrantClient

from app.config import RUNTIME_DIR

_client: QdrantClient | None = None


def get_client() -> QdrantClient:
    global _client
    if _client is None:
        url = os.environ.get("QDRANT_URL", "local")
        if url == "local":
            path = RUNTIME_DIR / "qdrant"
            path.mkdir(parents=True, exist_ok=True)
            _client = QdrantClient(path=str(path))
        else:
            _client = QdrantClient(url=url)
    return _client


def close_client() -> None:
    """Close the shared client before process exit (avoids __del__ shutdown noise)."""
    global _client
    if _client is not None:
        _client.close()
        _client = None
