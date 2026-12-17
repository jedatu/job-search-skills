# Application note format

The vault's `CLAUDE.md` defines the note. This skill and `mail-check` both write it, so fields change only in both skills and in `CLAUDE.md` together.

```yaml
---
company: "Example Co"
role: "Staff Engineer"
posting: "[[posting]]"
applied:              # YYYY-MM-DD, blank until the applicant submits
source: "greenhouse"
status: draft         # draft | ready | applied | screening | interviewing | offer | rejected | withdrawn
status_date: 2026-12-15
next_step: ""
next_step_date:
contacts: []          # JSON-style list of names, for example ["Pat Lee"]
---
- 2026-12-15 ready
```

- Folder name is `<company>-<role>` in lowercase kebab-case, from the posting's company and title.
- Timeline: one line per event, `- YYYY-MM-DD <text>`, oldest first. `mail-check` lines end with `gmail:<id>`; those ids must never be removed, they make mail-check idempotent.
- `applied` is set once: by the applicant's report or by a `mail-check` confirmation.
- `contact.md` in the folder (written by `outreach`) holds the contact's detail; `contacts` holds only names.
- A packet starts as `draft` and becomes `ready` only through `track_application.py ready`, which runs the checks.
- Status order: draft, ready, applied, screening, interviewing, offer. `rejected` and `withdrawn` are final.
