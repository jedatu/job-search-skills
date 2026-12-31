---
name: pipeline-dashboard
description: Use after a ranking run, after an application status change, or when asked for the dashboard, today's count against the 3 to 5 target, the funnel, what is open or due, what skills postings ask for, or how the search runs are doing. Rebuilds the dashboard page from the vault and republishes it as an artifact.
---

# pipeline-dashboard

Builds one self-contained HTML page from the vault and publishes it as the artifact "Job search dashboard" in the Project's Library. `scripts/pipeline_dashboard.py` does all the counting. It only reads the vault. The page holds applicant data, so it is never written into this repo or the vault, and never published anywhere but a private artifact.

## When it runs

The dashboard must never show an old status. Rebuild and republish it, once per task after the vault push, whenever:

- any script prints `dashboard: stale`: `track_application.py` `create`, `ready`, `discard` or an `update` that changes status, and `mail_check.py apply` when a message changed a status;
- an application note's `status` is changed any other way, for example by hand at the applicant's request;
- a ranking run, `note-leads` ingest, or a Reconsider or Discard button request finishes.

A skill that changes an application's status and cannot publish says so in its reply; it never skips the rebuild silently.

## Inputs

- Vault path. `profile/` must exist.
- Today's date, if not the machine's date.

## Steps

1. Pull the vault.
2. Build into a scratch folder outside both repos: `python3 scripts/pipeline_dashboard.py build --vault <vault> --out <scratch>/index.html [--today D] [--json <scratch>/data.json]`. It prints the counts. A missing `profile/` exits non-zero: say so and stop.
3. Publish `<scratch>/index.html` as the artifact titled `Job search dashboard`. Look for it first with `list_artifacts`; republish the same artifact when it exists, so the link stays the same. Leave it private. Say plainly if the artifact tools are missing and stop; do not paste the page into chat.
4. Verify: the artifact's version changed, and the counts in the page match the script's printed counts (applications, ledger lines, ready, sent today, sent this week).
5. Report in this order: sent today and this week against 3 to 5, packets ready to send, anything due, portals that did not finish cleanly, the link.

## What the page shows

The page is light by default with a Light and Dark switch in the header; the choice is remembered per device, and the system setting and the claude.ai viewer's own theme are ignored (the page uses its own `data-jh-theme` attribute, since the viewer sets `data-theme` on the root). Reasons come first in the Why cell: positive icons alone (meaning on hover; pay keeps its amount), then ❌ gaps with a short word, gray unknowns, ⛔ rule-outs; the summary follows. Six tabs in this order: Today (target, to-dos), Leads (every column sorts on a header click: Score, Company, Title, Posting age, Location, Pay by its first dollar figure, Why), Applications (by week, each week's table with Applied, Company, Role and Status columns, then the list with its Status column and status filter), Companies (every company applied to, times applied, career site, with a name filter box), Filtered (every posting that is not a lead or in a packet: passed, closed, gated, ruled out, low score, not scored, picked with no packet; sortable with a filter box), Insights (funnel, where every posting is, requirements and gaps, reason codes, run health). The URL hash `#view-<tab>` opens a tab.

Today against target, funnel, applied by week (Sunday to Saturday), leads to pick (shortlisted postings with no decision, best score first, with Pick, Pass and Closed buttons that copy a request), to-dos, applications list, requirements and gaps, run health, and the top reason codes with pick rate by score band. Definitions are in `references/definitions.md`. Read it before changing a number.

## Buttons

The Reconsider button on the Filtered tab (Passed, Ruled out and Low score rows) copies "Reconsider filtered posting <key> ...: move it to the shortlist." Handle a Ruled out or Low score row with `rank_postings.py reinstate --vault <vault> --keys <key>` and a Passed row with `reconsider.py reopen`, then rebuild the dashboard and republish.

Each to-do has a done button. In the Mac app it changes the vault; on the web page it copies a request, handled with `track-application` as named here, then a rebuild and republish:

- Send: **Sent**, `update --status applied` today.
- Finish packet, when the packet is a draft: **Mark ready**, `ready`, which runs the checks.
- Prep interview: **Interview done**, `update --event "interview done"`, with an optional new next step and date. The to-do clears once the interview happened: prep files exist, or an `interview done` line is dated on or after the current status began.
- Due: **Done**, `update --event "done: <next step>" --clear-next-step`, with an optional new next step and date.
- Set next step: **Set next step**, `update --next-step <text> [--next-step-date D]`.

The banner these three open has two ways out: **Save next step** sets the typed step, and **Nothing next** sets none. Nothing next ends the timeline line with `nothing next`, for example `update --event "done: <next step>, nothing next" --clear-next-step`, or `--event "nothing next"` from Set next step. While the newest timeline line ends in `nothing next`, the application gets no Set next step to-do; any later line, such as a status change, brings it back. On the web page, a request that names no new next step is handled the same way.

Ready to-dos also have a Discard button.

Each application row has two buttons, research a follow-up and prep for an interview. A published page cannot start Project work, so the buttons copy a ready-made request to paste into the Project chat. Why, and the one other route, is in `references/button-options.md`.

## The Mac app

The same page also ships as a desktop app, the artifact `Job search app`, which the applicant installs from the Claude desktop app. It is a separate, private artifact from the web dashboard and holds no data: `python3 scripts/pipeline_dashboard.py app --out <scratch>/index.html --skills-repo <https URL of this repo>` writes it from `assets/dashboard.html` and `assets/app.js`. Publish it, then declare `{"desktop": {}, "mcp": {"servers": [{"server": "Claude Code Remote", "tools": ["list_triggers", "fire_trigger"]}]}}`. Republish it whenever either asset changes. The scripts need PyYAML: unless Settings names a Python, the app makes its own venv at `~/.job-hunt-app/venv` on first open and installs PyYAML there, so nothing goes into system Python.

At runtime, on the applicant's Mac, the app:

- keeps its own clone of this repo's main branch in `~/.job-hunt-app/job-search-skills` and pulls it on each open, so it runs the latest merged scripts without a plugin update;
- reads and writes the applicant's own vault folder (default `~/Workspaces/job-search-data`, changeable in Settings). The vault must not be under `~/Documents`, `~/Desktop` or `~/Downloads`: macOS lets programs the app starts read files there but blocks git. Every command runs from the home folder: git through `--git-dir` and `--work-tree` with automatic gc off, scripts with absolute paths. It fetches and fast-forwards on each open and runs `build --json` to draw the page live;
- acts on the to-do done buttons (see Buttons), Pass (`rank_postings.py pass`), Closed (`rank_postings.py pass --closed`, for a posting no longer available), Reconsider (`reconsider.py reopen` for Passed rows, `rank_postings.py reinstate` for Ruled out and Low score), Discard (`track_application.py discard`) and Set status (`track_application.py update --status`, after a confirm). Each action refuses to start if the files it may touch have uncommitted changes, pulls first, runs the script, commits only those paths, and pushes. If the push loses a race, it takes back only its own commit, fast-forwards and runs the script once more, because a merge would start a git inside `~/Documents`. A second loss leaves the commit local and says so. It never overwrites;
- gives each to-do a Details toggle that shows the packet's wrap-up from `track_application.py wrapup --json`: the folder (Show in Finder), resume and cover letter PDF and markdown (opened in their apps with `shell.openPath`), posting and LinkedIn links, the salary line and the bare number with Copy buttons. The web page never shows it;
- leaves Pick, Research follow-up and Prep interview as copy-a-request buttons, since they need Claude;
- has Refresh web dashboard, which fires the on-demand scheduled task named `Rebuild web dashboard` to republish the web page from the cloud. Without that task or the connector, it offers to copy a request instead.

## Checks

- `python3 -I tests/run_tests.py` passes (offline, against `examples/vault`).
- Building against `examples/vault` unchanged exits 0.
- The output file is not under a git repo you are about to commit.
