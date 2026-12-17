#!/usr/bin/env python3
"""Fill the `posted:` date on posting notes from the employer's job board.

Usage: backfill_posted.py --vault <path> [--dry-run]

Reads every note in postings/inbox/, postings/shortlist/ and applications/*/*/posting.md
whose `posted:` is missing or blank, and whose URL is a Greenhouse, Ashby or Lever posting.
Asks that board's public API for the first-published date and writes it as `posted:
YYYY-MM-DD` right after `found:`. Changes nothing else. A closed posting, or a URL on any
other site, keeps a blank `posted:` (the dashboard falls back to `found` and marks it).
Hosts: boards-api.greenhouse.io, api.ashbyhq.com, api.lever.co. No key.
Exit 0 ok; 1 a vault folder is missing."""
import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ingest_postings import posted_date  # noqa: E402

GH = re.compile(r"greenhouse\.io/(?:embed/job_app\?for=)?([\w-]+)/jobs/(\d+)")
ASHBY = re.compile(r"jobs\.ashbyhq\.com/([^/?#]+)/([0-9a-f-]{36})")
LEVER = re.compile(r"jobs\.lever\.co/([^/?#]+)/([0-9a-f-]{36})")


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "job-hunt-backfill/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


class Boards:
    def __init__(self, fetch=fetch):
        self.fetch, self.ashby = fetch, {}

    def date(self, url):
        """Return (date or "", reason)."""
        m = GH.search(url)
        if m:
            j = self.fetch(f"https://boards-api.greenhouse.io/v1/boards/{m[1]}/jobs/{m[2]}")
            return (posted_date(j.get("first_published") or j.get("updated_at")), "greenhouse") if j else ("", "closed")
        m = ASHBY.search(url)
        if m:
            if m[1] not in self.ashby:
                d = self.fetch(f"https://api.ashbyhq.com/posting-api/job-board/{m[1]}")
                self.ashby[m[1]] = {j.get("id"): j for j in (d or {}).get("jobs", [])}
            j = self.ashby[m[1]].get(m[2])
            return (posted_date(j.get("publishedAt")), "ashby") if j else ("", "closed")
        m = LEVER.search(url)
        if m:
            j = self.fetch(f"https://api.lever.co/v0/postings/{m[1]}/{m[2]}?mode=json")
            return (posted_date(j.get("createdAt")), "lever") if j else ("", "closed")
        return "", "other site"


def frontmatter(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    return m


def set_posted(text, date):
    m = frontmatter(text)
    fm = m[1]
    if re.search(r"^posted:", fm, re.M):
        fm = re.sub(r"^posted:.*$", f"posted: {date}", fm, count=1, flags=re.M)
    elif re.search(r"^found:", fm, re.M):
        fm = re.sub(r"^(found:.*)$", rf"\1\nposted: {date}", fm, count=1, flags=re.M)
    else:
        fm = fm + f"\nposted: {date}"
    return "---\n" + fm + "\n---\n" + text[m.end():]


def notes(vault):
    for folder in ("inbox", "shortlist"):
        yield from sorted((vault / "postings" / folder).glob("*.md"))
    yield from sorted((vault / "applications").glob("*/*/posting.md"))


def main(argv=None, boards=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    vault = Path(a.vault)
    for need in ("postings/inbox", "postings/shortlist", "applications"):
        if not (vault / need).is_dir():
            print(f"missing vault folder: {vault / need}", file=sys.stderr)
            return 1
    boards = boards or Boards()
    counts = {}
    for path in notes(vault):
        text = path.read_text()
        m = frontmatter(text)
        if not m:
            continue
        cur = re.search(r"^posted:[ \t]*(\S*)", m[1], re.M)
        if cur and cur[1].strip('"'):
            counts["already set"] = counts.get("already set", 0) + 1
            continue
        u = re.search(r"^url:[ \t]*\"?([^\"\n]*)", m[1], re.M)
        url = u[1].strip() if u else ""
        try:
            date, why = boards.date(url) if url else ("", "no url")
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            date, why = "", f"error ({type(e).__name__})"
        counts[why if not date else "filled"] = counts.get(why if not date else "filled", 0) + 1
        new = set_posted(text, date)
        if new != text and not a.dry_run:
            path.write_text(new)
    print("backfill_posted:" + ("" if not a.dry_run else " dry run;"), ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
