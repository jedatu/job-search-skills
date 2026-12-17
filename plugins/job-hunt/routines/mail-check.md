# Twice-daily mail check routine

The prompt for the cloud scheduled tasks that keep application statuses current and catch alert emails.
Creating the tasks needs the applicant's approval; this file only defines what they run. The routine never
sends, replies to, labels, archives or deletes email, and never submits anything.

## Environment

- Vault repo `job-search-data` and this plugin installed.
- The Gmail connector enabled for the task.
- Allowlisted hosts for finding official listings: `boards-api.greenhouse.io`, `api.lever.co`, `api.ashbyhq.com`.
- Python 3.10 or newer with PyYAML (rank-postings).

## Schedule

Two runs a day, offset from the daily search (8:43 AM America/Detroit) so they do not push at once: 7:30 AM and 4:30 PM America/Detroit. The applicant picks the times when approving.

## Prompt

```
Run the mail check against the vault at <vault path>.
1. Pull the vault. Use mail-check: search the Gmail label since the last run, classify each message,
   and run the script's dry run, then the real run.
2. Hand any official listings from alert emails to ingest-postings, then rank-postings.
3. Commit only applications/, postings/ and tracking/mail-checks/. Pull, then push.
4. If the real run or rank-postings printed "dashboard: stale" or ranked anything, run pipeline-dashboard:
   rebuild and republish the same "Job search dashboard" artifact.
5. Report in this order: needs action now (screens, interviews, assessments, incomplete notices,
   anything unmatched), changes recorded, new postings from alerts, noise counts.
Never send, reply to, label, archive or delete email. Never write to profile/.
If the Gmail connector, a vault file or a host is missing, say exactly what and stop.
A run with no new mail is reported as such, with the window searched.
```

## Order and health

Mail check runs before the day's packets are opened, so a rejection or confirmation is recorded first.
A run that cannot reach Gmail is a failure, not a quiet day.
