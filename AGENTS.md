# job-search-skills

Skills for running a job search with an AI agent: tailoring resumes and cover letters
from an approved snippet bank, ranking job postings against personal criteria, tracking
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
examples/
  vault/                    # fake sample vault for testing; fictional person only
AGENTS.md
CLAUDE.md                   # contains only: @AGENTS.md
README.md
```

## Planned skills

| Skill | Does |
|---|---|
| `rank-postings` | Scores `postings/inbox/` against `profile/criteria.yaml`; writes ledger, shortlist |
| `reconsider` | Searches the ledger; re-scores passes when criteria change; promotes picks |
| `tailor-resume` | Builds a tailored resume from approved snippets for one posting |
| `cover-letter` | Drafts a cover letter from approved snippets and narratives |
| `snippet-guard` | Checks generated text against `snippets/approved/`; fails on anything unapproved |
| `outreach` | Drafts emails or LinkedIn messages as drafts only; never sends |
| `track-application` | Creates and updates `applications/<company>-<role>/application.md` |
| `company-prep` | Researches a company and builds an interview prep note and page |
| `pipeline-dashboard` | Builds a dashboard of applications, stages, and response rates |
| `build-pdf` | Renders an ATS-readable PDF from markdown on the local machine |

## Vault contract

Skills assume this layout in the vault. Change it here and in the vault's `CLAUDE.md`
together.

- `profile/resume-master.md`, `profile/criteria.yaml`
- `snippets/approved/`, `snippets/candidates/`
- `narratives/`
- `postings/inbox/`, `postings/shortlist/`, `postings/ledger/YYYY-MM.jsonl`, `postings/raw/YYYY-MM.jsonl.gz`
- `applications/<company>-<role>/` with `application.md`, `posting.md`, `resume.md`, `cover-letter.md`, `notes.md`
- `companies/<company>.md`

Note formats (frontmatter fields, ledger line shape) are defined in the vault's `CLAUDE.md`.
Skills must read those fields by name and must not invent new ones without updating both files.

## Rules for every skill

1. **No personal data in this repo.** No names, contact details, employers' internal info,
   salaries, resumes, or real postings I've applied to. Examples use the fictional person
   in `examples/vault/`.
2. **Skills never send anything.** Messages and applications are saved as drafts.
3. **Skills never invent resume content.** Output text comes from `snippets/approved/`.
   Anything new goes to `snippets/candidates/` for review.
4. **Fail loudly.** If a vault file, connector, or tool is missing, say exactly what's
   missing and stop. No placeholders, mocks, or guesses.
5. **Deterministic work goes in scripts.** Hashing, deduplication, snippet matching, and
   ledger writes belong in `scripts/`, not in prose instructions.

## Writing a skill

- Folder name, the `name` field in frontmatter, and the skill's name are all the same
  kebab-case string.
- The `description` field says **when to use the skill**, in one or two sentences. It decides
  when the skill gets picked, so name the situations and trigger words.
- Keep `SKILL.md` short: steps, inputs, outputs, and checks. Move long reference material
  to `references/` and say when to load it.
- Each skill ends with a verification step (run `snippet-guard`, validate frontmatter,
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
