"""Procedural assembly for selection-based resumes.

This module *is* procedural memory in code: fixed company order, verbatim
bullet insert, min/max counts, and grounding filters. Semantic memory supplies
the facts — `data/candidate.json` (identity) and `data/knowledge_base.jsonl`
(achievement bullets + skill chunks). The LLM only proposes Summary/Skills
text and bullet ids under `skills/*.md` procedures; Experience body text is
never invented here.
"""

import json
import re
import time

from app.config import DATA_PATH, OUTPUT_DIR, load_candidate

MIN_BULLETS, MAX_BULLETS = 3, 5


def company_order() -> list[str]:
    return [c["key"] for c in load_candidate()["companies"]]


def load_pool() -> dict[str, list[dict]]:
    """All bullet chunks grouped by canonical company key, preserving source order."""
    order = company_order()
    pool: dict[str, list[dict]] = {name: [] for name in order}
    with open(DATA_PATH, encoding="utf-8") as f:
        for line in f:
            c = json.loads(line)
            if c["type"] != "bullet":
                continue
            for name in order:
                if name.lower() in c["company"].lower():
                    pool[name].append(c)
                    break
    return pool


def pool_block(pool: dict[str, list[dict]]) -> str:
    return "\n".join(
        json.dumps({"id": c["id"], "company": c["company"], "text": c["text"]}, ensure_ascii=False)
        for chunks in pool.values()
        for c in chunks
    )


def skills_block() -> str:
    lines = []
    with open(DATA_PATH, encoding="utf-8") as f:
        for line in f:
            c = json.loads(line)
            if c["type"] == "skill" and "NOT included" not in c["title"]:
                lines.append(c["text"])
    return "\n".join(lines)


def semantic_skill_lexicon(pool: dict[str, list[dict]] | None = None) -> str:
    """Lowercased blob of semantic skill + bullet text used to ground skill items."""
    parts = [skills_block()]
    for chunks in (pool or load_pool()).values():
        parts.extend(c["text"] for c in chunks)
    return "\n".join(parts).lower()


def _pick_bullets(selected_ids: list[str], chunks: list[dict]) -> list[dict]:
    """Keep only known ids (drop hallucinations), cap at MAX, top up to MIN."""
    by_id = {c["id"]: c for c in chunks}
    if not isinstance(selected_ids, list):
        selected_ids = []
    valid = [i for i in selected_ids if isinstance(i, str) and i in by_id]
    picked = [by_id[i] for i in dict.fromkeys(valid)][:MAX_BULLETS]
    for c in chunks:  # top up to the minimum in source order
        if len(picked) >= MIN_BULLETS:
            break
        if c not in picked:
            picked.append(c)
    return picked


def ground_skill_groups(skills: list, lexicon: str) -> list[dict]:
    """Drop skill items not evidenced in semantic skill/bullet text."""
    grounded = []
    for group in skills or []:
        if not isinstance(group, dict):
            continue
        items = []
        for item in group.get("items") or []:
            if not isinstance(item, str):
                continue
            token = item.strip()
            if token and token.lower() in lexicon:
                items.append(token)
        if items:
            grounded.append({"category": group.get("category", "Skills"), "items": items})
    return grounded


def build_resume(selection: dict, pool: dict[str, list[dict]]) -> str:
    """Assemble the final markdown from the LLM's selection JSON."""
    profile = load_candidate()
    lexicon = semantic_skill_lexicon(pool)
    md = [f"# {profile['name']}", profile["contact"], "", "## Summary"]
    md += [line.strip() for line in selection.get("summary", []) if line.strip()][:3]

    md += ["", "## Skills"]
    for group in ground_skill_groups(selection.get("skills"), lexicon):
        items = ", ".join(group["items"])
        md.append(f"- **{group['category']}:** {items}")

    md += ["", "## Experience"]
    sel_map = selection.get("selection", {}) or {}
    for name in company_order():
        chunks = pool[name]
        if not chunks:
            continue
        ids = next((v for k, v in sel_map.items() if name.lower() in str(k).lower()), [])
        meta = chunks[0]
        md += ["", f"### {meta['company']} — {meta['role']}", f"*{meta['dates']}*"]
        md += [f"- {c['text']}" for c in _pick_bullets(ids, chunks)]

    md += ["", "## Certifications"]
    md += [f"- {cert}" for cert in profile["certifications"]]
    md += ["", "## Education", profile["education_note"]]
    return "\n".join(md)


def save_resume(resume_md: str, jd_title: str, score) -> str:
    """Write the resume to the output folder; returns the path."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", (jd_title or "resume").lower()).strip("-")[:40]
    path = OUTPUT_DIR / f"{time.strftime('%Y%m%d-%H%M%S')}_{slug}_score{score}.md"
    path.write_text(resume_md, encoding="utf-8")
    return str(path)
