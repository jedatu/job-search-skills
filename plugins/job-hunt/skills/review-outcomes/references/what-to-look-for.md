# What counts as evidence

Load this before proposing a change.

## Rules

- A group with fewer than 5 picks is shown and never used as evidence. Say "thin" and move on.
- Postings with a null score (converted from the old workspace) count in outcome tables under `unscored`. They never count in calibration.
- Outcomes lag. A pick under 14 days old with no outcome is not a miss.
- One change per proposal. Name the file, key, old value and new value.
- Prefer the smallest lever: a weight or bonus size before a gate, a gate before a search criterion.
- Never propose a change to resume wording, banks, or the career narrative here. Those go through their own approval.

## Signals and the lever they point to

| Signal | Likely lever |
|---|---|
| One gate or reason code removes a large share and none of those postings were later picked | Fine as is, or tighten `searches.yaml` so the portal stops fetching them |
| A gate removes postings that Jeff picked or would have | Loosen the gate or its source list in `searches.yaml` |
| Picks score below the cutoff often | Raise the weight of the dimension where those picks score high, or lower `shortlist_min` |
| High scores are passed often | Find the reason the applicant gave; lower that dimension's weight or add a gate |
| Advance rate (screen, interview, offer) differs by band | If low bands advance as often as high ones, the score is not predicting; look at weights |
| `company:non_tech` postings advance more or less than others | Tune `scoring_overrides.company.non_tech_bonus` (currently set per vault) |
| Track (EM against IC) advance rates differ | Search emphasis in `searches.yaml`, not a score change |
| A portal brings many postings and no picks | Turn it off or narrow it in `portals.yaml` |
| A portal's unique finds are zero | Candidate to turn off; cost is in the run report |
| Many ledger lines still under an older `criteria_v` | Run `rank-postings --stale` or `reconsider` before reading the numbers |

## Measures of a well-tuned ranking

1. Share of picks above the cutoff.
2. Share of high scores that were picked.

An automatic packet start waits until the first stays high for several weeks. Report both every review and compare with the last review file.
