---
name: outreach
description: Use when the applicant picks a posting and needs a cold contact, or asks to find the hiring manager or a recruiter, or to draft or redo a short note to a person at the company. Finds one contact from public sources and drafts a two- or three-sentence note. Drafts only, never sends.
---

# outreach

You find one person and draft one short note. `scripts/outreach.py` checks the file. The note is saved as markdown in `contact.md`. The applicant decides whether to send it and sends it by hand.

## Inputs

- Vault path and the application folder `applications/YYYY-MM/<company>-<role>/`. It must hold `posting.md` and `application.md`. Run `tailor-resume` first so the note matches `resume.md`.
- Vault files: `profile/applicant.md`, `career-narrative.md`, both banks, both bases. If one is missing, say which and stop.
- `references/guide.md`: who to pick, where to look, the note shape and the file format. Read it before the first draft in a session.

## Steps

1. **Pick the target.** Hiring manager of the team in the posting first, then a recruiter for the role, then an engineer on that team. Take the person's name and title only from a public page that shows they hold the role: the posting, the company's team or engineering blog page, a conference talk, a public repository. Keep the URL.
2. **Do not scrape.** Never open or fetch LinkedIn, Indeed or Workday pages, and never log in anywhere. A LinkedIn profile URL may be recorded only when a public web search result or the applicant supplies it. The applicant confirms the person is still there. If no person can be found from public pages, say so, and write no file. Ask the applicant for a name.
3. **Choose one proof.** Run `python3 ../cover-letter/scripts/cover_letter.py facts --vault <vault> --match <word>` for the posting's top requirement. Use one Locked fact from the record. Numbers come from the record. Open sections are not ready.
4. **Draft the note** in the shape from the guide: greeting, then two or three sentences. One proof, the role named, one small question. No attachment, link, pay or request for a referral outright.
5. **Run the `no-ai-tells` pass** on the note.
6. **Write** `applications/YYYY-MM/<company>-<role>/contact.md` with its frontmatter, `## Note` and `## Why this person`. Status is `drafted`.
7. **Check:** `python3 scripts/outreach.py check --vault <vault> --app applications/YYYY-MM/<company>-<role>`. Exit 1 lists each failure. Fix the file, never the script.
8. **Record it** with `track-application`: `update --app <folder> --contact "<name>" --event "contact drafted: <role>, <channel>"`. When the applicant says they sent it, `--event "contact note sent"` and set contact `status: sent` by hand with their approval. Replies come through `mail-check` or the applicant.
9. **Tell the applicant** who the person is, why, the channel, the note, and any warning from `check`. Say it is a draft, give its path, and say the applicant sends it. Close with the next action.

## Hard limits

- Never send, post, connect, email or message. No Gmail send or draft-to-recipient. The note lives only in `contact.md`.
- Never scrape LinkedIn, Indeed or Workday, and never guess an email address.
- One contact per application. Never contact someone already the contact on another application without telling the applicant.
- Facts only from the record. No new employer, date, metric or tool. No salary and never the private walk-away figure.
- Applicant-banned phrases and employers (`## Resume checks`, `## Letter checks` in `profile/applicant.md`) apply to the note.
- Do not change `profile/` without approval.

## Verification

- `check` prints PASS and `contact.md` exists in the application folder.
- `python3 -I tests/run_tests.py` runs offline against `examples/vault`.
