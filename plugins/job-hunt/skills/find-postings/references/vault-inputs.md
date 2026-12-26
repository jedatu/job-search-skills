# Vault inputs

`profile/searches.yaml`

```yaml
version: 1
tracks:
  <name>:                       # e.g. em, ic
    titles_keep: [..]           # title must contain one of these (case-insensitive)
    titles_drop: [..]           # whole words; drops the title
    titles_drop_soft: [..]      # whole words; drops only a title with no engineering word
                                # (engineer, engineering, software, developer, architect)
locations: {remote: true, onsite: [city, ..], countries: [US]}
keywords: {exclude: [..]}       # matched against the title only
max_age_days: 14
pay: {min_base_usd: 150000}     # optional; drops only when the posted top is known and lower
```

`profile/portals.yaml`

```yaml
version: 1
portals:
  greenhouse: {enabled: true, boards: [slug, ..]}
  lever:      {enabled: true, boards: [slug, ..]}
  ashby:      {enabled: true, boards: [slug, ..]}
  sweep:      {enabled: true,                       # every public board in references/boards/
               exclude_companies: [Name, ..],      # matched to the board slug and company name, any case or spacing
               ats: [greenhouse, ashby, lever],    # optional, default all three
               workers: 8,                         # optional, parallel requests
               relocation: keep}                   # keep (default, the ranking formula) or preferred_only:
                                                   # also drop jobs needing a move outside preferred_places
  ats_search: {enabled: true}
  aggregator: {enabled: true, provider: jsearch,   # or jobspipe
               max_requests: 20, max_pages: 2,     # jsearch
               max_results: 50, page_size: 25}     # jobspipe
  indeed_connector: {enabled: false}
```

`postings/boards.jsonl` (not in `profile/`) is append-only and written only by `boards.add`, called by
`ats_search.py harvest --add` and `hn_hiring.py --add`:

```json
{"ats": "ashby", "board": "examplecorp", "source": "ats_search", "found": "2026-12-26"}
```

`setup-profile` writes both files and validates them. Their
absence stops this skill.
