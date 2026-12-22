# Plan format

A JSON file. Every field except `base` is optional. An empty plan rebuilds the base exactly.

```json
{
  "base": "ic",
  "title": "Staff Software Engineer",
  "summary": [
    ["s-opener:2", "s-hands-on:1"],
    ["s-fb-role", "s-fb-architecture"]
  ],
  "skills": [{"label": "Engineering", "terms": ["Architecture", "mentoring"]}, {"label": "Cloud", "terms": ["Kafka", "IaC"]}],
  "jobs": [
    {"match": "Principal", "company": "Fortune", "bullets": ["fb-telemetry-adr", "fb-rest-apis:1"]}
  ],
  "bold": {"fb-storage-cost": "40%"}
}
```

- `base`: `em` or `ic`. Names the vault files `profile/resume-em.md` and `resume-ic.md`.
- `title`: the header title, the only free text. A plain line. Match the posting's title where the record supports it, and never claim a level the record lacks.
- `summary`: paragraphs, each a list of summary-bank IDs. `id:N` picks use N, 1-based, in the order the bank lists them. A bare ID is use 1, normally the default. Leave `summary` out to keep the base summary.
- `skills`: groups of terms. A labeled group, `{"label": ..., "terms": [...]}`, prints as its own line, `Label: Term, term, and term.` Use only the labels on the base, in the base's order, and drop a line the posting does not need. A plain list of terms is an unlabeled sentence, kept for bases without labels. Every term must be on a base or in the bank's allowed list. Use the posting's spelling where the bank allows both, such as IaC or infrastructure as code. Leave out to keep the base skills.
- `jobs`: replaces one job's bullets. `match` is a substring of the job's title line, `company` of its heading. It must hit exactly one job. A bullet ref is a bullet-bank ID, `id:N` as above. A use with several quoted lines prints them all. Jobs not listed keep the base bullets.
- `bold`: fact ID to one phrase. The phrase must appear exactly once in that bullet. One keyword or metric per bullet at most. Bold only what the posting screens for.

## Selection rules

- Use the default wording unless the posting is the alternate's use. An alternate must add a true detail the posting screens for.
- One wording per fact ID, one wording per summary slot. The banks' "Do not pair with" and "Requires" lines hold. The build fails on a break.
- Retired wordings never appear.
- More than one paragraph 1 add-on needs the applicant's approval for that copy, unless the bank records a standing pairing.
- Keep each bullet under the job title the bank lists it under.
- IC cut: take the design and the code. The manager cut takes org scope and decisions. Do not reword a bullet to change its voice. Use an approved IC wording, or propose one in chat.
