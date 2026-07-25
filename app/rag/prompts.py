"""Prompt library. Two resume-generation variants (v1/v2) are compared in
evals/llm_eval.py; the winner is what the pipeline uses by default."""

JD_PARSE = """Extract the structure of this job description as JSON:
{{
  "title": "...", "seniority": "...", "company_domain": "...",
  "must_have": ["requirement", ...],        // hard requirements, max 10
  "nice_to_have": ["requirement", ...],     // max 6
  "responsibilities": ["...", ...],          // max 8
  "ats_keywords": ["keyword", ...]           // exact terms an ATS would scan for, max 15
}}
Reply with JSON only.

JOB DESCRIPTION:
{jd}"""

QUERY_REWRITE = """You search a knowledge base of one candidate's career achievements
(quantified bullet points, project stories, skills). Write {n} short search queries that
together cover this job's core requirements. Mix technology terms and responsibility phrases.
Reply as JSON: {{"queries": ["...", ...]}}

JOB: {title} ({seniority})
MUST-HAVE: {must_have}
RESPONSIBILITIES: {responsibilities}"""

MATCH_SCORE = """You assess how well a candidate's evidence matches a job description.

JOB REQUIREMENTS (parsed):
{jd_parsed}

CANDIDATE EVIDENCE (retrieved chunks, each with an id):
{evidence}

Rules: judge ONLY from the evidence given. A requirement is "covered" only if a chunk
clearly demonstrates it, "partial" if adjacent experience exists, else "missing".

Reply as JSON:
{{
  "overall_score": 0-100,
  "verdict": "one-line fit summary",
  "requirements": [
    {{"requirement": "...", "status": "covered|partial|missing",
      "evidence_ids": ["chunk-id"], "note": "one line"}}
  ],
  "strengths": ["top selling points for THIS job, max 4"],
  "gaps": ["honest gaps with a one-line mitigation each, max 4"]
}}"""

# "select" (default): LLM follows procedural skills; Experience bullets are
# inserted VERBATIM by app/resume_builder.py from semantic memory (KB pool).
RESUME_SELECT = """You tailor a resume by SELECTION under PROCEDURES — not free rewriting.
Experience bullets will be inserted VERBATIM from the bullet pool; you only
choose ids and draft Summary + Skills following the procedures.

Reply as JSON:
{{
  "summary": ["line 1", "line 2", "line 3"],
  "skills": [{{"category": "...", "items": ["...", "..."]}}],
  "selection": {{"<company name>": ["bullet-id", "bullet-id", "bullet-id"], ...}}
}}

PROCEDURES (procedural memory — follow exactly):
{procedures}

CANDIDATE (semantic identity):
{candidate}

JOB DESCRIPTION (parsed):
{jd_parsed}

BULLET POOL (semantic achievement bullets):
{pool}

SKILL GROUPS (semantic skill chunks):
{skills}"""

# "rewrite" (A/B baseline): free-form generation, grounded by instruction only
RESUME_V2 = """Write a one-page ATS-optimized resume in markdown.

HARD RULES:
1. Ground every bullet in the CANDIDATE EVIDENCE below — never invent employers, dates,
   numbers, or skills. Keep client anonymizations exactly as written in the evidence.
2. Structure: # Name line, contact line, ## Summary (3 lines max, mirror the job title),
   ## Skills (grouped, ONLY skills present in evidence, lead with the job's ats_keywords
   that the evidence supports), ## Experience (reverse-chronological: company — role — dates,
   3-5 bullets each, strongest and most JD-relevant first), ## Certifications.
3. Each bullet: strong verb + what was done + quantified result. Naturally weave in
   ats_keywords the evidence supports; plain text only (no tables, no images, no columns).
4. Prioritize evidence matching the job's must_have list; drop irrelevant experience
   rather than diluting.

JOB DESCRIPTION (parsed):
{jd_parsed}

CANDIDATE EVIDENCE (chunks with company/role/dates metadata):
{evidence}

CANDIDATE HEADER:
{header}"""

RESUME_PROMPTS = {"select": RESUME_SELECT, "rewrite": RESUME_V2}
DEFAULT_RESUME_PROMPT = "select"

JUDGE_RESUME = """You are grading a generated resume against a job description and the
evidence it must be grounded in. Score each dimension 1-5 (5 best):

- grounding: every claim traceable to the evidence; no invented facts
- relevance: content prioritized for THIS job's requirements
- ats: keyword coverage + clean structure (plain text, standard sections)
- clarity: concise quantified bullets, no filler

JOB (parsed): {jd_parsed}
EVIDENCE: {evidence}
RESUME: {resume}

Reply as JSON: {{"grounding": n, "relevance": n, "ats": n, "clarity": n,
"comment": "one line"}}"""
