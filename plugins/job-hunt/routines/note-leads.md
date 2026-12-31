# Note leads loop

Prompt for a Claude Code session on the applicant's Mac. It cannot be a cloud task because Apple Notes is
only reachable on the Mac. Starting a recurring loop needs the applicant's approval; this file only defines
what it runs. Stop any older loop first, and run only one.

## Environment

- The vault checked out on the Mac, this plugin available, Python 3.10 or newer with PyYAML.
- Notes automation allowed for the terminal or app running the session (macOS asks once).
- The applicant's Chrome with Claude in Chrome, for finding and reading the employer's own posting. The built-in browser or a plain fetch is the fallback when Chrome cannot be reached.

## Prompt

```
/loop 2h Process any new links under NEW in the shared leads Apple Note with the note-leads skill, against the vault at <vault path>. Each run first refreshes the Status column of PROCESSED from the vault. If NEW has nothing new and no status changed, change nothing and report in one line.
```

## Health

The loop reports one line per quiet run. A run that ingests anything ends with the new leads, the Excluded
count and any link left in NEW. A note it cannot read is reported and the loop continues.
