"""Generate retrieval ground truth: for each chunk, an LLM writes JD-style
queries whose correct answer is that chunk. Output: evals/ground_truth.jsonl
({"query", "chunk_id"} rows) — consumed by retrieval_eval.py.

Needs an API key. Committed output makes retrieval eval reproducible without one.

Resumable: already-covered chunk_ids in the output file are skipped.
On persistent LLM/JSON failures, the chunk is skipped and the run continues.
"""

import json
import time
from pathlib import Path

from app.config import DATA_PATH, JUDGE_MODELS, LLM_PROVIDER
from app.rag.providers import complete, extract_json

OUT = Path(__file__).resolve().parent / "ground_truth.jsonl"
RETRIES = 3
RETRY_SLEEP_S = 1.5

PROMPT = """This is one entry from a candidate's career knowledge base:

{text}

Write 3 short search queries a recruiter-matching system might issue for which THIS entry
is the best answer. Style: job-description requirement phrases (skills, responsibilities),
not questions. Don't copy rare exact phrases verbatim — paraphrase like a JD would.
Reply as JSON: {{"queries": ["...", "...", "..."]}}"""


def load_done_chunk_ids() -> set[str]:
    if not OUT.exists():
        return set()
    done: set[str] = set()
    with open(OUT, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            done.add(json.loads(line)["chunk_id"])
    return done


def queries_for_chunk(text: str, model: str) -> list[str]:
    last_err: Exception | None = None
    for attempt in range(1, RETRIES + 1):
        reply = ""
        try:
            resp = complete(PROMPT.format(text=text[:1500]), model=model, max_tokens=800)
            reply = resp["text"] or ""
            queries = extract_json(reply)["queries"]
            if not isinstance(queries, list) or not queries:
                raise ValueError(f"empty queries list: {reply[:200]!r}")
            return [str(q) for q in queries[:3]]
        except Exception as e:
            last_err = e
            preview = f" reply={reply[:160]!r}" if reply else ""
            print(f"  attempt {attempt}/{RETRIES} failed: {e}{preview}")
            if attempt < RETRIES:
                time.sleep(RETRY_SLEEP_S * attempt)
    assert last_err is not None
    raise last_err


def main() -> None:
    with open(DATA_PATH, encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f]

    done = load_done_chunk_ids()
    model = JUDGE_MODELS[LLM_PROVIDER]
    written = 0
    skipped = 0

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "a", encoding="utf-8") as out:
        for i, chunk in enumerate(chunks):
            cid = chunk["id"]
            if cid in done:
                print(f"[{i + 1}/{len(chunks)}] {cid}: skip (already in {OUT.name})")
                continue
            try:
                queries = queries_for_chunk(chunk["text"], model)
            except Exception as e:
                skipped += 1
                print(f"[{i + 1}/{len(chunks)}] {cid}: SKIP after retries — {e}")
                continue
            for q in queries:
                out.write(json.dumps({"query": q, "chunk_id": cid}, ensure_ascii=False) + "\n")
            out.flush()
            done.add(cid)
            written += len(queries)
            print(f"[{i + 1}/{len(chunks)}] {cid}: {len(queries)} queries")

    print(f"Done. Appended {written} rows; skipped {skipped} chunks. File: {OUT}")


if __name__ == "__main__":
    main()
