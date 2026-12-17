# Reasoning file format

`applications/YYYY-MM/<company>-<role>/cover-letter-reasoning.md`. It ties each part of the letter to its approved source and to the posting's words it gives evidence for. The applicant sees a two-column view of it, printed by `cover_letter.py table`: the letter text and the posting's words. The other columns stay in this file for the check.

```markdown
---
hook: approved
---
| Part | Letter text | Posting | Source | Why |
| --- | --- | --- | --- | --- |
| Opening | I am a software engineer and architect with 15+ years of building production software. | The Staff Engineer sets architecture | summary: s-opener | IC posting, so the IC opener. |
| Hook | Telemetry pipelines fail at the retry loop nobody watches, so I treat the design records and the tracing as one job. | architecture for the telemetry pipeline | applicant | Approved in chat. |
| Bullet: Architecture | Set the architecture for the telemetry pipeline | sets architecture for the telemetry pipeline | resume: acme-architecture | The posting names pipeline architecture first. |
| Close | Thank you for your consideration | - | fixed | The standard close. |
```

- Frontmatter: `hook` is `approved`, `none` or `pending`. `pending` fails the check, so the packet stays `draft` until the applicant approves a hook or says "no hook".
- Rows, in this order: Opening, Hook only when approved, one `Bullet: <label>` per bullet with the letter's label, Close.
- `Letter text` quotes at least 12 characters from the letter. The Hook row quotes the whole hook.
- `Posting` quotes at least 12 characters of the posting's exact words that the part gives evidence for. `check` confirms the quote is in `posting.md`. The Close row has `-`.
- `Source`:
  - Opening: `summary: <slot>`, the summary bank slot of the frame sentence.
  - Hook: `applicant`, or `company: <https URL>` when it states a company fact.
  - Bullet: `resume: <fact ID>`, the bullet bank fact whose wording the bullet copies.
  - Close: `fixed`.
- `Why` names the posting requirement the part answers. Never put a salary or the walk-away figure here.
