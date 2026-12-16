---
name: company-prep
description: Use when an interview comes up for an application, or the applicant asks to prep for an interview, research a company, build a cheat sheet or talking points, or refresh prep before a later round. Writes company-cheat-sheet.md and talking-points.md in the application folder from public sources and the record. Sends nothing.
---

# company-prep

You research one company and connect the record to its work. `scripts/company_prep.py` checks both files. Prep is built only when an interview opportunity appears, not for every application.

## Inputs

- Vault path and the application folder `applications/YYYY-MM/<company>-<role>/`. It must hold `posting.md` and `application.md`.
- Vault files: `profile/applicant.md`, `career-narrative.md`, `career-index.md`, and any story banks or soundbites in `prep-materials/`. If one is missing, say which and stop.
- `references/guide.md`: file formats, where to look, what to leave out. Read it before the first build in a session.

## Steps

1. **Orient.** Run `python3 scripts/company_prep.py inputs --vault <vault> --app <folder>`. It shows the status, which prep files exist and the story files you may cite. Ask the applicant for the interview stage, date and interviewer names only if they are not in `application.md` or the email they point to. If prep files exist, update them and keep what still holds.
2. **Research the company.** Use web search and public company pages only: the company site, product and docs pages, engineering blog, press page, filings, public talks. Never open or fetch LinkedIn, Indeed or Workday pages and never log in. Keep the URL for every fact. Say plainly what you could not find.
3. **Write `company-cheat-sheet.md`** in the guide's format: company, products, recent news with dates, people. Every bullet ends with `Source: <https URL>`. Name interviewers only when a public page shows their role.
4. **Pick the needs.** From `posting.md` and the cheat sheet, take the three to six things they most need. Use the posting's words.
5. **Match proof.** For each need run `python3 ../cover-letter/scripts/cover_letter.py facts --vault <vault> --match <word>`, then read the narrative section. Use only a Locked section, or a story file in `prep-materials/` that matches one. Open sections are not ready. Numbers come from the record. When no proof exists, list the need under `## Gaps` and say how to answer honestly.
6. **Write `talking-points.md`**: the proof table, three to six questions to ask, claims to avoid, gaps. Take claims to avoid from the narrative's "may not say" lines and from Open sections.
7. **Run the `no-ai-tells` pass** on both files.
8. **Check:** `python3 scripts/company_prep.py check --vault <vault> --app <folder>`. Exit 1 lists each failure. Fix the file, never the script. Warnings need a decision, not silence.
9. **Record it** with `track-application`: `update --app <folder> --event "interview prep built: <stage>"`.
10. **Tell the applicant** the top three things to say, the gaps, the questions, and the paths. Close with the next action, such as rehearsing the first answer out loud.
11. Commit only the two files and the application note. Pull first, push when done.

## Hard limits

- Never send, post or message anyone. Never scrape LinkedIn, Indeed or Workday.
- Facts about the applicant only from the record. No new employer, date, metric or tool. Resume wording is not needed here, but no claim may go beyond a Locked section.
- No salary, and never the private walk-away figure. Pay answers live in `prep-materials/` soundbites, not in these files.
- Applicant-banned phrases and employers (`## Resume checks`, `## Letter checks` in `profile/applicant.md`) apply.
- Do not change `profile/` without approval. A new fact the applicant states goes in the narrative as Locked in that session, after the wording is agreed.

## Verification

- `check` prints PASS and both files exist in the application folder.
- `python3 -I tests/run_tests.py` runs offline against `examples/vault`.
