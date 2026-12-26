# Daily search routine

The prompt for the cloud scheduled task that keeps the pipeline full. Creating the task needs the
applicant's approval; this file only defines what it runs. The routine never sends or submits anything.

## Environment

- Vault repo `job-search-data` and this plugin installed.
- Allowlisted hosts: `boards-api.greenhouse.io`, `api.lever.co`, `api.ashbyhq.com`, `hn.algolia.com`. Add `api.openwebninja.com` only if the aggregator is on.
- Secrets: `JSEARCH_API_KEY` only if the aggregator is on.
- Python 3.10 or newer with PyYAML.

## Prompt

```
Run the daily job search against the vault at <vault path>.
1. Pull the vault. Use find-postings in its order: every ATS site search, each with its
   allowed_domains filter (all of them; the harvest step fails when one is missing), the Hacker News boards, then the code portals with
   the sweep. Show any blocked or error stop reasons and any query not run in the report.
2. Hand the postings file to ingest-postings.
3. Run rank-postings on everything the ingest wrote.
4. Commit only postings/inbox, postings/shortlist, postings/ledger, postings/runs and
   postings/boards.jsonl. Pull, then push.
5. Run pipeline-dashboard to rebuild and republish the dashboard.
6. Report in this order: new postings found (watched boards and sweep apart), how many gated
   and why, the shortlist (company, title, score, reasons, stretch) with Strong 75+ first,
   boards added today, site searches run out of the total, portals that failed.
Never write to profile/. Never send or submit anything. New boards found by the site search or
Hacker News go to postings/boards.jsonl through the scripts; do not edit profile/portals.yaml.
If a vault file, secret or host is missing, say exactly what and stop.
```

## Order and health

Find, ingest, rank, then the dashboard. A run with zero new postings is
reported as such, not as success: say which portals returned results.
