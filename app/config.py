"""Shared configuration: paths, model names, provider defaults."""

import json
import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
DATA_PATH = ROOT / "data" / "knowledge_base.jsonl"
CANDIDATE_PATH = ROOT / "data" / "candidate.json"
CANDIDATE_EXAMPLE_PATH = ROOT / "data" / "candidate.example.json"
RUNTIME_DIR = Path(os.environ.get("RUNTIME_DIR", ROOT / ".runtime"))
TRACES_DIR = RUNTIME_DIR / "traces"
DB_PATH = RUNTIME_DIR / "monitoring.db"
OUTPUT_DIR = Path(os.environ.get("OUTPUT_DIR", ROOT / "output"))


@lru_cache(maxsize=1)
def load_candidate() -> dict:
    """Local profile for resume header / company order. Falls back to the example."""
    path = CANDIDATE_PATH if CANDIDATE_PATH.exists() else CANDIDATE_EXAMPLE_PATH
    with open(path, encoding="utf-8") as f:
        profile = json.load(f)
    required = {"name", "contact", "companies", "certifications", "education_note"}
    missing = required - set(profile)
    if missing:
        raise ValueError(f"{path.name} missing keys: {sorted(missing)}")
    for company in profile["companies"]:
        if not {"key", "label"} <= set(company):
            raise ValueError(f"each company needs key + label in {path.name}")
    return profile


def candidate_header(profile: dict | None = None) -> str:
    p = profile or load_candidate()
    lines = [
        f"Name: {p['name']}",
        f"Contact: {p['contact']}",
        "Experience timeline (ground truth, use these exact companies/roles/dates):",
        *[f"- {c['label']}" for c in p["companies"]],
    ]
    return "\n".join(lines)

# QDRANT_URL itself is read in app/qdrant_util.py (default "local" = embedded
# mode, no server needed). Not re-exported here to avoid a second default drifting.
COLLECTION = "career_kb"

DENSE_MODEL = "BAAI/bge-small-en-v1.5"
SPARSE_MODEL = "Qdrant/bm25"
RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"

LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "anthropic")
GENERATION_MODELS = {
    "anthropic": os.environ.get("GENERATION_MODEL") or "claude-sonnet-5",
    "openai": os.environ.get("GENERATION_MODEL") or "gpt-5.2",
}
JUDGE_MODELS = {
    "anthropic": os.environ.get("JUDGE_MODEL") or "claude-haiku-4-5-20251001",
    "openai": os.environ.get("JUDGE_MODEL") or "gpt-5.2-mini",
}

DASHBOARD_HOST = os.environ.get("DASHBOARD_HOST", "127.0.0.1")
DASHBOARD_PORT = int(os.environ.get("DASHBOARD_PORT", "7788"))
