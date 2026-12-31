# Reason codes

Every code is `<family>:<detail>`, lowercase. Codes are data for `review-outcomes`, so reuse these
before inventing one. The script rejects any other family.

Set by the agent in a judgment line:

| Code | Meaning |
|---|---|
| `gate:out_of_scope` | Domain the profile lists as out of scope |
| `gate:deal_breaker` | A stated deal-breaker from the profile |
| `gate:clearance` | Needs a security clearance the applicant lacks |
| `gate:sponsorship_needed` | Posting requires something the applicant's work authorization does not meet |
| `gate:non_us` | Set by the script from the location; the agent sets it only when the text shows it (for example "must live in Canada") |
| `skills:strong` | Core stack matches closely |
| `exp:mgmt_years` | Asks for more people-management years than the narrative supports |
| `exp:level` | Level above or below the record |
| `align:track` | Fits the EM or IC track well |
| `align:domain` | In-scope domain match |
| `track:mismatch` | Title or duties belong to neither track |
| `excl:stack` | The role's main work is a stack the rubric rules out that `profile/skills.yaml` cannot express, such as embedded or firmware. Keeps the score, marks the posting Excluded, never shortlisted |
| `excl:language` | The posting needs a language the applicant lacks. Same treatment as `excl:stack` |
| `culture:signal` | A culture sign worth noting, good or bad, said in the note |

Set by the script, never by the agent:

| Code | Meaning |
|---|---|
| `gate:title_dropped` | Title matches `titles_drop` in `searches.yaml` |
| `skills:missing:<tech>` | A required (not preferred) technology the applicant rates none in `profile/skills.yaml` |
| `skills:core_some:<tech>` | The main work of the job is a language the applicant rates some. Caps the total score at `skills.core_some_cap` |
| `excl:core:<tech>` | The main work of the job is a platform the applicant rates some, or anything rated none. Keeps the score, marks the posting Excluded |
| `gate:keyword` | A `keywords.exclude` word is in the title or text |
| `loc:relocation`, `loc:home_hybrid`, `loc:home_onsite`, `loc:unverified` | Location adjustment applied; `unverified` means country could not be read |
| `excl:pay` | Band top is below `pay.floor`. Keeps the score, marks the posting Excluded, never shortlisted |
| `pay:straddles_floor` | The band starts below `pay.floor` and reaches it or more. A flag only |
| `override:<rule>` | Written by `rank_postings.py reinstate` in place of `excl:<rule>` after the applicant agreed to reconsider an Excluded posting |
| `loc:relocation_preferred` | Relocation to a place in `location.preferred_places`, with its own smaller cost |
| `pay:above_target`, `pay:at_threshold`, `pay:near_threshold`, `pay:band_short` | Band top against `salary.target_ask`, `salary.threshold` and `pay.near_threshold`; `band_short` has no penalty and is a signal only |
| `company:recruiter` | Posted by a recruiter or reposting board that hides the employer (`find-postings/scripts/employer.py`: `references/boards/recruiters.txt` or "on behalf of a client" wording). A flag only; no points |
| `excl:mgmt_years` | Requires more people-management years than `screen.mgmt_years_max`. Keeps the score, marks the posting Excluded |
| `excl:manages_managers` | Requires managing managers, or has it in the duties when `screen.managers_excluded` is `duties`. Same treatment |
| `risk:mgmt_years`, `risk:ai_shipped` | A stated minimum a screener may reject on: management years from `screen.mgmt_years_risky`, or shipped AI product features. Takes `screen.risky_penalty` points off |
| `company:non_tech`, `company:unclassified` | Company type from `profile/companies.yaml`; `non_tech` adds the bonus, `unclassified` adds nothing and is listed for research |
