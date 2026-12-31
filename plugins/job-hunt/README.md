# job-hunt plugin

Skills for running a job search with an AI agent. Every skill takes the path of a private
vault and reads the applicant's profile from `<vault>/profile/`. This plugin holds no
applicant data.

Install: `/plugin install job-hunt --marketplace jedatu/job-search-skills`

Update a local install after a release: `/plugin marketplace update job-search-skills`, then
restart Claude Code. An install only updates when `version` in `plugin.json` changes. Cloud
sessions that clone this repo read the skills from `main` and need no install.

## Skills

| Skill | Status |
|---|---|
| `find-postings` | Built (0.1.0; 0.38.0 reads Greenhouse pay bands and writes `salary` from portal pay numbers; 0.48.0 adds the sweep of every public Greenhouse, Ashby and Lever board with the ranking prefilter, board discovery from site search and Hacker News into `postings/boards.jsonl`, and a harvest step that fails when a site search was skipped; 0.52.0 keeps Lever's requirement lists, shows company names, folds near-identical roles, drops recruiter reposts and relists of jobs already in the vault, flags recruiter boards and runs site searches through the search tool's domain filter; 0.60.0 adds `title_match` (level plus role words) and `--max-age-days` for a one-off backfill) |
| `ingest-postings` | Built (0.2.0; 0.9.1 lets a pasted posting omit its URL; 0.16.0 adds `--refresh-text` and the read-the-page rule for leads; 0.56.0 adds `relink_posting.py`, which moves a posting to its official link and keeps the old one in `old_urls`; 0.59.0 lets it correct title, location and pay from the employer's page). Standard library only |
| `rank-postings` | Built (0.3.1; 0.20.0 requires a reason on every ungated judgment; 0.21.0 adds the ranking rubric, Excluded postings, the one-line summary and the preferred-relocation discount; 0.38.0 reads the band from the posting text when `salary` is blank; 0.40.0 tags required, preferred and core technologies and derives gaps from `profile/skills.yaml`, with `retag` for older postings; 0.57.0 requires a plain-words reason as the summary of a gate the agent sets; 0.58.0 lets `reinstate` take a low-score posting; 0.60.0 adds `pay.near_threshold` and `repay`). Needs PyYAML. Reuses `find-postings` `pay_band.py` |
| `note-leads` | Built (0.21.0, renamed from a person-named skill in 0.22.0; 0.57.0 gives Excluded rows with no summary their reason, and `reasons` fills existing ones; 0.59.0 finds the employer's own posting through the applicant's Chrome, adds `relink` for note rows, clears a link pasted twice, and shows Closed instead of Passed for a closed posting). Standard library only. Runs on the applicant's Mac because it reads an Apple Note. Reuses `ingest-postings` helpers |
| `mail-check` | Built (0.4.0; 0.28.0 prints `dashboard: stale` on a status change). Standard library only. Needs the Gmail connector |
| `check-resume` | Built (0.5.0). Standard library only |
| `tailor-resume` | Built (0.5.0). Standard library only. Calls `check-resume` |
| `build-pdf` | Built (0.6.0). Needs reportlab. Calls `check-resume` |
| `cover-letter` | Built (0.7.0); assembles letters from approved wording only (0.27.0). Standard library only. Reuses `check-resume`'s parser |
| `track-application` | Built (0.8.0; 0.18.0 adds discard; 0.28.0 prints `dashboard: stale` on a status change; 0.38.0 wrap-up reads the band from the posting text when `salary` is blank). Standard library only. Reuses `mail-check`, `ledger.py` and `find-postings` `pay_band.py` helpers |
| `outreach` | Built (0.9.0). Standard library only. Drafts only. Reuses `cover-letter` and `check-resume` helpers |
| `review-outcomes` | Built (0.12.0). Needs PyYAML. Reuses `rank-postings`, `ingest-postings` and `mail-check` helpers. Proposes only; the applicant approves each change |
| `reconsider` | Built (0.13.0). Needs PyYAML. Reuses `rank-postings` and `ingest-postings` helpers |
| `pipeline-dashboard` | Built (0.58.0 puts every posting on a tab: Low score, Not scored and Picked stages on Filtered, and Where every posting is on Insights; 0.41.0 compresses reasons to positive icons first, then ❌ gaps, with meanings on hover; 0.37.0 adds to-do Details with the wrap-up and local file buttons in the Mac app; 0.36.0 adds the installable Mac app that acts on the vault; 0.28.0 rebuilds after every application status change; 0.25.0 replaces the Excluded tab with a sortable Filtered tab of passed, gated and ruled-out postings; 0.21.0 adds the summary line; 0.20.0, leads, weeks, tabs, posting age, discard, emoji reasons; 0.40.0 shows skill levels and derived gaps). Needs PyYAML to read `profile/skills.yaml`. Reuses `ingest-postings` and `mail-check` helpers. Publishing needs the artifact tools |
| `company-prep` | Built (0.11.0). Standard library only. Reuses `cover-letter` and `check-resume` helpers. Needs web search; never opens LinkedIn, Indeed or Workday |
| `setup-profile` | Built (0.14.0). Needs PyYAML. Calls `check-resume`. Scaffolds the vault, validates `profile/` |

`routines/daily-search.md` holds the prompt for the daily scheduled task. `routines/mail-check.md` holds the prompt for the twice-daily mail check. `routines/note-leads.md` holds the prompt for the two-hour Mac loop.

The rest are listed in the repo's `AGENTS.md` and are built in PRD order.

## Dependencies

- Python 3.10 or newer.
- `PyYAML` (`pip install pyyaml`), used to read `searches.yaml` and `portals.yaml`.
- `reportlab` (`pip install reportlab`), used by `build-pdf`.

## Secrets (aggregator portal only)

| Variable | Used by | Host to allow on the environment |
|---|---|---|
| `JSEARCH_API_KEY` | `portals/jsearch.py` | `api.openwebninja.com` |
| `JOBSPIPE_API_KEY` or `JOBSPIPE_API_TOKEN` | `portals/jobspipe.py` | `api.jobspipe.dev` |

The public ATS feeds need these hosts on the allowlist and no key:
`boards-api.greenhouse.io`, `api.lever.co`, `api.ashbyhq.com`. Board discovery from Hacker News needs
`hn.algolia.com`; refreshing the board directory needs `raw.githubusercontent.com`.
