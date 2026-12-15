# Company prep guide

Prep is built when an interview comes up. It serves one conversation: what the company does, what they need, what the applicant can truthfully say, and what to avoid. Both files stay in the application folder and are never sent.

## Where to look

- The company's own site, product and documentation pages, engineering blog, press and investor pages, public filings.
- News coverage found by web search, using the result's public URL.
- Public talks, podcasts and repositories by named interviewers.
- The posting itself and `application.md`.

Do not open LinkedIn, Indeed or Workday pages, and do not log in. A person's title comes from a public page that shows it. The check rejects those hosts as sources. When nothing public was found, write one bullet that says what was searched, with the search page URL as source, rather than guessing.

## company-cheat-sheet.md

```markdown
---
company: Company as in application.md
role: Role as in application.md
built: YYYY-MM-DD
interview: stage and date, or "to confirm"
---
## Company

- What it does, who pays, size, stage. Source: https://...

## Products

- Each product or service the role touches. Source: https://...

## Recent news

- YYYY-MM-DD What happened and why it matters to the role. Source: https://...

## People

- Name, public title, what they own. Source: https://...
```

Rules: four sections, at least one bullet each, every bullet ends with `Source: <https URL>`, news bullets start with a date. Older news is background. Plain statements, no opinion about the company's health.

## talking-points.md

```markdown
---
company: ...
role: ...
built: YYYY-MM-DD
---
## Their needs and my proof

| Their need | Proof | Source | Why it matters |
| --- | --- | --- | --- |
| Need in the posting's words | One or two sentences the applicant can say aloud | narrative: <heading> | Why they will care |

## Questions to ask

- One question per bullet, three to six, each ending in a question mark.

## Claims to avoid

- Each line is something the record does not allow, with the allowed version.

## Gaps

- A need with no Locked proof, and how to answer honestly.
```

Rules:

- Source is `narrative: <heading>` for a Locked section of `career-narrative.md`, or `story: <file>` for a file under `prep-materials/`. The check fails an Open or missing section and a missing file.
- Numbers in Proof appear in the record, the story file or the posting. Never add one.
- Proof is spoken, so first person is fine. Keep it to what the section allows.
- Questions are about the work, the team and the first months. Never pay, never "any other openings".
- Claims to avoid is required. Pull it from the narrative's "may not say" lines.
- Style: plain US English, no em dashes, no parentheticals, no filler words. Run `no-ai-tells`.

## Later rounds

Update both files in place. Move finished news to background, add the new interviewer, and note under Gaps any question the last round exposed. Add a line to the application timeline through `track-application`.
