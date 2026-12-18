# Interview order

One question at a time. Each stage ends with a draft, a before and after table, and the applicant's yes before anything is written.

| Stage | Ask | Writes |
| --- | --- | --- |
| 1. Contact and scope | Name, application email, phone, LinkedIn, city and time zone, location order (remote first or not, cities, relocation), work authorization, start date, titles in and out of scope, the EM and IC tracks they want | `applicant.md` Identity and contact, Location order, Authorization, Target and scope |
| 2. Job mail | Which Gmail label or address collects job mail, which addresses to ignore | `applicant.md` Job mail |
| 3. Career record | Employer by employer: dates, title, team size, what they set versus what others built, numbers and where each number came from, what must not be claimed | `career-narrative.md`, `career-index.md`. Mark each section Locked with the date, or Open |
| 3b. Skill levels | For each technology postings ask for, starting with the record's: strong, some or none, and whether it is a language or a platform. Only a strong skill can be the main work of a job. Check each level against the Locked narrative | `skills.yaml` |
| 4. Salary | Target ask, threshold below which they would not answer with a lower number, percent of the range, base or total pay, private walk-away. Explain the rule from `criteria.yaml` | `criteria.yaml` salary. Walk-away only here |
| 5. Searches | Track by track: titles to keep, titles to drop, excluded keywords, maximum posting age, minimum base pay | `searches.yaml` |
| 6. Portals | Company watch list (every company in their application history is a start), ATS board slugs, ATS web search on or off, aggregator on or off and which provider, Indeed connector | `portals.yaml`, then `companies.yaml` for non-tech scoring |
| 7. Banks | From the Locked sections only. One quoted line per approved wording, one fact ID each. Use the applicant's own resume lines word for word, and mark any rewording NEW | `bullet-bank.md`, `summary-bank.md` |
| 8. Bases | Build the EM base, then the IC base, only from bank wording. Header title is the one free-text line | `resume-em.md`, `resume-ic.md`. Run `check-resume` on both |
| 9. Checks and forms | Employers to keep off the resume, earliest year, banned phrases for resumes and letters, form answers | `applicant.md` Resume checks and Letter checks, `application-answers.md` |

Order matters: a bank bullet needs a Locked narrative section, and a base needs bank wording. If the applicant wants to skip ahead, say what will fail and why, then follow their call.

## Refresh requests

| Request | Start from |
| --- | --- |
| New track, new title, new exclusion | `searches.yaml` |
| New company or board | `portals.yaml`, then `companies.yaml` if it affects non-tech scoring |
| Salary change | `criteria.yaml`, and raise `criteria_v` so `rank-postings --stale` finds postings ranked under the old value |
| A technology to rate or re-rate | `skills.yaml`, then `rank-postings` `retag` for the postings that name it |
| Changed or corrected fact | `career-narrative.md` first, then banks, then bases |
| New or changed resume wording | Propose in chat, then the bank, then the base |

A change to `criteria.yaml` that affects scoring raises `criteria_v` by 1.
