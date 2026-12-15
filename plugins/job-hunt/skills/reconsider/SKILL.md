---
name: reconsider
description: Use when the applicant asks to reconsider, revisit or re-score passed postings, after criteria.yaml, searches.yaml or companies.yaml changed, or when a passed posting may deserve a second look. Re-scores passed postings from the ledger and proposes which to reopen.
---

# reconsider

Gives passed postings a second look under the current criteria. `rank-postings` does the scoring; this skill finds the postings, gets fresh text for them and handles the reopen. There is no full-text archive, so a posting with no note needs its text fetched again. A dead link ends a posting.

## Inputs

- Vault path, with `profile/` and the ledger.
- Optional: specific keys or companies the applicant names.

## Steps

1. Check `profile/` has what `rank-postings` needs (see its SKILL.md) and PyYAML imports. If anything is missing, say exactly what and stop.
2. `python3 scripts/reconsider.py list --vault <vault> --out <work>/before.jsonl`. Default is passed postings ranked under an older `criteria_v` or never ranked; `--all` adds the rest. Zero lines: say so and stop. Show the count, and how many need a fresh fetch or cannot be fetched.
3. For each line with no `note` and `fetch` of `ok`: fetch the posting from its `url` (the company's own page or public ATS page; never LinkedIn, Indeed or Workday). Take text, location and salary only from the page. A dead or empty page ends that posting: leave it passed and list it as closed. `no_url` and `blocked_source` lines cannot be fetched: list them for the applicant and move on.
4. Write `<work>/fresh.jsonl`, one line per fetched posting: `{"key","text","location","salary","technologies","certifications"}`. Then `python3 scripts/reconsider.py restore --vault <vault> --input <work>/fresh.jsonl --manifest <work>/restored.json`. Each gets an inbox note with `status: passed` and blank score. Postings that still have a note are ranked as they are.
5. Rank them with `rank-postings` (steps 2 to 4 there), limited to these keys: `rank_postings.py queue --keys <a,b>`, read the posting fresh against the profile, write judgments, `apply`. Do not start from the old score or reasons. `apply` keeps `status: passed`, so nothing reopens yet.
6. `python3 scripts/reconsider.py report --vault <vault> --before <work>/before.jsonl`. Verdicts: `reopen candidate` (crossed `shortlist_min` upward, not gated), `already above shortlist when passed` (a deliberate pass, not a candidate), `gated`, `stays passed`, `not re-scored, or unchanged`.
7. Show the applicant a table: company, title, before and after score, what changed in the reasons. Name the candidates and ask which to reopen. The pass reason is not stored, so say when a candidate may have been passed for a reason the score cannot see.
8. After the applicant agrees: `reconsider.py reopen --vault <vault> --keys <a,b>`. It clears the ledger decision, sets the note to `shortlisted` and moves it to `postings/shortlist/`. Then `reconsider.py settle --vault <vault> --manifest <work>/restored.json` deletes restored notes for postings that stay passed.

## Rules

- Never reopen without the applicant's agreement. Never change `picked` or `applied` postings; this skill touches only `passed`.
- Never write a score by hand; every write goes through `rank_postings.py` and `ledger.py`.
- No browsing LinkedIn, Indeed or Workday. No invented posting text.
- The walk-away figure never appears in any file this skill writes.

## Checks

- After `settle`, `postings/` holds no note for a posting that is still passed, except those that already had one.
- A reopened key shows `decision: null` in `ledger.py lookup` and its note sits in `postings/shortlist/` with `status: shortlisted`.
- Commit only `postings/` for this task. Pull first, push when done.

## Tests

`python3 -I tests/run_tests.py` runs offline against `examples/vault`.
