# Review file format

One file per review: `reviews/YYYY-MM-DD.md` in the vault. `scripts/review_outcomes.py check` validates it.

```markdown
---
date: 2026-12-20
criteria_v_before: 2
criteria_v_after: 3        # before + 1 when any proposal is approved, else equal to before
---
## Measures
- Picks at or above the cutoff: 14 of 18 (0.78)
- High scores that were picked: 14 of 31 (0.45)
## Top reasons
(table: code, postings, share, picked, passed)
## Outcomes
(tables by score band, track, source, company type; groups under 5 picks marked "thin")
## Proposals
### P1 Raise remote weight
Change: file, key and old value to new value, exact.
Evidence: the counts that support it, with group sizes.
Risk: what could get worse.
Decision: pending
### P2 ...
```

- `Decision:` is `pending`, `approved` or `rejected`. Only the applicant sets `approved` or `rejected`; record it as `Approved by <name> on <date>` (or `Rejected by`) under the line.
- A file with any pending proposal is a draft. Do not bump `criteria_v` until none are pending or the applicant says to go ahead with those decided.
- Never write `walk_away` or any figure from outside `criteria.yaml` salary rules into a review. Pay evidence uses the band top against `target_ask` and `threshold` only.
