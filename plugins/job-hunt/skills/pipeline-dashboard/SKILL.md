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

The page is light by default with a Light and Dark switch in the header; the choice is remembered per device, and the system setting and the claude.ai viewer's own theme are ignored (the page uses its own `data-jh-theme` attribute, since the viewer sets `data-theme` on the root). Reasons show as emoji plus short text, ❌ for a skill gap and ✅ for a strong stack. Five tabs in this order: Today (target, to-dos), Applications (by week, then the list), Leads, Insights (funnel, requirements and gaps, reason codes, run health), Filtered (passed, gated and ruled out, sortable with a filter box). The URL hash `#view-<tab>` opens a tab.

Today against target, funnel, applied by week (Sunday to Saturday), leads to pick (shortlisted postings with no decision, best score first, with Pick and Pass buttons that copy a request), to-dos, applications list, requirements and gaps, run health, and the top reason codes with pick rate by score band. Definitions are in `references/definitions.md`. Read it before changing a number.

## Buttons

The Reconsider button on the Filtered tab (Passed and Ruled out rows) copies "Reconsider filtered posting <key> ...: move it to the shortlist." Handle it with `rank_postings.py reinstate --vault <vault> --keys <key>`, rebuild the dashboard and republish.

To-dos for a ready packet have a Discard button. It copies "Discard the packet for applications/<YYYY-MM/folder>: I am not applying." Handle that request with `track-application discard`, rebuild the dashboard, and republish.

Each application row has two buttons, research a follow-up and prep for an interview. A published page cannot start Project work, so the buttons copy a ready-made request to paste into the Project chat. Why, and the one other route, is in `references/button-options.md`.

## Checks

- `python3 -I tests/run_tests.py` passes (offline, against `examples/vault`).
- Building against `examples/vault` unchanged exits 0.
- The output file is not under a git repo you are about to commit.
