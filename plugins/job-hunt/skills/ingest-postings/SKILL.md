---
name: ingest-postings
description: Use when postings need to be saved to the vault, after find-postings, when the applicant pastes a job URL or posting text, when mail check finds an alert email, or when the official posting turns up for a job already saved from a board (relink). The only writer of postings: validates, removes duplicates against the ledger, writes inbox notes and ledger lines.
---

# ingest-postings

The only writer of `postings/inbox/` and `postings/ledger/`. Nothing else creates a posting note or a ledger line.

## Inputs

- Vault path.
- A JSONL file, one posting per line, in the source contract (`find-postings/references/source-contract.md`). Schema: `references/posting.schema.json`. Required: `source`, `url`, `company`, `title`, `text`. Exception: a pasted posting (`source` `paste`) may leave `url` out when it has no public page; its key then uses a hash of its text and its ledger `url` is empty. Optional and kept: `location`, `salary`, `technologies`, `certifications`, and `posted`, the employer's posting date, saved on the note as `posted: YYYY-MM-DD` (blank when unknown).
- Pasted URL or text: the applicant gives one posting. Read the page or text, then write one JSONL line with `source` set to `paste` (or `mail` for an alert email's official listing). Take `company`, `title` and `text` only from what the page or paste says. Never invent a field. If one is missing, ask for it.

## Steps

1. Check `<vault>/profile/` exists. If not, say so and stop.
2. Dry run: `python3 scripts/ingest_postings.py --vault <vault> --input <file> --dry-run`. Read the counts.
2a. Leads from a note, list or alert (a row with a URL and a summary): open each posting's own page and read its text before ingesting, so `text` is the page's requirements and responsibilities, not the row's summary. Ranking and the skills metrics read that text. Open one page at a time; never crawl a site or list its results. If a page says the job is closed or expired, do not ingest it, or ingest it and mark it with `rank_postings.py pass --closed` (ledger decision `passed`, outcome `closed`), and say which. If a page cannot be read for another reason (bot check, sign-in), ingest the row with its summary as text, state that in the note body's first line (`Text not read from the page: <reason>.`), and flag it in your report. Never present a summary as posting text.
3. Real run: the same command without `--dry-run`. Add `--rejects <file>` to keep invalid lines.
   - Key: first 16 hex of SHA-256 over normalized company, title and URL (host lowercase, no `www.`, no fragment, no tracking parameters, no trailing slash). A posting whose normalized URL is already in the ledger, as a line's `url` or one of its `old_urls`, is also a duplicate.
   - Duplicates are checked against every ledger month and earlier lines in the same file. They write nothing.
   - Each new posting gets `postings/inbox/<found>-<company>-<title>-<key8>.md` (note format in the vault's `CLAUDE.md`, `status: new`, `score` and `criteria_v` blank for ranking) and one ledger line in `postings/ledger/<found month>.jsonl`.
   - `--refresh-text` (on the same command): a line already in the ledger replaces its existing note's body with the new text and fills a blank location or salary. Frontmatter, ledger line and decisions stay. Use it after reading the real page of a posting first saved from a summary. It prints each refreshed key; re-rank those with `rank_postings.py queue --keys`, then `apply`.
3a. **Official posting found for a job already in the vault** (it was saved from a job board, aggregator or note link, and the employer's own page turned up later): change the link on the existing posting. Do not ingest the official URL as a new posting and do not close the board copy.
   - `python3 scripts/relink_posting.py --vault <vault> --key <key> --url <official url> [--dry-run]`. The posting keeps its key, note, score, status, decision and packet. The ledger line's `url` becomes the official link and the earlier one goes in `old_urls`, so ingest, `note-leads` and the leads note still match the job by either link. The posting note and any packet `posting.md` with that key get the new `url`.
   - When the official page states the title, location or pay differently, add `--title`, `--location` or `--salary` to the same command. These overwrite the field in the posting note and packet copies; `--title` also corrects the ledger line's title, and the key stays. A relink drops a trailing `(employer posting not found)` from the title by itself. Without `--url` the command only corrects fields, for a posting that already has its official link.
   - Then read the official page and run step 3 with `--refresh-text` on one line for the official URL, so the note's text, blank location and blank salary come from the employer. Re-rank the printed key with `rank_postings.py queue --keys`, then `apply`. Decisions stay.
   - It refuses when the official URL already belongs to another posting. Say so and leave both records; joining two records is not automated.
   - The key stays the hash of the first URL. Never recompute a key from a posting's current URL.
4. Exit 2 means some lines were invalid. Show each reason to the applicant. The valid lines are already ingested. A corrupt ledger line stops the run: report its file and line.
5. Hand the new keys to `rank-postings`. Commit only `postings/inbox/` and `postings/ledger/` for this task, plus the files a relink printed. Pull first, push when done.

## Graph tags

Every posting and application note carries a derived `tags:` list so Obsidian's graph view links notes by `company/<name>`, `vertical/<name>` and `skill/<name>`. No wikilinks. `scripts/graph_tags.py` writes them: this skill at ingest, `rank-postings` after it sets `technologies`, `track-application` when it makes a packet. The vertical comes from `profile/verticals.yaml` (`verticals: {<company>: <vertical>}`, one coarse kebab-case word per company such as `healthcare` or `fintech`); a company not listed gets no vertical tag. When ingest or backfill lists companies with no vertical, research each one and add it, then run `backfill`. Adding entries to `profile/` needs the applicant's agreement. Other tags on a note are kept.

- `python3 scripts/graph_tags.py backfill --vault <vault> [--dry-run]` retags every posting and application note and lists companies with no vertical.
- `python3 scripts/graph_tags.py check --vault <vault>` exits 3 when any note's tags are out of date.

## Posted dates

`python3 scripts/backfill_posted.py --vault <vault> [--dry-run]` fills a blank or missing `posted:` on notes in `postings/inbox/`, `postings/shortlist/` and `applications/*/*/posting.md` from the board's public API: Greenhouse `first_published`, Ashby `publishedAt`, Lever `createdAt`. Closed postings and other sites keep `posted:` blank. It prints counts by outcome. Run it after a paste or note-leads ingest of board URLs, then rebuild the dashboard. Commit only the notes it changed.

## Ledger updates

Other skills change a posting's ledger line only through `scripts/ledger.py update --vault <vault> --key <key>` with `--score`, `--reasons`, `--decision` (`picked`, `passed`, `ignored`), `--outcome` (`response`, `screen`, `interview`, `offer`, `rejection`) or `--criteria-v`. `ledger.py lookup` prints a line. The script refuses any other field. Only `relink_posting.py` changes `url`, `old_urls` and, to correct it from the employer's page, `title` (step 3a). Code that matches postings by link uses `ledger.urls(line)`, which returns the current URL and the old ones.

## Checks

- The summary line `new N, duplicate N, invalid N` adds up to the lines in the input.
- Every new key has one inbox note and exactly one ledger line.
- Rerunning the same file prints `new 0` and writes nothing, unless `--refresh-text` changed a note body.
- Nothing outside `postings/inbox/` and `postings/ledger/` changed, except that a relink also updates `postings/shortlist/` notes and packet `posting.md` files with the key.

## Tests

`python3 -I tests/run_tests.py` and `python3 -I tests/test_graph_tags.py` run offline against `examples/vault`.
