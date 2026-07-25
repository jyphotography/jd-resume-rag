"""Pipeline plumbing with a scripted LLM (no API key, no network LLM calls).
Verifies: step ordering, observer events, trace JSONL, result schema, ats_check."""

import json

import pytest

import app.pipeline as pipeline
from app.pipeline import ats_check, run_match

SAMPLE_JD = "Senior MLOps Engineer: SageMaker, blue-green deployment, Airflow, Python."

CANNED = {
    "Extract the structure": json.dumps(
        {
            "title": "Senior MLOps Engineer",
            "seniority": "Senior",
            "company_domain": "tech",
            "must_have": ["SageMaker", "Python"],
            "nice_to_have": ["Airflow"],
            "responsibilities": ["deploy models"],
            "ats_keywords": ["SageMaker", "Python", "Airflow", "MLOps"],
        }
    ),
    "search queries": json.dumps({"queries": ["SageMaker deployment", "Airflow orchestration"]}),
    "assess how well": json.dumps(
        {
            "overall_score": 82,
            "verdict": "strong fit",
            "requirements": [
                {
                    "requirement": "SageMaker",
                    "status": "covered",
                    "evidence_ids": ["x"],
                    "note": "ok",
                }
            ],
            "strengths": ["MLOps depth"],
            "gaps": ["none major"],
        }
    ),
    "by SELECTION": json.dumps(
        {
            "summary": ["MLOps engineer.", "10 years across SageMaker Python Airflow.", "Ships safely."],
            "skills": [
                {
                    "category": "MLOps",
                    "items": ["SageMaker", "Python", "Airflow", "MLOps", "InventedFramework"],
                }
            ],
            "selection": {"fake-co": ["not-a-real-id"]},  # unknown ids dropped; builder tops up
        }
    ),
    "resume": "# Alex Example\nSageMaker Python Airflow MLOps resume body.",
}


def scripted_complete(prompt, **kw):
    for needle, reply in CANNED.items():
        if needle in prompt:
            return {
                "text": reply,
                "input_tokens": 10,
                "output_tokens": 5,
                "provider": "scripted",
                "model": "scripted",
            }
    raise AssertionError(f"unexpected prompt: {prompt[:80]}")


@pytest.fixture
def scripted(monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline, "complete", scripted_complete)
    monkeypatch.setattr(pipeline.tracer, "dir", tmp_path)
    monkeypatch.setattr(pipeline.resume_builder, "OUTPUT_DIR", tmp_path / "output")
    return tmp_path


def test_run_match_end_to_end(scripted):
    events = []
    result = run_match(SAMPLE_JD, observer=lambda kind, data: events.append((kind, data)))

    assert result["match"]["overall_score"] == 82
    assert result["ats"]["coverage"] == 1.0
    assert result["usage"]["calls"] == 4
    assert len(result["evidence"]) >= 3

    steps = [d["step"] for k, d in events if k == "step" and d["status"] == "done"]
    assert steps == [
        "jd_parse",
        "query_rewrite",
        "retrieve",
        "match_score",
        "gap_analysis",
        "resume_generate",
        "ats_check",
    ]

    trace_files = list(scripted.glob("*.jsonl"))
    assert len(trace_files) == 1
    lines = [json.loads(line) for line in trace_files[0].read_text().splitlines()]
    assert lines[0]["type"] == "run_start"
    assert lines[-1]["type"] == "run_end" and lines[-1]["ok"] is True
    assert all(line["run_id"] == result["run_id"] for line in lines)

    # selection mode: fixed template, ≥3 verbatim bullets per company, saved to output
    md = result["resume_md"]
    for section in ("## Summary", "## Skills", "## Experience", "## Certifications"):
        assert section in md
    assert "InventedFramework" not in md
    from app.resume_builder import company_order, load_pool

    pool = load_pool()
    for company in company_order():
        verbatim = [c for c in pool[company] if f"- {c['text']}" in md]
        assert len(verbatim) >= 3, f"{company}: only {len(verbatim)} verbatim bullets"
    assert (scripted / "output").exists() and result["saved_path"].endswith(".md")


def test_ats_check_counts_keywords():
    res = ats_check("Built pipelines with Airflow and Python.", ["Airflow", "Python", "Spark"])
    assert res["coverage"] == pytest.approx(2 / 3, abs=0.001)
    assert res["missing"] == ["Spark"]
