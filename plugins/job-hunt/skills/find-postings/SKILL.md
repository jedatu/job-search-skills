---
name: find-postings
description: Use when the daily routine or the applicant asks to find new job postings, run the search, run the portals, check the ATS boards, or compare job aggregators. Runs every enabled portal from the vault's search criteria, applies one shared filter, and writes postings for ingest-postings plus run reports.
---

# find-postings

Finds postings. It does not write postings to the vault: `ingest-postings` is the only writer of postings. This skill hands it a JSONL file and writes only run reports.

## Inputs

- Vault path.
- `<vault>/profile/searches.yaml` (all criteria) and `profile/portals.yaml` (switches and company boards). Formats: `references/vault-inputs.md`.
- Env secrets for the aggregator only: `JSEARCH_API_KEY` or `JOBSPIPE_API_KEY`. Hosts must be on the environment allowlist: `references/portals.md`.

## Steps

1. Check that both profile files exist and `PyYAML` imports. If anything is missing, say exactly what and stop.
2. Run the code portals (Greenhouse, Lever, Ashby feeds and the chosen aggregator):
   `python3 scripts/find_postings.py --vault <vault> --out <work>/postings.jsonl`
   Add `--portal <name>` to run one. Exit 2 means a portal was `blocked` or `error`: report each failure line to the applicant and keep going with the postings found.
3. If `ats_search` is enabled, run the site search with WebSearch:
   `python3 scripts/ats_search.py translate --vault <vault>` prints the `site:` queries. Run each, save the result URLs to a file, then
   `python3 scripts/ats_search.py harvest --vault <vault> --urls <file>` lists boards not yet watched. Propose them to the applicant. Add them to `profile/portals.yaml` only after approval. Individual result pages that are on a watched board are already covered by the feeds.
4. If `indeed_connector` is enabled, call the Indeed connector with the titles and locations from `searches.yaml`. Map each result to the source contract (`references/source-contract.md`), pass it through the shared filter, and append to the same JSONL. Never scrape LinkedIn, Indeed or Workday pages, and never read Google results pages.
5. Hand `<work>/postings.jsonl` to `ingest-postings`. If that skill is not built yet, stop here and give the applicant the file path.
6. For every query, the run report line already went to `postings/runs/YYYY-MM.jsonl` (step 2). Write the same kind of line for steps 3 and 4 (`portal`, `query`, `pages`, `results`, `stop_reason`). Commit the runs file only.

## Checks

- Every line in the JSONL has `source`, `url`, `company`, `title`, `text`.
- Each portal run has a report line with a `stop_reason` of `no_more_pages`, `page_limit`, `blocked` or `error`.
- Nothing was written to `postings/inbox/` or the ledger by this skill.
- A `blocked` or `error` line is shown to the applicant, never hidden.

## Aggregator test

To pick between JSearch and JobsPipe, see `references/aggregator-test.md`.

## Tests

`python3 -I tests/run_tests.py` runs offline against `examples/vault` with fictional fixtures.
