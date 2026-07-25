"""Retrieval plumbing: all strategies return results; a known query finds its chunk.
Requires the collection to be ingested (make ingest)."""

import pytest

from app.rag.retrieval import STRATEGIES, search


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_strategy_returns_hits(strategy):
    hits = search("data pipeline orchestration with Airflow", strategy=strategy, k=5)
    assert len(hits) >= 3
    assert all({"id", "text", "score"} <= set(h) for h in hits)


def test_known_query_finds_blue_green_chunk():
    hits = search("zero-downtime ML model deployment rollback", strategy="hybrid_rerank", k=5)
    assert any("blue-green" in h["text"].lower() for h in hits[:3])


def test_known_query_finds_client_facing_story():
    hits = search("customer-facing delivery, scoping use cases with client leadership", k=8)
    assert any(h["type"] == "story" for h in hits)
