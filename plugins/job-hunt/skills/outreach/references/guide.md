# Outreach guide

Packet goal: each application carries one cold contact, because referrals and recruiter conversations produced past interviews and cold applying alone does not. The note asks for a view or a short exchange, never a job.

## Who to pick

1. The hiring manager for the team named in the posting.
2. A recruiter or talent partner assigned to the role.
3. An engineer or lead on that team, when no manager is public.

Reach the person on one channel: LinkedIn connection note, or email when the company publishes a person's address. Never guess an address pattern.

## Where to look

- The posting itself, which sometimes names the manager or recruiter.
- The company's public team, about or engineering blog pages, and public talks or repositories.
- A web search for the title plus the company, using the result's snippet and public URL.

Do not open LinkedIn, Indeed or Workday pages. Do not log in. The applicant verifies the person in their own browser before sending.

## Note shape

```
Hi <first name>,

<One sentence of proof from the record, in the first person.> <One sentence naming the role and company.> <One small question.>
```

- Two or three sentences after the greeting, under 70 words. A LinkedIn note stays under 200 characters when it can, and 300 at most.
- Proof is one Locked fact in the posting's terms. Numbers come from the record.
- Name the role as `application.md` writes it, and the company.
- One question, small and specific, about the work or the team. Not "any openings", not a call request, not a referral request. Offer the resume only after a reply.
- No attachment, link, pay, flattery or filler. No dashes, parentheses or colons. No years claim beyond what the applicant allows.
- Plain US English, "I" is fine. Run `no-ai-tells`. No sign-off name on a LinkedIn note.

## File format

`applications/YYYY-MM/<company>-<role>/contact.md`:

```markdown
---
name: Full Name
title: Their public title
company: Company as in application.md
role: hiring-manager        # hiring-manager | recruiter | team-member | referral
channel: linkedin           # email | linkedin | other
reach:                      # profile URL or published email; blank if unknown
source_url: https://...     # public page showing they hold the role
found: YYYY-MM-DD
status: drafted             # drafted | sent | replied | no-reply
---
## Note

Hi First,

The note text.

## Why this person

How they were found, what they own, why they fit this posting. Cite the URL.
```

- `status` is `drafted` when the skill writes it. Only the applicant, after sending by hand, moves it to `sent`. Replies set `replied`.
- `application.md` `contacts` holds the name only. `track-application` writes it.
- A follow-up after silence is a new draft in the same file under a `## Follow-up` heading, sent no sooner than seven days after the first note, and checked like the first.
