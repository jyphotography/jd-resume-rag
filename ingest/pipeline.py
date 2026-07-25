"""Ingest the knowledge base into Qdrant with dense + sparse (BM25) vectors.

Idempotent: recreates the collection and upserts every chunk with a
deterministic UUID derived from the chunk id, so re-running converges to the
same state. Embeddings are computed locally via fastembed (no API cost).

Usage:  python -m ingest.pipeline   (QDRANT_URL env to override server)
"""

import json
import uuid

from qdrant_client import models

from app.config import COLLECTION, DATA_PATH, DENSE_MODEL, SPARSE_MODEL
from app.qdrant_util import close_client, get_client


def load_chunks() -> list[dict]:
    with open(DATA_PATH, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def embed_text(chunk: dict) -> str:
    """Text used for embedding: prepend company/role so JD-style queries land."""
    prefix = " ".join(p for p in (chunk["company"], chunk["role"]) if p)
    return f"{prefix}. {chunk['text']}" if prefix else chunk["text"]


def main() -> None:
    client = get_client()
    try:
        chunks = load_chunks()

        if client.collection_exists(COLLECTION):
            client.delete_collection(COLLECTION)
        client.create_collection(
            collection_name=COLLECTION,
            vectors_config={
                "dense": models.VectorParams(
                    size=client.get_embedding_size(DENSE_MODEL),
                    distance=models.Distance.COSINE,
                )
            },
            sparse_vectors_config={"bm25": models.SparseVectorParams(modifier=models.Modifier.IDF)},
        )

        points = [
            models.PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_URL, chunk["id"])),
                vector={
                    "dense": models.Document(text=embed_text(chunk), model=DENSE_MODEL),
                    "bm25": models.Document(text=embed_text(chunk), model=SPARSE_MODEL),
                },
                payload=chunk,
            )
            for chunk in chunks
        ]
        client.upsert(collection_name=COLLECTION, points=points)
        info = client.get_collection(COLLECTION)
        print(f"Ingested {len(points)} chunks into '{COLLECTION}' ({info.points_count} points)")
    finally:
        close_client()


if __name__ == "__main__":
    main()
