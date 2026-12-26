# Portals

| Portal | Code | Host to allow | Key |
|---|---|---|---|
| Greenhouse | `portals/ats_feeds.py` | `boards-api.greenhouse.io` | none |
| Lever | `portals/ats_feeds.py` | `api.lever.co` | none |
| Ashby | `portals/ats_feeds.py` | `api.ashbyhq.com` | none |
| Sweep (every public board) | `portals/sweep.py`, `boards.py` | the three ATS hosts | none |
| Hacker News "Who is hiring?" boards | `hn_hiring.py` | `hn.algolia.com` | none |
| JSearch | `portals/jsearch.py` | `api.openwebninja.com` | `JSEARCH_API_KEY` |
| JobsPipe | `portals/jobspipe.py` | `api.jobspipe.dev` | `JOBSPIPE_API_KEY` |
| ATS site search | `portals/ats_search.py` + WebSearch | none | none |
| Indeed connector | tool | connector | connector |

Adding a portal: one module in `portals/` with `run(name, searches, cfg, ctx)` that yields
`(query, postings, pages, stop_reason, error)`, its translation step in the docstring, one
entry in `CODE_PORTALS`, and a test with a fixture.

Sweep: the board directory is `references/boards/<ats>.txt`, built by `refresh_boards.py` from two
MIT-licensed public lists on GitHub (`kalil0321/ats-scrapers`, `edwarddgao/openapply`), merged, lowercased
and checked live. Greenhouse is read in two steps: `GET /v1/boards/<board>/jobs` for the list, then
`GET /v1/boards/<board>/jobs/<id>?pay_transparency=true` only for jobs that pass title, location and date.
Ashby lists unlisted jobs with `isListed: false`; they are skipped. A board answering 404 counts as `dead`,
not as an error. More than 20% of boards blocked or erroring makes the line `blocked` or `error`.

Feed shapes (documented by each vendor): Greenhouse `GET /v1/boards/<board>/jobs?content=true`;
Lever `GET /v0/postings/<board>?mode=json&limit&skip`; Ashby
`GET /posting-api/job-board/<board>?includeCompensation=true`. JSearch `GET
/jsearch/search-v2` with header `x-api-key`; JobsPipe `POST /v1/jobs/search` with a Bearer
token. The ATS feeds and both aggregators were coded from vendor docs and tested offline
only. Confirm each against a live response the first time it runs.
