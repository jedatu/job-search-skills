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
| `skills:missing:<tech>` | A must-have technology the record lacks |
| `skills:strong` | Core stack matches closely |
| `exp:mgmt_years` | Asks for more people-management years than the narrative supports |
| `exp:level` | Level above or below the record |
| `align:track` | Fits the EM or IC track well |
| `align:domain` | In-scope domain match |
| `track:mismatch` | Title or duties belong to neither track |
| `culture:signal` | A culture sign worth noting, good or bad, said in the note |

Set by the script, never by the agent:

| Code | Meaning |
|---|---|
| `gate:title_dropped` | Title matches `titles_drop` in `searches.yaml` |
| `gate:keyword` | A `keywords.exclude` word is in the title or text |
| `loc:relocation`, `loc:home_hybrid`, `loc:home_onsite`, `loc:unverified` | Location adjustment applied; `unverified` means country could not be read |
| `pay:above_target`, `pay:at_threshold`, `pay:band_short` | Band top against `salary.target_ask` and `salary.threshold`; `band_short` has no penalty and is a signal only |
| `company:non_tech`, `company:unclassified` | Company type from `profile/companies.yaml`; `non_tech` adds the bonus, `unclassified` adds nothing and is listed for research |
