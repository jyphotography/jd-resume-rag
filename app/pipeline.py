"""The observable JD→resume pipeline.

Steps: jd_parse → query_rewrite → retrieve → match_score → gap_analysis →
resume_generate → ats_check. Each step notifies observer(kind, data) — the
dashboard streams these as SSE and the Tracer writes them to JSONL. The
pipeline itself knows nothing about UI or storage.
"""

import json
import time

from app import resume_builder
from app.config import candidate_header, load_candidate
from app.procedural_memory import load_skills
from app.rag import prompts
from app.rag.providers import complete, extract_json
from app.rag.retrieval import search
from app.tracing import Tracer, compose

QUERIES_PER_JD = 5
CHUNKS_PER_QUERY = 6
MAX_EVIDENCE = 14

tracer = Tracer()


def _evidence_block(evidence: list[dict]) -> str:
    return "\n".join(
        json.dumps(
            {k: c.get(k) for k in ("id", "company", "role", "dates", "text")},
            ensure_ascii=False,
        )
        for c in evidence
    )


def ats_check(resume_md: str, keywords: list[str]) -> dict:
    low = resume_md.lower()
    present = [k for k in keywords if k.lower() in low]
    missing = [k for k in keywords if k.lower() not in low]
    coverage = round(len(present) / len(keywords), 3) if keywords else 1.0
    return {"coverage": coverage, "present": present, "missing": missing}


def run_match(
    jd_text: str,
    observer=None,
    strategy: str = "hybrid_rerank",
    resume_prompt: str = prompts.DEFAULT_RESUME_PROMPT,
    provider: str | None = None,
) -> dict:
    notify = compose(observer, tracer.event)
    usage = {"input_tokens": 0, "output_tokens": 0, "calls": 0}
    timings: dict[str, float] = {}

    def llm(prompt: str, **kw) -> dict:
        resp = complete(prompt, provider=provider, **kw)
        usage["input_tokens"] += resp["input_tokens"]
        usage["output_tokens"] += resp["output_tokens"]
        usage["calls"] += 1
        notify(
            "llm",
            {
                "model": resp["model"],
                "provider": resp["provider"],
                "in": resp["input_tokens"],
                "out": resp["output_tokens"],
            },
        )
        return resp

    def step(name: str):
        notify("step", {"step": name, "status": "start"})
        timings[name] = time.time()

    def done(name: str, **summary):
        timings[name] = round(time.time() - timings[name], 2)
        notify("step", {"step": name, "status": "done", "seconds": timings[name], **summary})

    run_id = tracer.start_run(
        {"jd_preview": jd_text[:150], "strategy": strategy, "resume_prompt": resume_prompt}
    )
    try:
        step("jd_parse")
        jd = extract_json(llm(prompts.JD_PARSE.format(jd=jd_text))["text"])
        done("jd_parse", title=jd.get("title"), must_have=len(jd.get("must_have", [])))

        step("query_rewrite")
        q = extract_json(
            llm(
                prompts.QUERY_REWRITE.format(
                    n=QUERIES_PER_JD,
                    title=jd.get("title"),
                    seniority=jd.get("seniority"),
                    must_have=jd.get("must_have"),
                    responsibilities=jd.get("responsibilities"),
                )
            )["text"]
        )
        queries = q["queries"][:QUERIES_PER_JD]
        done("query_rewrite", queries=queries)

        step("retrieve")
        merged: dict[str, dict] = {}
        for query in queries:
            for hit in search(query, strategy=strategy, k=CHUNKS_PER_QUERY):
                prev = merged.get(hit["id"])
                if prev is None or hit["score"] > prev["score"]:
                    merged[hit["id"]] = hit
        evidence = sorted(merged.values(), key=lambda h: h["score"], reverse=True)[:MAX_EVIDENCE]
        done("retrieve", strategy=strategy, unique_chunks=len(merged), kept=len(evidence))

        jd_parsed = json.dumps(jd, ensure_ascii=False)
        ev_block = _evidence_block(evidence)

        step("match_score")
        match = extract_json(
            llm(prompts.MATCH_SCORE.format(jd_parsed=jd_parsed, evidence=ev_block))["text"]
        )
        done("match_score", overall=match.get("overall_score"))

        step("gap_analysis")
        done("gap_analysis", gaps=match.get("gaps", []))

        step("resume_generate")
        if resume_prompt == "select":
            pool = resume_builder.load_pool()
            profile = load_candidate()
            selection = extract_json(
                llm(
                    prompts.RESUME_SELECT.format(
                        procedures=load_skills(),
                        candidate=candidate_header(profile),
                        jd_parsed=jd_parsed,
                        pool=resume_builder.pool_block(pool),
                        skills=resume_builder.skills_block(),
                    ),
                    max_tokens=2500,
                )["text"]
            )
            resume_md = resume_builder.build_resume(selection, pool)
        else:
            resume_md = llm(
                prompts.RESUME_PROMPTS[resume_prompt].format(
                    jd_parsed=jd_parsed,
                    evidence=ev_block,
                    header=candidate_header(),
                ),
                max_tokens=4000,
            )["text"]
        done("resume_generate", chars=len(resume_md))

        step("ats_check")
        ats = ats_check(resume_md, jd.get("ats_keywords", []))
        done("ats_check", coverage=ats["coverage"], missing=ats["missing"])

        saved_path = resume_builder.save_resume(
            resume_md, jd.get("title"), match.get("overall_score")
        )

        result = {
            "run_id": run_id,
            "jd": jd,
            "queries": queries,
            "evidence": evidence,
            "match": match,
            "resume_md": resume_md,
            "saved_path": saved_path,
            "ats": ats,
            "usage": usage,
            "timings": timings,
            "strategy": strategy,
            "resume_prompt": resume_prompt,
        }
        tracer.end_run(
            {"ok": True, "overall_score": match.get("overall_score"), "usage": usage}
        )
        return result
    except Exception as e:
        tracer.end_run({"ok": False, "error": f"{type(e).__name__}: {e}"})
        raise
