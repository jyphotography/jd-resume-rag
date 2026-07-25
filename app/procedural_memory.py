"""Procedural memory: authored how-to skills for resume generation.

Semantic memory (candidate.json + knowledge_base chunks) supplies facts.
These markdown skills supply the *procedure* the LLM must follow when
selecting bullets and drafting Summary/Skills — Experience text is assembled
deterministically in app.resume_builder, not invented here.
"""

from __future__ import annotations

from pathlib import Path

from app.config import ROOT

SKILLS_DIR = ROOT / "skills"

# Default skill set loaded for the select-mode resume path.
RESUME_SKILL_NAMES = (
    "resume-select",
    "resume-summary",
    "resume-skills-section",
)


def load_skill(name: str) -> str:
    """Load one skill file by stem (e.g. 'resume-select' → skills/resume-select.md)."""
    path = SKILLS_DIR / f"{name}.md"
    if not path.is_file():
        raise FileNotFoundError(f"procedural skill missing: {path}")
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"procedural skill empty: {path}")
    return text


def load_skills(*names: str) -> str:
    """Concatenate named skills with clear headings for prompt injection."""
    if not names:
        names = RESUME_SKILL_NAMES
    parts = []
    for name in names:
        body = load_skill(name)
        parts.append(f"### {name}\n\n{body}")
    return "\n\n".join(parts)
