# Dashboard definitions

All counts come from the vault. Nothing is stored between builds.

| Item | Definition |
|---|---|
| Sent today, this week | Application notes whose `applied` date is today, or falls from Sunday of this week through today |
| Packets ready | Notes with status `ready` that have both `resume.md` and `cover-letter.md`. Ready notes missing one are listed as "Finish packet" |
| Funnel: Found | Every line in `postings/ledger/` |
| Funnel: Shortlisted or picked | Keys of notes in `postings/shortlist/`, plus ledger lines with decision `picked` |
| Funnel: Applied (ever) | Application notes with an `applied` date |
| Funnel: Screening, Interviewing, Offer, Rejected, Withdrawn | Application notes by current status, not cumulative |
| To-do: Send | Status `ready` with resume and letter present |
| To-do: Prep interview | Status `screening` or `interviewing` without both `company-cheat-sheet.md` and `talking-points.md` |
| To-do: Due | Open note whose `next_step_date` is today or earlier |
| To-do: Set next step | Screening, interviewing or offer with no `next_step`, unless the newest timeline line ends in `nothing next` |
| Technologies asked for | Count of postings naming each technology in `technologies`, in notes still in `postings/inbox/` and `postings/shortlist/` (the live pool), with how many name it as core or preferred, and the applicant's level from `profile/skills.yaml`: strong, some, none, or not rated. Aliases fold into the `skills.yaml` name |
| Certifications asked for | Count of `certifications` in the same notes; "in profile" means the name appears in the record's text |
| In profile | The name appears as a whole word in `profile/` applicant, narrative, bases or banks. It means mentioned, not claimed: a narrative line saying a skill stays off the resume still counts. Treat it as a prompt to check |
| Gaps from those requirements | In the same notes, reasons `skills:missing:<tech>` (required, rated none), `skills:core_some:<tech>` (core language rated some, score capped) and `excl:core:<tech>` or `override:core:<tech>` (core, Excluded). The rank-postings script derives these from the same lists and levels, so the two boxes agree |
| Top reasons | Ledger reasons counted by code and shown in Helps, Hurts, Unknown, Ruled out and Reconsidered cards, top 8 each, with each of `skills:missing:*`, `skills:core_some:*`, `excl:core:*` and `override:core:*` folded into one |
| Pick rate by band | Picked divided by picked plus passed among scored postings in the band. Postings with no decision, and closed postings, are left out of the rate |
| Run health | The latest `run_id` in `postings/runs/`. A query whose stop reason is not `no_more_pages`, `max_pages`, `complete` or `done` is listed as not finished cleanly |
| Leads to pick | Notes in `postings/shortlist/` and `postings/inbox/` with status `shortlisted`, a score, and no ledger decision. Best score first |
| Filtered | Every posting that is not a lead and not in a packet, one row each, with a Stage. Passed: ledger decision `passed`. Closed: decision `passed` with outcome `closed`, a posting no longer available; no Reconsider button, and it stays out of the pick rate. Gated: a note with a `gate:` reason, no score, no decision. Ruled out: a scored note with an `excl:` reason and no decision. Passed wins over the others. Sorted by score, blanks last; the page sorts on any header and filters on any text |
| Applied by week | Application notes with an `applied` date, grouped Sunday to Saturday, newest week first, with empty weeks between the first application and this week shown |
| Posting age | Days from the employer's posting date, `posted`, to the build date: the application's `posting.md` for to-dos, the posting note for leads. When `posted` is blank, days from `found`, shown with a *. Blank when `found` is missing. To-dos sort by posting age, youngest first, blank last |
| Posting link | The `url` in the application's `posting.md`. A posting with no `https` URL, such as a pasted one, shows as plain text |
| Why column | Reasons on one line first, then the summary. Positives are an icon alone with the meaning in the hover: 🌈 stretch, ✅ `skills:strong`, 🧳 `align:track` (hover says EM role or IC role from the title), 🎯 `align:domain` (industry), 🏭 `company:non_tech`; pay keeps its amount: 💰 `<target_ask>+` for `pay:above_target`, 💵 `<threshold>` for `pay:at_threshold`. Gaps are a red ❌ and a short word: relocate, move, hybrid, onsite, level, mgmt yrs, off track, low pay, the missing tech, `<tech> capped`. Unknowns are gray `word?`: location?, company?, recruiter?, pay?, culture?. Rule-outs are ⛔ and a word: non-US, the core tech, pay, stack, title, keyword. ↩ marks an override. Order: 🌈, ✅, other positives, gaps, unknowns, rule-outs. The floor and walk-away figure are never shown. Insights shows the same groups with a short word after each positive icon |
| Companies applied to | Application notes with an `applied` date, or status `screening`, `interviewing`, `offer` or `rejected`; drafts, ready packets and packets withdrawn before sending do not count. One row per company: spellings fold together when they match after case, punctuation and suffixes such as Inc are dropped, or when they share a career site. The name shown is the spellings' shared leading words; other spellings are listed under it. Sorted by times applied, then name. The filter box matches part of any spelling |
| Career site | The employer's job board, derived from the posting URLs by fixed rules: the board for Greenhouse, Ashby, Lever and Workable, otherwise the URL up to the first path segment that starts a posting (`job`, `jobs`, `positions`, `roles`, `postings`, `apply` and similar), with trailing posting ids and the query removed. The most common board across the company's applications wins. Aggregators (LinkedIn, Indeed, Jobgether and others) and ATS links that do not name the employer's board (Paylocity, ADP) give none; then the latest posting is linked as "last posting" |
