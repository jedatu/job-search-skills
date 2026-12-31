---
name: rank-postings
description: Use after ingest-postings, in the daily routine, or when the applicant asks to rank, score, shortlist or triage postings in the inbox. Gates each posting, scores it 0 to 100 on four dimensions, adds pay and location adjustments, and writes score, reason codes, stretch flag and requirements to the note and ledger.
---

# rank-postings

Scores postings that `ingest-postings` wrote. Judgment (the four dimensions) comes from you reading the posting against the profile. Gates that can be read from text, pay, location, weights, the shortlist move and every write are done by `scripts/rank_postings.py`. Never edit a note's score by hand and never write the ledger except through the script.

## Inputs

- Vault path. Profile files: `skills.yaml` (the applicant's skill levels, see Requirements below), `applicant.md`, `career-index.md` and the sections of `career-narrative.md` the posting touches, `resume-em.md`, `resume-ic.md`, `criteria.yaml`, `searches.yaml`, and `companies.yaml` when `scoring_overrides.company.non_tech_bonus` is above 0.
- `profile/ranking-rubric.md` when it exists: the applicant's scoring guide. Read it with the profile. Its Technical, Experience, Career and Behavioral anchors set the `technical`, `experience`, `alignment` and `culture` scores (Career is `alignment`, Behavioral is `culture`), and its Excluded rules decide the `excl:` codes below. When the rubric exists, `culture` is the Behavioral score and may use what the posting says about the work itself, not only its culture text.
- Defaults: `references/defaults.yaml`. `criteria.yaml` `scoring_overrides` merges over them.
- Reason codes: `references/reason-codes.md`.

## Steps

1. Check `profile/` has the files above and PyYAML imports. If anything is missing, say exactly what and stop.
2. `python3 scripts/rank_postings.py queue --vault <vault>` lists unranked postings (criteria_v blank) as JSONL with the script's reading of location, work mode, pay band and gates. When the note's `salary` is blank the script reads the band from a dollar range in the posting text and sets `band_source: text`. `--stale` adds postings ranked under an older `criteria_v`. Zero queued: say so and stop.
3. Read the profile once. Then for each queued posting read its note and write one judgment line to `<work>/judgments.jsonl`:
   - **Gates, no score.** Put a code in `gates` when the posting is in a domain the profile marks out of scope, hits a stated deal-breaker, needs a clearance, or restricts work to people outside the US. A gated posting needs no `dims`, but a gate you set needs a `summary` that gives the reason in plain words, taken from the posting, in 30 words or fewer, such as `Needs an active security clearance. On-site only.` or `Not software: mining engineering, needs a PE license.` The leads note and the dashboard Excluded tab show it, so name the specific thing in the posting, not the code. The script adds `gate:non_us`, `gate:title_dropped` and `gate:keyword` itself; check its location reading when the country or work mode is `unknown` (a bare "United States" or a blank location says nothing about remote) and the text settles it, and set `country` or `work_mode` in the line to correct it. A city in the location field is often only the office: when the text says the job is remote ("Location: Remote, US", "remote-first", "Remote Eligible"), set `work_mode: remote`.
   - **Dimensions, each 0 to 100.** Weights are 30% technical, 25% experience, 30% alignment, 15% culture.
     - `technical`: must-haves against the record and the levels in `skills.yaml`. One or two learnable gaps still score 60 to 79. Never write `skills:missing`, `skills:core_some` or `excl:core` codes: the script derives them from the lists below.
     - `experience`: level and years asked, and people-management years required against the applicant's management tenure in the narrative. Never claim more than the narrative marks Locked.
     - `alignment`: EM or IC track fit and in-scope domains. Staff and Lead IC titles are realistic mainly at non-tech companies, so score them with that in mind at tech companies. Senior Software Engineer is in scope.
     - `culture`: from the posting text only. 50 when it says nothing. Do not browse the web to rank.
   - `excl:stack` or `excl:language` in `reasons` when the rubric's Excluded rules apply (primary stack ruled out, language the applicant lacks). A core tech the applicant lacks is Excluded by the script, so `excl:stack` is for what `skills.yaml` cannot say, such as embedded or firmware work. Still give `dims`: an Excluded posting keeps its score. The script adds `excl:pay` when the whole posted band is under `pay.floor`.
   - `summary`: 30 words or fewer, shaped `Location. FIT: a, b. GAP: c, d.` Required for every ungated posting (a gated one gives its reason instead, above); the script rejects it otherwise. Never list two sides of one trait as both a fit and a gap. For a remote role that names states, say whether Michigan is allowed.
   - `stretch: true` when the level or a requirement is above the record but the posting is worth a try.
   - `technologies`: every technology the posting names, required or nice to have, as named in it. `preferred`: the ones it marks as nice to have (preferred, bonus, a plus, familiarity with). `core`: the one or two that are the main work of the job, such as Python for a data science role, Kotlin for an Android role, Kubernetes for a platform role. Most postings have no core: a tech in a list of several is not core. When the posting accepts any one of several ("Java or Kotlin", "Kafka or Flink", "Go, Python or similar", "such as Postgres, Azure SQL or Snowflake"), put the group in `any_of`, such as `[["Java","Kotlin"]]`: the script then treats every member rated below the applicant's best member of the group as preferred, never core or a gap. A stack named with "and" ("Python and JavaScript") is not one technology's job: neither is core unless the posting says one is the main work. `preferred` and `core` are subsets of `technologies`, and so is every `any_of` member. `certifications`: as named.
   - **Screen fields.** Read the stated minimums a screener checks as yes or no, from the qualifications, not the nice-to-haves:
     - `mgmt_years`: the people-management years the posting requires, as a whole number, 0 when it states none. "3-5+ years" is 3. Years of "technical leadership" or leading projects are not management; years asked "or" technical leadership are 0. Total software years are not this.
     - `mgmt_wording`: `managing` when it says managing, people management, people leadership, direct reports or as an engineering manager; `leading` when it says only leading teams or engineering leadership.
     - `manages_managers`: `required` when a qualification asks for experience managing managers with no alternative; `duties` when the job's duties have managers reporting to it but the qualifications do not ask for it; `either` when it accepts managers or something else ("managers or multiple teams", "managers or tech leads", "and/or senior engineers", or only for a higher level such as VP candidates); `no` otherwise, including working alongside managers.
     - `ai_shipped_required`: true when a requirement asks for having shipped LLM or AI features to users or in production in a product. False when it is preferred or ideal, or asks only for building with AI coding tools or AI tools for engineers.
     The script turns these into `excl:mgmt_years`, `excl:manages_managers` and `risk:` codes from the profile's `screen` settings; never write those codes.
   - `reasons`: at least one agent code for every ungated posting, such as `skills:strong`, `align:track`, `align:domain`, `exp:level`. The script rejects an ungated line with none, because the dashboard shows these as the posting's Why. Fill `technologies` too.
   - Pay is not a dimension. Never put pay or relocation in `reasons`; the script does.
4. `python3 scripts/rank_postings.py apply --vault <vault> --input <work>/judgments.jsonl --dry-run`, read the counts, then the same without `--dry-run`. Exit 2 means some lines were rejected; fix them and apply again. Valid lines are already written.
5. The script writes, per posting: `score`, `reasons`, `stretch`, `technologies`, `tech_preferred`, `tech_core`, `certifications`, `criteria_v` and `status` in the note, and the same score, reasons and `criteria_v` on the ledger line through `ledger.py`. Also `summary`. A score at or above `shortlist_min` (default 60) moves the note from `postings/inbox/` to `postings/shortlist/` with `status: shortlisted`, unless the posting is Excluded: a note with any `excl:` reason stays in the inbox with its score and shows on the dashboard Excluded tab. Gated postings stay in the inbox with no score and keep the reason as their `summary`. To add the reason to a posting gated before this rule, queue it with `--keys` and apply a line with its gates and the new `summary`; its decision stays.
   - To bring an Excluded posting back after the applicant agrees, run `rank_postings.py reinstate --vault <vault> --keys a,b`. It turns `excl:<rule>` into `override:<rule>`, moves the note to the shortlist and keeps the score. A later `--stale` re-rank would exclude it again, so say so. It also takes an undecided, ungated posting that scored under `shortlist_min` (the dashboard's Low score rows): it adds `override:low_score`, moves the note to the shortlist, and re-ranks, rescreens and retags keep it there.
   - When the applicant passes on an undecided posting, run `rank_postings.py pass --vault <vault> --keys a,b`. It sets the ledger decision and the note status to passed. When the posting is no longer available, add `--closed`: it also sets the ledger outcome `closed`, so the dashboard shows it as Closed, it stays out of the pick rate, and reconsider skips it.
   - `apply` lists technologies `skills.yaml` does not rate. They count as no gap. Ask the applicant for each one's level and kind, add them to `skills.yaml` with their agreement, then `retag` the postings that name them.
6. Show the applicant the top of the shortlist, the gate counts, and anything stretch. Say which postings sit in the Strong band (75+). Rebuild the dashboard when `pipeline-dashboard` exists.

## Screen rules

`scoring_overrides.screen` in `criteria.yaml` sets them; all are off in `references/defaults.yaml`.

| Setting | Effect |
|---|---|
| `mgmt_years_max: N` | `mgmt_years` above N adds `excl:mgmt_years`: Excluded, score kept, never shortlisted |
| `leading_years: risky` | a "leading teams" minimum above N adds only `risk:mgmt_years`, for an applicant whose lead years may count |
| `mgmt_years_risky: N` | `mgmt_years` at or above N, and not above the max, adds `risk:mgmt_years` |
| `managers_excluded: required` or `duties` | `excl:manages_managers` when managing managers is required, or also when it is only in the duties |
| `duties_ok_up_to_years: N` | with `managers_excluded: duties`, a posting that states a management minimum of 1 to N years is not excluded for managers in its duties |
| `ai_shipped_risky: true` | `risk:ai_shipped` when `ai_shipped_required` |
| `risky_penalty: P` | P points off for each `risk:` code; 0 shows the flag without lowering the score |

Postings ranked before these fields: `rank_postings.py rescreen --vault <vault> --input <work>/screen.jsonl [--dry-run]` with one line per ranked posting, `{"key","mgmt_years","mgmt_wording","manages_managers","ai_shipped_required"}`, read from the posting text. It replaces the screen codes, gives back the old `risk:` penalty and takes the new one at the current `risky_penalty`, keeps any `override:` the applicant agreed to, and moves notes between inbox and shortlist. Picked, passed and applied postings keep their status and folder. After changing `risky_penalty`, rescreen every posting that carries a `risk:` code with the old value first, or rank them again.

## Requirements

`profile/skills.yaml` rates each technology: `level` strong, some or none, and `kind` language or platform, with `aliases` for other names postings use (Golang, k8s). Only a strong skill can be the main work of a job. `scripts/skill_levels.py` applies the rule and both `apply` and the dashboard use it:

| The posting asks for it as | Applicant level | Result |
|---|---|---|
| required | none | `skills:missing:<tech>`, a gap |
| required | strong or some | nothing |
| preferred | any | shown on the dashboard, never a gap |
| core | strong | nothing |
| core language | some | `skills:core_some:<tech>`, total score capped at `skills.core_some_cap` (59, never shortlisted) |
| core platform | some | `excl:core:<tech>`, Excluded, score kept |
| core | none | `excl:core:<tech>`, Excluded, score kept |

Postings ranked before this rule, or tagged before `any_of`: `rank_postings.py retag --vault <vault> --input <work>/tags.jsonl [--dry-run]` with one line per ranked posting, `{"key","technologies","preferred","core","any_of"}`, read from the posting text. It swaps the old gap codes for the derived ones, keeps the score unless the cap lowers it, lists postings whose cap was lifted (their uncapped score is not stored, so rank them again with `queue --keys` and `apply`), keeps any `override:core:` the applicant agreed to, and moves notes between inbox and shortlist to match. Picked, passed and applied postings keep their status and folder. `skill_levels.py unrated --vault <vault>` lists technologies on notes that `skills.yaml` does not rate.

## Rules

- Pay never lowers a score. A band whose top is under `pay.floor` marks the posting Excluded without changing its score; a band that starts under it and reaches it adds `pay:straddles_floor`, a flag only.
- A band top at or above `salary.target_ask` adds 5 points, at or above `salary.threshold` adds 3. When `pay.near_threshold` is set, a band top from it up to `salary.threshold` adds `pay.bonus_near_threshold` (`pay:near_threshold`). No band, no change. `pay:band_short` is a signal, not a penalty.
- After a pay setting changes, `rank_postings.py repay --vault V --dry-run` shows which ranked notes move; run it without `--dry-run` once the applicant agrees. It swaps only the pay code and its points; the judgment is not redone.
- Location orders by the profile's list. Remote in the US costs nothing, home-city hybrid or on-site costs a few points, relocation costs 15 points, or `location.relocation_preferred` when the place is in `location.preferred_places`, and never fails a posting. Relocation is for a high match only, so a relocation posting rarely reaches the shortlist.
- Company type: when `non_tech_bonus` is above 0, a company marked `non_tech` in `profile/companies.yaml` adds that many points to every posting it has. Format: `companies: {<name>: {type: tech|non_tech, reason: "...", date: YYYY-MM-DD}}`. Verticals for graph tags live in `profile/verticals.yaml` (see `ingest-postings`); `apply` retags each note it writes. `apply` lists companies not in the file. Research each one before adding it: does it make its money from software or tech itself, or from a regulated or physical business (retail, healthcare, insurance carrier, bank, manufacturer)? A software company serving such an industry is tech unless it carries the regulated business itself. Headquarters in a tech hub is a hint, not a test. Cite what you found in `reason`. When unsure, ask the applicant and add nothing. The applicant may override any entry. Adding entries to `profile/` needs the applicant's agreement.
- The walk-away figure never appears in any file this skill writes.
- Applicant decisions (`picked`, `passed`, `applied`) are never overwritten.

## Prefilter

`scripts/prefilter.py` is the cheap pass `find-postings` runs on the sweep before anything is ingested. It reads the same config and calls this script's own gate, location, pay and company functions, so a rule changed here changes the prefilter too. It drops a posting only when ranking would certainly keep it off the shortlist: a script gate, `excl:pay`, a title naming a technology that would be `excl:core` or capped by `skills:core_some`, or a ceiling under `shortlist_min` even with every dimension at 100. A posting with no band or an unclear location is kept. `prefilter.py audit --vault <vault>` replays it on every ranked note and lists any picked, applied or shortlist-scored posting it would have dropped; run it after changing a rule here or in `skills.yaml`.

## Checks

- `queue` prints `queued 0` after a full apply.
- No posting carries a `skills:missing` code for a technology `skills.yaml` rates strong or some.
- Each applied key has one note carrying `criteria_v` and one ledger line carrying the same score. Run `ledger.py lookup` on one.
- No file outside `postings/inbox/`, `postings/shortlist/` and `postings/ledger/` changed.
- Commit only those folders for this task. Pull first, push when done.

## Tests

`python3 -I tests/run_tests.py` runs offline against `examples/vault`.
