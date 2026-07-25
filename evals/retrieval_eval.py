"""Compare the four retrieval strategies on the generated ground truth.

Metrics: hit-rate@5 (is the source chunk in the top 5?) and MRR@5.
Writes evals/retrieval_results.json and prints a table; the best strategy is
what the pipeline defaults to.
"""

import json
import time
from pathlib import Path

from app.rag.retrieval import STRATEGIES, search

GT_PATH = Path(__file__).resolve().parent / "ground_truth.jsonl"
OUT = Path(__file__).resolve().parent / "retrieval_results.json"
K = 5
PROGRESS_EVERY = 20


def evaluate(strategy: str, rows: list[dict]) -> dict:
    hits = 0
    rr_total = 0.0
    t0 = time.time()
    n = len(rows)
    print(f"\n→ {strategy} ({n} queries)…", flush=True)
    for i, row in enumerate(rows, 1):
        results = search(row["query"], strategy=strategy, k=K)
        ids = [r["id"] for r in results]
        if row["chunk_id"] in ids:
            hits += 1
            rr_total += 1 / (ids.index(row["chunk_id"]) + 1)
        if i % PROGRESS_EVERY == 0 or i == n:
            elapsed = time.time() - t0
            rate = elapsed / i
            eta = rate * (n - i)
            print(
                f"  [{i}/{n}] hit@5={hits / i:.3f}  "
                f"{elapsed:.0f}s elapsed  ~{eta:.0f}s left",
                flush=True,
            )
    return {
        "strategy": strategy,
        "hit_rate": round(hits / n, 3),
        "mrr": round(rr_total / n, 3),
        "queries": n,
        "avg_latency_ms": round((time.time() - t0) / n * 1000, 1),
    }


def main() -> None:
    with open(GT_PATH, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f]

    results = []
    for strategy in STRATEGIES:
        res = evaluate(strategy, rows)
        results.append(res)
        print(
            f"{res['strategy']:<14} hit@{K}={res['hit_rate']:.3f}  "
            f"mrr@{K}={res['mrr']:.3f}  {res['avg_latency_ms']}ms/q",
            flush=True,
        )

    best = max(results, key=lambda r: r["mrr"])
    print(f"\nBest by MRR: {best['strategy']}")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"k": K, "results": results, "best": best["strategy"]}, f, indent=2)
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
