# Resume bullet selection

Procedural memory for choosing which semantic-memory achievement bullets appear
on a tailored resume. Experience text is never rewritten — only selected by id.

## Goal

For each company in the bullet pool, pick 3–5 bullet ids that best evidence THIS
job description. Order ids most JD-relevant first.

## Steps

1. Read the parsed JD `must_have`, `responsibilities`, and `ats_keywords`.
2. For every company in the pool, score each bullet by overlap with those terms
   (technologies, verbs, domain nouns) and by quantified impact (%, $, time, scale).
3. Prefer bullets that cover hard requirements over nice-to-haves.
4. Select 3–5 ids per company. Always include every company that has bullets —
   do not drop employers.
5. Copy ids exactly from the pool. Never invent an id. Never paraphrase bullet text.

## Hard constraints

- Output only ids that exist in BULLET POOL.
- Do not invent employers, dates, metrics, or tools.
- If two bullets are near-duplicates, keep the stronger quantified one.
