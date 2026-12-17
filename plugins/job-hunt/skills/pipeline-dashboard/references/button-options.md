# Can a dashboard button start Project work?

Checked 2026-12-15 against the artifact runtime (contract 0.2.110).

**No, not directly.** A published page runs in a sandbox. Its only routes to Claude are:

| Route | What it does | Fits? |
|---|---|---|
| `sample` | Asks Claude inside the page. Memoryless, no vault, no tools beyond ones the page defines | No. It cannot read an application folder or write a file |
| `files` | Reads the Project's shared files as the viewer | Reads only. Cannot start work or read the private vault |
| `mcp` with the Claude Code Remote connector | A page may call `create_trigger`, `fire_trigger`, `update_trigger`, `list_triggers` and a few more. It never gets `create_session` or `send_message` | Only through a scheduled task, see below |
| Clipboard copy | A click handler may write to the clipboard | Yes. This is what the buttons do |

**What the buttons do now:** copy one sentence, such as "Research a follow-up for the application in applications/<YYYY-MM/folder>.", for the applicant to paste into the Project chat. It works on the phone and needs no setup.

**The other route, not built:** a scheduled task named for on-demand requests, with no schedule, and a button that calls `fire_trigger` with the request as its `text`. That starts a new thread with the request appended to the task's prompt. It needs Jeff's approval to create the task, the page to declare the connector, and a first-run check that a page's `fire_trigger` reaches the applicant's own tasks. It also costs an extra consent prompt on first use. Until the copy-and-paste step proves too slow, it is not worth building.

## Update 2026-12-17: the Mac app

The installed Mac app (`Job search app`, see SKILL.md) runs the scripts on the applicant's computer, so Pass, Reconsider, Discard and status changes act directly there. Its Refresh web dashboard button uses the route above: an on-demand scheduled task, `Rebuild web dashboard`, fired with `fire_trigger`. The applicant approved creating it. The web page's buttons still copy requests.
