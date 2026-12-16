# Reasoning file format

`applications/YYYY-MM/<company>-<role>/cover-letter-reasoning.md`. It records why each part of the letter says what it says, so the applicant can audit a claim and `check` can verify it.

```markdown
---
opening: C
company_fact: no
personal_connection: no
---
| Part | Letter text | Source | Why |
| --- | --- | --- | --- |
| Opening | a run of at least 12 characters quoted from the paragraph | resume: acme-architecture | Why this proof for this posting. |
| Bullet: Architecture | quoted run from the bullet | resume: acme-architecture | The requirement it answers. |
| Close | a quoted run from the close | applicant | Logistics the posting leaves open. |
```

- Frontmatter: `opening` is A, B or C. `company_fact` is yes or no. A requires yes. `personal_connection` is yes or no.
- One row per opening paragraph, one per bullet, one for the close. The greeting, lead-in and signature are fixed and have no row.
- `Letter text` must be quoted from the letter, at least 12 characters.
- `Source` starts with a kind and a colon:
  - `resume: <fact ID>` for a bank or base fact.
  - `narrative: <heading>` for a section of `career-narrative.md`. The heading must exist.
  - `company: <https URL>` for a company fact. Opening rows only.
  - `posting`, `applicant`, `fixed` for the posting, applicant.md or fixed wording. No colon needed.
- `Why` says what the paragraph does for this posting. Never put a salary or the walk-away figure here.
- The opening (A, B or C) is recorded here. Another application at the same company must not reuse it.
