# Source contract

Every portal emits one JSON object per line.

Required: `source`, `url`, `company`, `title`, `text` (all non-empty strings).

Optional, used by the shared filter and later by ranking: `location`, `remote` (bool),
`posted` (ISO date or epoch), `salary` (as posted), `pay_min`, `pay_max` (annual USD
numbers when known; `lib.posting` writes `salary` from them when a portal gives only numbers),
`apply_is_direct`, `publisher`. `ingest-postings` owns the final schema
and may ignore extras.

## Run report line

One line per query per run, appended to `postings/runs/YYYY-MM.jsonl`:

```json
{"run_id":"","ts":"","portal":"","query":"","pages":1,"results":0,"stop_reason":"no_more_pages","kept":0,"dropped":{"title:not_in_keep":2}}
```

`stop_reason`: `no_more_pages`, `page_limit`, `blocked` or `error`. `error` and `blocked`
lines also carry `error`. Aggregator lines may carry `credits_remaining`.

## Shared filter

Drops only: a missing required field, a title with no keep term or with a drop term, an
excluded keyword in the title, a posting older than `max_age_days`, and a known pay top
below `pay.min_base_usd` when the applicant set one. Unknown values pass. Location is not
filtered: ranking orders by location and relocation lowers a score, not fails it.
