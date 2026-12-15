---
name: ingest-postings
description: Use when postings need to be saved to the vault, after find-postings, when the applicant pastes a job URL or posting text, or when mail check finds an alert email. The only writer of postings: validates, removes duplicates against the ledger, writes inbox notes and ledger lines.
---

# ingest-postings

The only writer of `postings/inbox/` and `postings/ledger/`. Nothing else creates a posting note or a ledger line.

## Inputs

- Vault path.
- A JSONL file, one posting per line, in the source contract (`find-postings/references/source-contract.md`). Schema: `references/posting.schema.json`. Required: `source`, `url`, `company`, `title`, `text`. Exception: a pasted posting (`source` `paste`) may leave `url` out when it has no public page; its key then uses a hash of its text and its ledger `url` is empty. Optional and kept: `location`, `salary`, `technologies`, `certifications`.
- Pasted URL or text: the applicant gives one posting. Read the page or text, then write one JSONL line with `source` set to `paste` (or `mail` for an alert email's official listing). Take `company`, `title` and `text` only from what the page or paste says. Never invent a field. If one is missing, ask for it.

## Steps

1. Check `<vault>/profile/` exists. If not, say so and stop.
2. Dry run: `python3 scripts/ingest_postings.py --vault <vault> --input <file> --dry-run`. Read the counts.
3. Real run: the same command without `--dry-run`. Add `--rejects <file>` to keep invalid lines.
   - Key: first 16 hex of SHA-256 over normalized company, title and URL (host lowercase, no `www.`, no fragment, no tracking parameters, no trailing slash). A posting whose normalized URL is already in the ledger is also a duplicate.
   - Duplicates are checked against every ledger month and earlier lines in the same file. They write nothing.
   - Each new posting gets `postings/inbox/<found>-<company>-<title>-<key8>.md` (note format in the vault's `CLAUDE.md`, `status: new`, `score` and `criteria_v` blank for ranking) and one ledger line in `postings/ledger/<found month>.jsonl`.
4. Exit 2 means some lines were invalid. Show each reason to the applicant. The valid lines are already ingested. A corrupt ledger line stops the run: report its file and line.
5. Hand the new keys to `rank-postings`. Commit only `postings/inbox/` and `postings/ledger/` for this task. Pull first, push when done.

## Ledger updates

Other skills change a posting's ledger line only through `scripts/ledger.py update --vault <vault> --key <key>` with `--score`, `--reasons`, `--decision` (`picked`, `passed`, `ignored`), `--outcome` (`response`, `screen`, `interview`, `offer`, `rejection`) or `--criteria-v`. `ledger.py lookup` prints a line. The script refuses any other field.

## Checks

- The summary line `new N, duplicate N, invalid N` adds up to the lines in the input.
- Every new key has one inbox note and exactly one ledger line.
- Rerunning the same file prints `new 0` and writes nothing.
- Nothing outside `postings/inbox/` and `postings/ledger/` changed.

## Tests

`python3 -I tests/run_tests.py` runs offline against `examples/vault`.
