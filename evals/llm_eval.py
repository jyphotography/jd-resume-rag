"""LLM evaluation: compare resume-prompt variants (v1 baseline vs v2 grounded)
across sample JDs, scored by an LLM judge on grounding / relevance / ats / clarity,
plus the deterministic ATS keyword coverage. Writes evals/llm_results.json.

Needs an API key. The committed results file documents the comparison for reviewers.
"""

import json
from pathlib import Path

from app.config import JUDGE_MODELS, LLM_PROVIDER
from app.pipeline import run_match
from app.rag import prompts
from app.rag.providers import complete, extract_json

JD_DIR = Path(__file__).resolve().parent / "sample_jds"
OUT = Path(__file__).resolve().parent / "llm_results.json"
JUDGE_DIMS = ("grounding", "relevance", "ats", "clarity")


def judge(result: dict) -> dict:
    resp = complete(
        prompts.JUDGE_RESUME.format(
            jd_parsed=json.dumps(result["jd"], ensure_ascii=False),
            evidence="\n".join(c["text"][:400] for c in result["evidence"]),
            resume=result["resume_md"],
        ),
        model=JUDGE_MODELS[LLM_PROVIDER],
    )
    return extract_json(resp["text"])


def main() -> None:
    rows = []
    for jd_file in sorted(JD_DIR.glob("*.md")):
        jd_text = jd_file.read_text(encoding="utf-8")
        for variant in prompts.RESUME_PROMPTS:
            print(f"Running {jd_file.stem} with resume prompt {variant}…")
            result = run_match(jd_text, resume_prompt=variant)
            scores = judge(result)
            rows.append(
                {
                    "jd": jd_file.stem,
                    "variant": variant,
                    "ats_coverage": result["ats"]["coverage"],
                    **{d: scores.get(d) for d in JUDGE_DIMS},
                    "judge_comment": scores.get("comment", ""),
                }
            )

    summary = {}
    for variant in prompts.RESUME_PROMPTS:
        vr = [r for r in rows if r["variant"] == variant]
        summary[variant] = {
            "avg_judge": round(
                sum(sum(r[d] for d in JUDGE_DIMS) for r in vr) / (len(vr) * len(JUDGE_DIMS)), 2
            ),
            "avg_ats_coverage": round(sum(r["ats_coverage"] for r in vr) / len(vr), 3),
        }
        print(f"{variant}: {summary[variant]}")

    best = max(summary, key=lambda v: summary[v]["avg_judge"])
    print(f"\nBest prompt variant: {best}")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"rows": rows, "summary": summary, "best": best}, f, indent=2)
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
