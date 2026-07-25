"""Retrieval strategies over the career knowledge base.

Four strategies, compared head-to-head in evals/retrieval_eval.py:
  keyword       — BM25 sparse vectors only
  dense         — bge-small dense vectors only
  hybrid        — dense + sparse prefetch fused with RRF (bonus: hybrid search)
  hybrid_rerank — hybrid top-N re-scored by a cross-encoder (bonus: re-ranking)
"""

from functools import lru_cache

from qdrant_client import models

from app.config import COLLECTION, DENSE_MODEL, RERANK_MODEL, SPARSE_MODEL
from app.qdrant_util import get_client

STRATEGIES = ("keyword", "dense", "hybrid", "hybrid_rerank")
RERANK_POOL = 20


@lru_cache(maxsize=1)
def _cross_encoder():
    from fastembed.rerank.cross_encoder import TextCrossEncoder

    return TextCrossEncoder(model_name=RERANK_MODEL)


def _hit(point) -> dict:
    return {**point.payload, "score": round(float(point.score), 4)}


def search(query: str, strategy: str = "hybrid_rerank", k: int = 8) -> list[dict]:
    client = get_client()
    dense = models.Document(text=query, model=DENSE_MODEL)
    sparse = models.Document(text=query, model=SPARSE_MODEL)

    if strategy == "keyword":
        res = client.query_points(COLLECTION, query=sparse, using="bm25", limit=k)
    elif strategy == "dense":
        res = client.query_points(COLLECTION, query=dense, using="dense", limit=k)
    elif strategy in ("hybrid", "hybrid_rerank"):
        pool = RERANK_POOL if strategy == "hybrid_rerank" else k
        res = client.query_points(
            COLLECTION,
            prefetch=[
                models.Prefetch(query=dense, using="dense", limit=pool * 2),
                models.Prefetch(query=sparse, using="bm25", limit=pool * 2),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=pool,
        )
    else:
        raise ValueError(f"unknown strategy: {strategy}")

    hits = [_hit(p) for p in res.points]
    if strategy == "hybrid_rerank" and hits:
        scores = list(_cross_encoder().rerank(query, [h["text"] for h in hits]))
        for h, s in zip(hits, scores):
            h["score"] = round(float(s), 4)
        hits = sorted(hits, key=lambda h: h["score"], reverse=True)[:k]
    return hits
