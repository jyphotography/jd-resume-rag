"""The local dataset must be schema-valid (copy from knowledge_base.example.jsonl)."""

import json

from app.config import DATA_PATH

REQUIRED_KEYS = {"id", "type", "company", "role", "dates", "tags", "title", "text"}
KNOWN_TYPES = {"bullet", "story", "project-doc", "skill"}
# Public-safe subset of the private forbidden list (real names live only in the
# private repo's anonymization map; these are the ones safe to assert on here).
PUBLICLY_CHECKABLE = ["$XM", "(注", "面试"]


def load():
    with open(DATA_PATH, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def test_dataset_exists_and_schema():
    chunks = load()
    assert len(chunks) >= 8, "copy data/knowledge_base.example.jsonl → data/knowledge_base.jsonl"
    for c in chunks:
        assert REQUIRED_KEYS <= set(c), f"missing keys in {c.get('id')}"
        assert c["type"] in KNOWN_TYPES, f"unknown type {c['type']!r} in {c.get('id')}"
        assert c["text"].strip(), f"empty text in {c['id']}"


def test_ids_unique():
    ids = [c["id"] for c in load()]
    assert len(ids) == len(set(ids))


def test_no_placeholder_or_chinese_meta_leaks():
    for c in load():
        blob = c["title"] + " " + c["text"]
        for term in PUBLICLY_CHECKABLE:
            assert term not in blob, f"{term!r} leaked into {c['id']}"


def test_bullets_cover_multiple_companies():
    companies = {c["company"] for c in load() if c["type"] == "bullet" and c["company"]}
    assert len(companies) >= 2
