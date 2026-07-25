# Resume skills section

Procedural memory for grouping the Skills section from semantic skill chunks
and evidenced tools — never from improvisation.

## Goal

Produce 4–6 skill categories whose items are grounded in SKILL GROUPS and/or
the selected bullet pool, leading with ATS keywords the evidence actually
supports.

## Steps

1. Collect candidate skill tokens from SKILL GROUPS (semantic memory).
2. Collect tools/tech nouns evidenced in the selected bullets.
3. Intersect with the JD `ats_keywords` and `must_have` list — lead categories
   with keywords that appear in that intersection.
4. Group into 4–6 categories (e.g. Orchestration, Cloud, MLOps, Languages).
5. Drop any item not present in skill groups or bullet text (case-insensitive
   substring match is enough).

## Hard constraints

- Never invent a skill, library, or certification.
- Prefer exact ATS phrasing when the evidence supports it.
- Empty categories are not allowed — omit them instead.
