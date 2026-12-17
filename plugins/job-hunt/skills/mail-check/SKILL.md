---
name: mail-check
description: Use when the applicant asks to check job mail, or in the twice-daily mail routine. Reads the job-hunt Gmail label, turns replies, rejections, screens and confirmations into application status changes and ledger outcomes, hands alert-email postings to ingest-postings, and writes a report. Never sends, labels, archives or deletes email.
---

# mail-check

You read and classify email. `scripts/mail_check.py` does the window, the matching, every note and ledger write, and the report.

## Inputs

- Vault path. `profile/applicant.md` must hold the line ``- Gmail query: `...` `` under Job mail. The Gmail connector must be connected.
- `applications/YYYY-MM/<company>-<role>/application.md` notes (format in the vault's `CLAUDE.md`). If `applications/` is missing or empty, say so: replies are then reported as unmatched and nothing is recorded.

## Hard limits

Use only Gmail search and read tools. Never call send, reply, forward, draft, label, unlabel, archive, spam or trash tools. Anything that needs an answer is described in the report for the applicant to handle. Do not write the private walk-away figure anywhere.

## Steps

1. Check `profile/` exists and the Gmail connector answers. If not, say exactly what is missing and stop.
2. `python3 scripts/mail_check.py window --vault <vault>` prints the search query. If the applicant names a window, replace the date part of the query. Search with it, summary view first. Open a thread only when it could be a reply about an application.
3. Classify each message into one JSON line in `<work>/messages.jsonl` (kinds and fields in `references/kinds.md`). Take `company`, `role`, `req` and `detail` only from the email. A rejection reason in `detail` is quoted and under 15 words. Include the Gmail thread link. Count receipts, security codes, digests and newsletters as `noise`.
4. Alert emails (LinkedIn, Indeed, Glassdoor, Hiring Cafe, ZipRecruiter and similar): for each job, find the company's official listing on its own careers page or ATS board by company and title. Do not scrape LinkedIn, Indeed or Workday. Write the official listing as a line with `source` `mail` and hand the file to `ingest-postings`, then `rank-postings`. If no official listing is found, skip the job and count it as noise.
5. Dry run: `python3 scripts/mail_check.py apply --vault <vault> --input <work>/messages.jsonl --dry-run`. Read the counts and the printed report.
6. Real run: the same command without `--dry-run`, adding `--time <HH:MM>` and `--ingested <N>` from step 4. Exit 2 means some lines were invalid, ambiguous or matched no application. The report lists them under Needs action now. Ask the applicant which application each one belongs to; do not guess.
   - A confirmation sets `status: applied` and `applied`, which marks the packet sent.
   - Status only moves forward. A rejection can follow any open status. Ledger `outcome` is written through `ledger.py`, never directly.
   - Messages already in a note's timeline (`gmail:<id>`) are skipped, so overlapping windows are safe.
7. Commit only `applications/`, `postings/` and `tracking/mail-checks/` for this task. Pull first, push when done.
8. **Dashboard**: when the real run printed `dashboard: stale`, at least one application changed status. Run `pipeline-dashboard` after the push: rebuild and republish the same artifact. This holds in the routine too. If the artifact tools are missing, say so in the report reply.
9. Show the report in the reply, then end with the single most important next action for the search.

## Checks

- The summary counts add up to the lines in the input.
- Each `recorded` message has one new timeline line in its application note, with the right `status` and `status_date`.
- Rerunning the same input prints `recorded 0`.
- The report exists at `tracking/mail-checks/<date>.md`. A second run on the same day appends.
- No email was changed. Nothing outside the paths in step 7 changed.
- When a status changed, the dashboard artifact has a new version.

## Tests

`python3 -I tests/run_tests.py` runs offline against `examples/vault`.
