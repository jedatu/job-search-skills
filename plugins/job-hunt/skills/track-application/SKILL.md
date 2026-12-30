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

1. **Create** on a pick: `python3 scripts/track_application.py create --vault <vault> --key <key> [--dry-run]`. It writes `posting.md` and `application.md` (status `draft`), sets the ledger decision to `picked`, and moves the posting note out of the inbox or shortlist. It refuses an existing folder. Next, run the kit session below.
2. **Update** on a change: `python3 scripts/track_application.py update --vault <vault> --app <YYYY-MM/folder> [--status S] [--date D] [--applied D] [--next-step T] [--next-step-date D] [--contact NAME] [--event TEXT]`.
   - Marking `applied` happens only after the applicant says they submitted it. Use their date.
   - Status only moves forward. `rejected` and `withdrawn` can follow any open status and are final. A refusal exits 2; tell the applicant and do not work around it.
   - Ledger `outcome` follows status (screening, interviewing, offer, rejected) through `ledger.py`. Nothing here sets `decision` except create and discard.
   - Other skills record packet events with `--event`, for example `cover letter drafted, hook pending`.
3. **Discard** a draft or ready packet the applicant will not send: `python3 scripts/track_application.py discard --vault <vault> --app <YYYY-MM/folder> [--reason TEXT] [--date D] [--dry-run]`. It sets status `withdrawn`, clears the next step, adds a timeline line `discarded, not applying`, and changes the ledger decision from `picked` to `passed`. The folder stays in git. It refuses any application that is not `draft` or `ready`; for a sent application use `update --status withdrawn`. Do this only when the applicant says to discard it.
4. **Report** with `list [--status S] [--open] [--due DATE]`. Use `--due` with today's date to find next steps that are due. Flag any open application with no next step, unless its newest timeline line ends in `nothing next` (the applicant closed the last step and chose to set none).
5. **Verify**: `python3 scripts/track_application.py check --vault <vault>`. Fix each problem it prints, with the applicant's approval where it means editing a note by hand.
6. Commit only `applications/`, `postings/inbox/`, `postings/shortlist/` and `postings/ledger/` for this task. Pull first, push when done.
7. **Dashboard**: when any command printed `dashboard: stale`, run `pipeline-dashboard` after the push: rebuild and republish the same artifact. `create`, `ready`, `discard` and an `update` that changes status print it; an event, contact or next step alone does not. Several changes in one task need one rebuild, after the last. This step is not optional. If the artifact tools are missing, say so in the reply.
8. Close with the next action for the search: the packet step that follows, or the follow-up that is due.

## Kit session

One packet per session, so the applicant can approve wording as it comes up. Never build packets in a batch or from a routine.

1. `create` makes the folder as `draft`. A draft is not ready to submit, whatever files it holds.
2. `tailor-resume`, then `cover-letter`, then `build-pdf`. Wording that is not in the record goes to the applicant in chat first.
3. `python3 scripts/track_application.py ready --vault <vault> --app <YYYY-MM/folder> [--date D] [--dry-run]`. It moves `draft` to `ready` only when `resume.md`, `cover-letter.md` and both PDFs, under their upload names or the plain ones, exist and are not older than their markdown, check-resume passes with a two page PDF, the letter check passes and the letter PDF is one page. A failure exits 2, lists each problem and leaves the status `draft`. `update --status ready` is refused; this is the only way. A draft cannot go to `applied`; `withdrawn` and `discard` still work.
4. Show the applicant the change table from `tailor-resume` and the two-column letter table from `cover_letter.py table` (letter text and the posting words it answers), in the reply. Then list form questions only they can answer and any claim that stretches the record.
5. End the reply with the closing block from `python3 scripts/track_application.py wrapup --vault <vault> --app <YYYY-MM/folder> --library /mnt/project-files/pdfs/<folder>`, pasted as printed, with every path under "Attach as file cards:" attached to the reply as a file card (`attached_outputs`). Leave that list itself out of the reply. In Project threads, text links to files do not render, so the block has no Resume or Cover letter line and never names or points to the cards; the cards alone carry the files. Do not add such a line by hand. The cards use the short upload names from `build-pdf`. In a plain Code session with no Project, leave out `--library` and the lines are vault-relative links. A session on the applicant's own computer cannot reach the Library: there, run `wrapup` without `--library`, push, and end. The cloud session that started that run then does the cloud step: pull the vault, `TZ=<applicant time zone> build-pdf/scripts/build_pdf.py all --vault <vault> applications/YYYY-MM/<folder>`, which rechecks page counts and writes the short upload copies, then `wrapup --library ... --folder-root <the vault's path on the applicant's computer>`, and posts the block with its file cards. The block's first line, `Folder:`, is the packet folder on the applicant's computer, so they know where the local PDFs are; a local run prints its own path there. The cloud PDFs use Liberation Sans in place of Arial. The block also has the posting URL, the LinkedIn address, the salary line, the range math and the bare number. The amount follows the salary rule in `profile/criteria.yaml`: the band top when it is under the threshold, else the greater of the percent-of-range position and the threshold, rounded to $1,000; with no band, the target ask. When the posting's `salary` field is blank, the band comes from a dollar range in the posting text, and the range math says so. The walk-away figure is never read or printed.
6. PDFs stay out of git. They are rebuilt from the markdown whenever asked, with `build-pdf`. In a cloud session with the applicant's computer linked, copy them into the packet folder on the computer with `device_commit_files`; otherwise print the rebuild command from the wrapup.
   `wrapup --json` prints the same facts as JSON with absolute paths and copies nothing; the Mac app uses it for its to-do Details.

## Checks

- `check` prints `0 problems`. It also flags a packet whose graph `tags:` are out of date (fix: `ingest-postings/scripts/graph_tags.py backfill`).
- After create: one folder, one ledger decision `picked`, the posting note gone from the inbox or shortlist, one timeline line `draft`.
- After ready: status `ready`, timeline line `checks passed, ready to submit`. A failed gate changes nothing.
- After update: one new timeline line per change, and `status_date` matches the newest status line.
- A second identical update changes nothing for status. No email was read or sent.
- After any status change: the dashboard artifact has a new version that shows the new status.

## Tests

`python3 -I tests/run_tests.py` runs offline against `examples/vault`.
