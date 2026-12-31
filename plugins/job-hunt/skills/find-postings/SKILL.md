---
name: find-postings
description: Use when the daily routine or the applicant asks to find new job postings, run the search, run the portals, sweep every ATS board, find jobs at companies not on the watch list, check the ATS boards, or compare job aggregators. Discovers new company boards, reads every public Greenhouse, Ashby and Lever board, applies the shared filter and the ranking prefilter, and writes postings for ingest-postings plus run reports.
---

# find-postings

Finds postings. It does not write postings to the vault: `ingest-postings` is the only writer of postings. This skill hands it a JSONL file and writes only run reports and the list of discovered boards.

## Inputs

- Vault path.
- `<vault>/profile/searches.yaml` (all criteria) and `profile/portals.yaml` (switches, watched boards, sweep exclusions). Formats: `references/vault-inputs.md`.
- `references/boards/<ats>.txt`, the public board directory the sweep reads, and `<vault>/postings/boards.jsonl`, the boards found since.
- Env secrets for the aggregator only: `JSEARCH_API_KEY` or `JOBSPIPE_API_KEY`. Hosts must be on the environment allowlist: `references/portals.md`.

## Steps

Discovery runs first, so the sweep reads today's new boards the same day.

1. Check that both profile files exist and `PyYAML` imports. If anything is missing, say exactly what and stop.
2. If `ats_search` is enabled, run every site search. Never run a subset and never stop early: the script checks.
   - `python3 scripts/ats_search.py translate --vault <vault>` prints each search's `id`, `query` and `allowed_domains`.
   - Run each with WebSearch: `query` as the query and `allowed_domains` as the domain filter. Never put `site:` in the query text: the tool ignores it and returns other job sites. Save `{"<id>": ["result url", ...]}` with one key per search id, exactly as printed, to `<work>/ats-results.json`. A search with no results gets an empty list.
   - `python3 scripts/ats_search.py harvest --vault <vault> --results <work>/ats-results.json --add` writes a run line per query and adds boards the sweep does not read yet to `postings/boards.jsonl`. Exit 2 lists queries that were not run: run them, add them to the file, and harvest again. If they still cannot run, report each one as failed.
3. Run `python3 scripts/hn_hiring.py --vault <vault> --add`. It adds the boards linked in this month's Hacker News "Who is hiring?" thread. Exit 2: report it as failed and go on.
4. Run the code portals: the watched Greenhouse, Lever and Ashby boards, the sweep and the chosen aggregator:
   `python3 scripts/find_postings.py --vault <vault> --out <work>/postings.jsonl`
   Add `--portal <name>` to run one. After the title rules change, a one-off `--max-age-days 30` recovers still-open postings the old rules dropped; ingest dedupes what the vault already holds. Exit 2 means a portal was `blocked` or `error`: report each failure line to the applicant and keep going with the postings found. The sweep takes about 10 minutes.
   - After all portals, `employer.collapse` folds near-identical roles from one company into one posting (the others are listed under "Also posted as" in its text) and drops a recruiter's repost of a job the employer posts itself, and a relist of a job the vault already holds: same company, title, location and salary under a new link. Recruiter boards that hide the employer are kept; rank-postings marks them `company:recruiter`. The list is `references/boards/recruiters.txt`.
   - The sweep reads every board in the directory, in `postings/boards.jsonl` and linked from a ledger posting, except watched boards and `exclude_companies`. Each posting passes the shared filter and then rank-postings' prefilter (`rank-postings/scripts/prefilter.py`), so only postings that could still reach the shortlist go on. A posting with no pay band or an unclear location is kept and carries `prefilter_flags`. `sweep.relocation: preferred_only` also drops jobs that need a move outside the preferred places; the default, `keep`, follows the ranking formula.
5. If `indeed_connector` is enabled, call the Indeed connector with the titles and locations from `searches.yaml`. Map each result to the source contract (`references/source-contract.md`), pass it through the shared filter, and append to the same JSONL. Never scrape LinkedIn, Indeed or Workday pages, and never read Google results pages.
6. Hand `<work>/postings.jsonl` to `ingest-postings`.
7. Steps 2 to 4 write their own run report lines to `postings/runs/YYYY-MM.jsonl`. Write the same kind of line for step 5 (`portal`, `query`, `pages`, `results`, `stop_reason`). Commit `postings/runs/` and `postings/boards.jsonl` only.

## Refreshing the board directory

About once a month, in its own thread and pull request: `python3 scripts/refresh_boards.py --verify`. It merges the public lists named in the script into `references/boards/` and drops boards whose API answers 404. Needs `raw.githubusercontent.com` and the three ATS hosts.

## Checks

- Every line in the JSONL has `source`, `url`, `company`, `title`, `text`.
- Each portal run has a report line with a `stop_reason` of `no_more_pages`, `page_limit`, `blocked` or `error`.
- The run file has one `ats_search` line per translated query, and no line says `query not run`. If one does, the report says so.
- The `sweep:<ats>` lines show `boards`, `ok`, `dead` and the prefilter's `dropped` counts.
- Nothing was written to `postings/inbox/` or the ledger by this skill.
- A `blocked` or `error` line is shown to the applicant, never hidden.

## Aggregator test

To pick between JSearch and JobsPipe, see `references/aggregator-test.md`.

## Tests

`python3 -I tests/run_tests.py` runs offline against `examples/vault` with fictional fixtures.
