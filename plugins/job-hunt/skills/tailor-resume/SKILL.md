---
name: tailor-resume
description: Use when the applicant picks a posting and needs a tailored resume, or asks for a resume for a role. Picks the EM or IC base, reorders bullets, swaps in approved bank wording, sets the header title, adds light bold, and runs check-resume.
---

# tailor-resume

You choose. `scripts/tailor_resume.py` writes the file, so every sentence and bullet comes from a base or a bank word for word. A plan holds IDs and phrases, never new wording.

## Inputs

- Vault path and the posting: `applications/YYYY-MM/<company>-<role>/posting.md`, or the inbox or shortlist note. Read its requirements first.
- Vault files: both bases, both banks, `profile/applicant.md`, `profile/career-index.md`. If `resume-ic.md` is missing and the posting needs the IC base, say so and stop.
- The check-resume skill, in this plugin.

## Steps

1. **Pick the base.** EM for manager postings. IC for Staff, Principal, Lead, AI and forward deployed engineer postings and for Senior Software Engineer. A Staff or Lead posting at a tech company is a stretch (see `profile/coaching-notes.md`). Say so in the reply.
2. **Read the posting** for what it screens for: scope, stack, domain, hands-on level. Pick at most five themes.
3. **See the base and the bank.** `python3 scripts/tailor_resume.py inventory --vault <vault> --base em|ic` lists each bullet and summary sentence with its ID and use number. `python3 scripts/tailor_resume.py bank --vault <vault> --match <word>` lists every wording of an ID, with its use and the pairing rules.
4. **Write the plan** (`references/plan.md` has the format and the selection rules). Reorder so the strongest match leads. Swap in an alternate wording only when its use fits the posting. Keep each job's bullets under its own title. Fortune Brands bullets stay under the title the bank lists them in.
5. **Build:** `python3 scripts/tailor_resume.py build --vault <vault> --plan <plan.json> --out applications/YYYY-MM/<company>-<role>/resume.md`. The script runs check-resume. Exit 1 lists each failure. Fix the plan, not the output.
6. **Page length.** Two pages. The build prints a word count. The base for the same track is the guide. If it is longer, drop the weakest bullets, never shorten wording. After build-pdf exists, render and let check-resume count pages.
7. **Show the changes from the base in a table:** before, after, reason. Name the header title, the base and every swapped or dropped bullet.
8. Run the `no-ai-tells` pass on any new text. New wording is never written here. If the posting needs a sentence the banks lack, propose it in chat, get approval, add it to a bank (ask first), then rebuild.
9. One packet per session. Wording the applicant has not approved is raised in chat before it is written.
10. Hand off: the application folder holds `resume.md`. `cover-letter` and `build-pdf` read it. Record the file with `track-application`.

## Hard limits

- No wording outside the bases and banks. No new employers, dates, metrics or tools.
- No first-person pronouns. Years of experience, dated history cutoff and off-resume employers follow `profile/applicant.md`.
- Never write the private walk-away figure. Never send or submit anything.
- Do not change `profile/` without the applicant's approval.

## Verification

- The build line says PASS. Run `check_resume.py` again on the saved file.
- The file exists at the application folder path and holds the chosen header title.
- `python3 -I tests/run_tests.py` runs offline against `examples/vault`.
