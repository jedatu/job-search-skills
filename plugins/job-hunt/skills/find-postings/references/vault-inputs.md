# Vault inputs

`profile/searches.yaml`

```yaml
version: 1
tracks:
  <name>:                       # e.g. em, ic
    titles_keep: [..]           # title must contain one of these (case-insensitive)
    titles_drop: [..]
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
  ats_search: {enabled: true}
  aggregator: {enabled: true, provider: jsearch,   # or jobspipe
               max_requests: 20, max_pages: 2,     # jsearch
               max_results: 50, page_size: 25}     # jobspipe
  indeed_connector: {enabled: false}
```

`setup-profile` (later) writes both files. Until then the applicant creates them. Their
absence stops this skill.
