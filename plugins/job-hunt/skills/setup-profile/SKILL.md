---
name: setup-profile
description: Use when a new applicant needs a vault profile built, when an existing profile needs a refresh (new tracks, salary values, searches, portals, banks, resume bases), or when asked to check that the profile is complete. Scaffolds the vault, interviews the applicant, writes profile files only after approval, and validates them.
---

# setup-profile

Builds and refreshes everything under `profile/`, the only place applicant facts live. `scripts/setup_profile.py` scaffolds the vault and validates it. The interview and every wording decision stay in chat.

## Inputs

- Vault path. For a new applicant it may be an empty folder or an empty git repo.
- The applicant's answers, one question at a time. The old resume, a LinkedIn export or a pasted work history is source material. Do not scrape LinkedIn.
- `check-resume` must be installed. `setup-profile` runs it on the bases.

## Steps

1. **Scaffold** a new vault: `python3 scripts/setup_profile.py init --vault <vault> [--dry-run]`. It creates the `profile/` templates, the empty `postings/`, `applications/` and other folders, a generic vault `CLAUDE.md` and a `.gitignore` that excludes PDFs. It never overwrites an existing file. Fields marked `TODO` are the work list.
2. **Interview** in the order in `references/interview.md`: contact and scope, career record, salary, searches, portals, banks, bases. Ask one question at a time, with a clear way to answer. Ask only for facts that change the result.
3. **Draft, show, approve, write.** Show each file change as a table of before and after, then the reason. Write to `profile/` only after the applicant agrees in chat. Refresh requests start the same way: read the file, restate the change, get agreement.
4. **Resume wording.** Never invent it. Bank wording and base text come from the applicant's own resumes and approved sentences. A new sentence is proposed in chat, marked NEW, and added to a bank only after approval. Run the `no-ai-tells` pass on proposed text before showing it.
5. **Record facts as Locked.** When the applicant states or corrects a record fact, write it in `career-narrative.md` under the right employer, marked **Locked** with the date, with what a resume may and may not say. Unknowns are marked **Open**. Add the heading to `career-index.md`.
6. **Validate**: `python3 scripts/setup_profile.py check --vault <vault> [--strict]`. Fix every `x` line with the applicant. Show every `!` warning and say whether it matters.
7. **Commit** only the files for this task to `main` (pull first, push when done). Never commit PDFs. Close with the next action: usually `find-postings` for the first run, or `tailor-resume` for the first pick.

## What `check` covers

- Required and optional profile files exist. Any remaining `TODO` line is a problem.
- `applicant.md` has name, email and phone. Warns when the Job mail, Resume checks or Letter checks sections are missing.
- `criteria.yaml`: integer `criteria_v`, salary `basis`, `target_ask`, `threshold`, `percent_of_range`, threshold not above target, optional `walk_away`, weights that sum to 1.0 when overridden.
- `searches.yaml`: each track has `titles_keep`, locations allow remote or an onsite city, `max_age_days`.
- `portals.yaml`: known portal names, boolean switches, a valid aggregator provider, at least one way to find postings.
- `companies.yaml`: each company type is `tech` or `non_tech`.
- `skills.yaml`: at least one technology, each with `level` strong, some or none and `kind` language or platform; no alias names two technologies.
- `career-narrative.md`: every section is marked Locked or Open. Warns on narrative headings missing from `career-index.md`.
- `check-resume` passes on each resume base.
- Warns on any file outside `profile/` that holds a number equal to the walk-away figure. Posted pay can match by chance, so confirm each. The figure itself is never printed.

`check` reads only. It exits 0 clean, 1 with problems, 2 when the vault folder is missing.

## Rules

- Never write the walk-away figure outside `profile/`, in chat summaries that leave the vault, or in a commit message.
- Never change an existing `profile/` file without the applicant's agreement on the wording.
- Public repo files hold no applicant data. Templates here are blank.

## Tests

`python3 -I tests/run_tests.py` runs offline against `examples/vault` and a scratch vault.
