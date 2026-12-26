# job-search-skills

Skills for running a job search with an AI agent: tailoring resumes and cover letters
from approved resume bases and banks, ranking job postings against personal criteria, tracking
applications, and preparing for interviews.

This repo holds **instructions and scripts only**. Its skills read and write a separate,
private vault (`job-search-data`) using the paths described under "Vault contract" below.
This repo is public. **No personal data goes here, ever.**

## Repo layout

```
.claude-plugin/
  marketplace.json          # lists the plugin(s) in this repo
plugins/
  job-hunt/
    .claude-plugin/
      plugin.json           # name, version, description
    skills/
      <skill-name>/
        SKILL.md            # required: frontmatter + instructions
        scripts/            # optional: helpers the skill runs
        references/         # optional: longer docs the skill loads on demand
    README.md
tools/
  build-denylist.py         # builds the uncommitted local denylist from a vault's profile/
  check-denylist.py         # fails if any tracked file holds a denylist value
examples/
  vault/                    # fake sample vault for testing; fictional person only
AGENTS.md
CLAUDE.md                   # contains only: @AGENTS.md
README.md
```

## Planned skills

| Skill | Does |
|---|---|
| `setup-profile` | Builds and refreshes the bases, banks, criteria, searches and portal switches in the vault |
| `check-resume` | Fails any resume text not in the bases or banks; strips bold first |
| `find-postings` | Discovers new company boards, runs every enabled portal and the sweep of all public ATS boards through the shared filter and the ranking prefilter; writes run reports |
| `ingest-postings` | The only writer of postings: schema check, key, ledger check, inbox notes |
| `rank-postings` | Gates, 0 to 100 score, reason codes, stretch flag, requirements |
| `note-leads` | Reads new links from the shared Apple Note on the Mac, finds each employer posting, ingests and ranks it, clears the link |
| `reconsider` | Re-scores passed postings from the ledger |
| `tailor-resume` | Picks the EM or IC base, reorders, swaps bank bullets, light bold |
| `cover-letter` | Drafts the letter and its reasoning file; applies coedits |
| `build-pdf` | Renders resume and letter PDFs |
| `outreach` | Finds one cold contact and drafts a short note; never sends |
| `track-application` | Creates packets as draft, gates draft to ready on the checks, updates application notes, prints the closing links block |
| `mail-check` | Turns job-hunt email into status changes, sent marks and ingested alerts; never sends |
| `company-prep` | Builds the company cheat sheet and talking points |
| `review-outcomes` | Reviews reason codes, picks and outcomes; proposes criteria changes for approval |
| `pipeline-dashboard` | Builds the dashboard page from the vault and republishes it as an artifact |

## Where applicant data comes from

All applicant-specific data and settings come from the private vault repo, never from this repo. That includes contact details, salary values, resumes, the career narrative, approved banks, location order, work authorization, scope, tracks, search criteria, portal switches and overrides of scoring defaults.

- Every skill and script takes the vault path as input and reads the profile from `<vault>/profile/`.
- This repo holds the system: skills, scripts, style rules, scoring defaults (`rank-postings/references/defaults.yaml`), the portal list and each portal's translation step, and generic guidance.
- Portals hold no search criteria. Each portal's translation step turns `profile/searches.yaml` into that portal's query format. Criteria a portal cannot apply are applied by the shared filter after fetching. An unknown value passes the filter.
- `examples/vault/` is a fictional sample profile. Every skill and portal must run against it unchanged.
- A commit check fails on any value from an uncommitted local denylist built from the real profile.

## Vault contract

Skills assume this layout in the vault. Change it here and in the vault's `CLAUDE.md`
together.

- `profile/`, the only folder that holds applicant facts: `applicant.md`, `career-narrative.md`,
  `career-index.md`, `resume-em.md`, `resume-ic.md`, `bullet-bank.md`, `summary-bank.md`,
  `criteria.yaml`, `skills.yaml`, `ranking-rubric.md` (optional), `note-leads.yaml` (optional), `searches.yaml`, `portals.yaml`, `application-answers.md`
- `postings/inbox/`, `postings/shortlist/`, `postings/ledger/YYYY-MM.jsonl`,
  `postings/runs/YYYY-MM.jsonl`, `postings/boards.jsonl` (company job boards found by discovery,
  append-only, written by `find-postings`). There is no full-text archive of postings.
- `applications/YYYY-MM/<company>-<role>/` with `application.md`, `posting.md`, `resume.md`,
  `cover-letter.md`, `cover-letter-reasoning.md`, `contact.md`, and when an interview comes up
  `company-cheat-sheet.md` and `talking-points.md`
- `YYYY-MM` is the month the packet was created. The folder never moves, so status changes never rename a path. Pending and archived are views in the dashboard, not folders.
- `reviews/YYYY-MM-DD.md`
- `prep-materials/`, `linkedin/`, `communication/`, `tracking/mail-checks/`

Posting and application notes also carry a derived `tags:` list (`company/…`, `vertical/…`, `skill/…`) written by `ingest-postings/scripts/graph_tags.py`; never wikilinks.

Note formats (frontmatter fields, ledger line shape) are defined in the vault's `CLAUDE.md`.
Skills must read those fields by name and must not invent new ones without updating both files.

## Rules for every skill

1. **No personal data in this repo.** No names, contact details, employers' internal info,
   salaries, resumes, or real postings I've applied to. Examples use the fictional person
   in `examples/vault/`.
2. **Skills never send anything.** Messages and applications are saved as drafts.
3. **Skills never invent resume content.** Resume text comes from `profile/resume-em.md`,
   `resume-ic.md`, `bullet-bank.md` and `summary-bank.md`. New wording is proposed in chat
   and added to a bank only after the applicant approves it.
4. **Fail loudly.** If a vault file, connector, or tool is missing, say exactly what's
   missing and stop. No placeholders, mocks, or guesses.
5. **Deterministic work goes in scripts.** Hashing, deduplication, resume wording checks, and
   ledger writes belong in `scripts/`, not in prose instructions.

## Writing a skill

- Folder name, the `name` field in frontmatter, and the skill's name are all the same
  kebab-case string.
- The `description` field says **when to use the skill**, in one or two sentences. It decides
  when the skill gets picked, so name the situations and trigger words.
- Keep `SKILL.md` short: steps, inputs, outputs, and checks. Move long reference material
  to `references/` and say when to load it.
- Each skill ends with a verification step (run `check-resume` on any resume output, validate frontmatter,
  confirm files were written).

## Scripts

- Python 3, standard library only unless a dependency is really needed. If it is, list it
  at the top of the script and in the plugin README.
- Every script takes the vault path as an argument; nothing is hard-coded.
- Scripts print a short summary and exit non-zero on failure.

## Testing and release

- Test against `examples/vault/`, never a real vault, in this repo's CI or examples.
- Run `claude plugin validate --strict plugins/job-hunt` before every commit.
- Bump `version` in `plugin.json` for every release; installs don't update otherwise.
- Commit messages: `<skill>: <what changed>`, for example `rank-postings: add remote filter`.
