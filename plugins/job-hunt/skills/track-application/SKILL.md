---
name: track-application
description: Use when the applicant picks a posting to apply to, when an application's status, next step, contact or timeline changes, or when asked what is open or due. Creates the application folder and note, updates status and timeline, and lists or checks application notes. Never submits an application.
---

# track-application

Owns `applications/YYYY-MM/<company>-<role>/application.md`. `scripts/track_application.py` does every write. The applicant submits each application by hand; you only record it.

## Inputs

- Vault path. `profile/` must exist.
- To create: the posting's key (or note path) in `postings/inbox/` or `postings/shortlist/`, and a ledger line for that key.
- To update: the application folder (`YYYY-MM/<company>-<role>`, or the bare name when only one month holds it), and what changed. Take dates, next steps and contacts from the applicant or from the email or file they point to. Never guess a status.

Note format and rules: `references/note-format.md`.

## Steps

1. **Create** on a pick: `python3 scripts/track_application.py create --vault <vault> --key <key> [--dry-run]`. It writes `posting.md` and `application.md` (status `ready`), sets the ledger decision to `picked`, and moves the posting note out of the inbox or shortlist. It refuses an existing folder. Next, hand the folder to `tailor-resume`, then `cover-letter`.
2. **Update** on a change: `python3 scripts/track_application.py update --vault <vault> --app <YYYY-MM/folder> [--status S] [--date D] [--applied D] [--next-step T] [--next-step-date D] [--contact NAME] [--event TEXT]`.
   - Marking `applied` happens only after the applicant says they submitted it. Use their date.
   - Status only moves forward. `rejected` and `withdrawn` can follow any open status and are final. A refusal exits 2; tell the applicant and do not work around it.
   - Ledger `outcome` follows status (screening, interviewing, offer, rejected) through `ledger.py`. Nothing here sets `decision` except create and discard.
   - Other skills record packet events with `--event`, for example `cover letter drafted, opening C`.
3. **Discard** a ready packet the applicant will not send: `python3 scripts/track_application.py discard --vault <vault> --app <YYYY-MM/folder> [--reason TEXT] [--date D] [--dry-run]`. It sets status `withdrawn`, clears the next step, adds a timeline line `discarded, not applying`, and changes the ledger decision from `picked` to `passed`. The folder stays in git. It refuses any application that is not `ready`; for a sent application use `update --status withdrawn`. Do this only when the applicant says to discard it.
4. **Report** with `list [--status S] [--open] [--due DATE]`. Use `--due` with today's date to find next steps that are due. Flag any open application with no next step.
5. **Verify**: `python3 scripts/track_application.py check --vault <vault>`. Fix each problem it prints, with the applicant's approval where it means editing a note by hand.
6. Commit only `applications/`, `postings/inbox/`, `postings/shortlist/` and `postings/ledger/` for this task. Pull first, push when done.
7. Close with the next action for the search: the packet step that follows, or the follow-up that is due.

## Checks

- `check` prints `0 problems`. It also flags a packet whose graph `tags:` are out of date (fix: `ingest-postings/scripts/graph_tags.py backfill`).
- After create: one folder, one ledger decision `picked`, the posting note gone from the inbox or shortlist, one timeline line `ready`.
- After update: one new timeline line per change, and `status_date` matches the newest status line.
- A second identical update changes nothing for status. No email was read or sent.

## Tests

`python3 -I tests/run_tests.py` runs offline against `examples/vault`.
