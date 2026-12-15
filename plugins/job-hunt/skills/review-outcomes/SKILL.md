---
name: review-outcomes
description: Use when the applicant asks to review how the ranking is doing, tune the criteria, look at reason codes, picks, passes or interview outcomes, or whether the non-tech bonus or a portal earns its place. Proposes specific changes to criteria.yaml, searches.yaml or portals.yaml, each with evidence, and applies only the ones the applicant approves.
---

# review-outcomes

Turns the ledger into evidence and the evidence into proposals. `scripts/review_outcomes.py` does all the counting. You read the numbers, find the pattern, and propose changes. Nothing in `profile/` changes without the applicant's approval of that exact change.

## Inputs

- Vault path. Needs `profile/criteria.yaml`, `profile/searches.yaml`, `profile/portals.yaml`, and ledger files in `postings/ledger/`. If a file is missing, say which and stop.
- PyYAML (`pip install pyyaml`), because the script reads scoring defaults the way `rank-postings` does.
- Earlier files in `reviews/`, to compare with the last review.

## Steps

1. Pull the vault. Read `references/what-to-look-for.md`.
2. `python3 scripts/review_outcomes.py evidence --vault <vault> --json <scratch>/evidence.json`. Read the summary, then the JSON. If many lines are scored under an older `criteria_v`, say so and offer `rank-postings --stale` first.
3. Work through the review loop in order:
   1. Top disqualification reasons and the share of postings each removes (`gates`, `reasons`).
   2. Picks that scored low and passes that scored high (`calibration.low_picks`, `high_passes`). Read those postings' notes for why. If the reason for a pass is not in the ledger, ask the applicant; do not guess.
   3. Outcomes by score band, track, source and company type (`outcomes`). Groups under 5 picks are thin: show them, never base a change on them.
   4. Portal value (`portals`).
4. Draft `reviews/YYYY-MM-DD.md` in the format in `references/review-format.md`, every proposal `Decision: pending`. Save it, and show the applicant the measures and each proposal in chat. Zero proposals is a valid result when the data is thin: say what sample size would change that.
5. The applicant approves or rejects each proposal. Feedback on a proposal starts the challenge session from the vault's `CLAUDE.md` before anything is changed.
6. For each approved proposal: edit the named key in `profile/criteria.yaml`, `searches.yaml` or `portals.yaml`, exactly as proposed. Mark it `Decision: approved` with `Approved by <name> on <date>`; mark the others `rejected`.
7. If any proposal was approved: `python3 scripts/review_outcomes.py bump --vault <vault>`, set `criteria_v_after` in the review, and tell the applicant postings under the older version are stale and `rank-postings --stale` (or `reconsider`) re-scores them.
8. Verify: `python3 scripts/review_outcomes.py check --vault <vault> --review reviews/YYYY-MM-DD.md` exits 0. Commit only `reviews/` and the changed `profile/` files to `main`, pull first, push after.
9. Close with the two measures against the last review and the next concrete action.

## Rules

- Counting is the script's job. Never hand-count the ledger.
- Never write `salary.walk_away` anywhere but `profile/criteria.yaml`.
- Never change `profile/` before the applicant approves that specific change in chat.
- Never write the ledger. Ledger decisions and outcomes are set by `track-application`, `mail-check` and `ledger.py`.
- Never create a scheduled task. A routine runs only if the applicant has approved one.

## Checks

- `python3 -I tests/run_tests.py` passes (offline, against `examples/vault`).
- `evidence` on `examples/vault` with an empty ledger exits 0 and reports zeros.
- `check` exits 0 on the saved review and `profile/criteria.yaml` holds the version the review states.
