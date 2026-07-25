"""Export the private career knowledge base into data/knowledge_base.jsonl.

Reads markdown source files from the private career repo (CAREER_REPO env var),
splits them into retrieval-sized chunks with metadata, applies the private
anonymization map (real client/product names -> public-safe aliases), verifies
no forbidden term survives, and writes the local (gitignored) dataset.

Source paths and employer metadata come from data/export_layout.json
(gitignored; copy from export_layout.example.json). Most users can skip this
module and start from data/knowledge_base.example.jsonl instead.

Usage:  CAREER_REPO=~/path/to/private-career-repo python -m ingest.export_source
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CAREER_REPO = Path(os.environ.get("CAREER_REPO", "~/Projects/career-resume-repo")).expanduser()
OUT_PATH = ROOT / "data" / "knowledge_base.jsonl"
LAYOUT_PATH = ROOT / "data" / "export_layout.json"
LAYOUT_EXAMPLE_PATH = ROOT / "data" / "export_layout.example.json"

TAGS_RE = re.compile(r"`\[tags:\s*([^\]]+)\]`")
CJK_RE = re.compile(r"[一-鿿]")
ASIDE_RE = re.compile(r"\*\(→[^)]*\)\*|\*\*\(fill in real figure\)\*\*")


def load_layout() -> dict:
    path = LAYOUT_PATH if LAYOUT_PATH.exists() else LAYOUT_EXAMPLE_PATH
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_anonymizer() -> tuple[list[tuple[str, str]], list[str]]:
    with open(CAREER_REPO / "anonymization-map.json", encoding="utf-8") as f:
        m = json.load(f)
    return [(a, b) for a, b in m["replacements"]], m["forbidden"]


def anonymize(text: str, rules: list[tuple[str, str]]) -> str:
    for old, new in rules:
        text = text.replace(old, new)
    return ASIDE_RE.sub("", text)


def drop_cjk_lines(text: str) -> str:
    """Remove lines that are mostly Chinese meta-commentary (embeddings are English)."""
    kept = []
    for line in text.splitlines():
        cjk = len(CJK_RE.findall(line))
        if cjk and cjk / max(len(line.strip()), 1) > 0.15:
            continue
        kept.append(line)
    return "\n".join(kept).strip()


def slugify(text: str, limit: int = 48) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:limit].rstrip("-")


def parse_experience(path: Path) -> list[dict]:
    """One chunk per tagged bullet from a master-experience company file."""
    lines = path.read_text(encoding="utf-8").splitlines()
    header = lines[0].lstrip("# ").strip()
    company, _, role = (p.strip() for p in header.partition("—"))
    dates = ""
    for line in lines[:5]:
        if line.startswith("**Dates:**"):
            dates = line.removeprefix("**Dates:**").strip()

    chunks: list[dict] = []
    bullet: list[str] = []
    in_bullets = False
    for line in lines:
        if line.startswith("## "):
            in_bullets = line.startswith("## Bullets")
            continue
        if not in_bullets:
            continue
        m = TAGS_RE.search(line)
        if m and bullet:
            text = " ".join(part.strip("- ").strip() for part in bullet if part.strip())
            tags = [t.strip() for t in m.group(1).split(",")]
            chunks.append(
                {
                    "type": "bullet",
                    "company": company,
                    "role": role,
                    "dates": dates,
                    "tags": tags,
                    "title": f"{company}: {text[:70]}…" if len(text) > 70 else f"{company}: {text}",
                    "text": text,
                }
            )
            bullet = []
        elif line.strip().startswith("- ") and not bullet:
            bullet = [line]
        elif bullet and line.strip() and not line.strip().startswith("*("):
            bullet.append(line)
    return chunks


SKIP_STORY_SECTIONS = ("Cross-story", "Numbers to have", "Gaps to fill")


def split_h2(text: str) -> list[tuple[str, str]]:
    sections = []
    for block in re.split(r"^## ", text, flags=re.M)[1:]:
        title, _, body = block.partition("\n")
        sections.append((title.strip(), body.strip()))
    return sections


def parse_stories(path: Path, company: str, role: str, dates: str) -> list[dict]:
    """Chunk per story subsection (### heading); story preamble = overview chunk."""
    chunks = []
    for title, body in split_h2(path.read_text(encoding="utf-8")):
        if title.startswith(SKIP_STORY_SECTIONS):
            continue
        parts = re.split(r"^### ", body, flags=re.M)
        preamble = drop_cjk_lines(parts[0])
        if preamble:
            chunks.append({"title": f"{title} — overview", "text": preamble})
        for part in parts[1:]:
            sub, _, sub_body = part.partition("\n")
            sub_body = drop_cjk_lines(sub_body)
            if sub_body:
                chunks.append({"title": f"{title} — {sub.strip()}", "text": sub_body})
    for c in chunks:
        c.update(type="story", company=company, role=role, dates=dates, tags=["FDE", "Client-facing"])
    return chunks


def parse_deep_dive(path: Path, company: str, role: str, dates: str) -> list[dict]:
    chunks = []
    for title, body in split_h2(path.read_text(encoding="utf-8")):
        m = TAGS_RE.search(body)
        tags = [t.strip() for t in m.group(1).split(",")] if m else []
        text = TAGS_RE.sub("", body).strip()
        chunks.append(
            {
                "type": "project-doc",
                "company": company,
                "role": role,
                "dates": dates,
                "tags": tags,
                "title": title,
                "text": text,
            }
        )
    return chunks


def parse_skills(path: Path) -> list[dict]:
    chunks = []
    for title, body in split_h2(path.read_text(encoding="utf-8")):
        body = drop_cjk_lines(body)
        if not body:
            continue
        chunks.append(
            {
                "type": "skill",
                "company": "",
                "role": "",
                "dates": "",
                "tags": ["Skills"],
                "title": f"Skills — {title}",
                "text": f"Skill category: {title}. {body}",
            }
        )
    return chunks


def parse_minerva(path: Path) -> list[dict]:
    chunks = []
    for title, body in split_h2(path.read_text(encoding="utf-8")):
        body = drop_cjk_lines(body)
        if body:
            chunks.append(
                {
                    "type": "story",
                    "company": "",
                    "role": "",
                    "dates": "",
                    "tags": ["FDE", "Narrative"],
                    "title": f"FDE narrative — {title}",
                    "text": body,
                }
            )
    return chunks


def main() -> None:
    layout = load_layout()
    rules, forbidden = load_anonymizer()

    chunks: list[dict] = []
    for rel in layout["experience_files"]:
        chunks += parse_experience(CAREER_REPO / rel)
    stories = layout["stories"]
    chunks += parse_stories(
        CAREER_REPO / stories["file"],
        company=stories["company"],
        role=stories["role"],
        dates=stories["dates"],
    )
    dive = layout["deep_dive"]
    chunks += parse_deep_dive(
        CAREER_REPO / dive["file"],
        company=dive["company"],
        role=dive["role"],
        dates=dive["dates"],
    )
    chunks += parse_skills(CAREER_REPO / layout["skills_file"])
    chunks += parse_minerva(CAREER_REPO / layout["narrative_file"])

    seen: set[str] = set()
    for c in chunks:
        c["title"] = anonymize(c["title"], rules).strip()
        c["text"] = anonymize(c["text"], rules).strip()
        base = slugify(f"{c['company'] or c['type']}-{c['title']}")
        cid, n = base, 2
        while cid in seen:
            cid, n = f"{base}-{n}", n + 1
        seen.add(cid)
        c["id"] = cid

    leaks = [
        (c["id"], term)
        for c in chunks
        for term in forbidden
        if term.lower() in (c["title"] + " " + c["text"]).lower()
    ]
    if leaks:
        for cid, term in leaks:
            print(f"LEAK: forbidden term {term!r} in chunk {cid}", file=sys.stderr)
        sys.exit(1)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    by_type: dict[str, int] = {}
    for c in chunks:
        by_type[c["type"]] = by_type.get(c["type"], 0) + 1
    print(f"Wrote {len(chunks)} chunks to {OUT_PATH} — {by_type}")


if __name__ == "__main__":
    main()
