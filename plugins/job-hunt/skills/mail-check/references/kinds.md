# Message kinds and fields

One JSON line per message. Required: `message_id`, `date` (YYYY-MM-DD, the email's date), `kind`. A response also needs `company` and `role`.

| kind | Use for | Status change | Ledger outcome |
|---|---|---|---|
| `confirmation` | "We received your application" | ready to applied, sets `applied` | none |
| `rejection` | Declined, position filled, not moving forward | any open status to rejected | rejection |
| `screen` | Recruiter or phone screen request or booking | to screening | screen |
| `interview` | Interview scheduled or requested | to interviewing | interview |
| `assessment` | Take-home, coding test or form to finish | to screening | response |
| `recruiter` | Other human reply about an application | to screening | response |
| `incomplete` | "Your application is incomplete" | none | none |
| `offer` | An offer | to offer | offer |
| `alert` | Job alert or digest from a job site | none | none |
| `noise` | Receipt, security code, newsletter, purchase | none | none |

Optional: `req` (requisition id, used to break a tie between two roles at one company), `detail` (one short sentence for the timeline and report), `link` (Gmail thread URL), `next_step` and `next_step_date` (written to the note), `noise_kind` (`receipt`, `code`, `digest`, `newsletter`, `other`, for the report count).

Matching: company by normalized name, then requisition, then a near-exact role. Anything less is `ambiguous` or `unmatched` and changes nothing. A message for an application already rejected or withdrawn is `already`.
