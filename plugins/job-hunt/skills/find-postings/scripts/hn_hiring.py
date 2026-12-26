#!/usr/bin/env python3
"""Find company job boards in Hacker News's monthly "Ask HN: Who is hiring?" thread.

  hn_hiring.py --vault V [--add] [--dry-run] [--today YYYY-MM-DD]

Reads the newest thread by the whoishiring account through the HN Search API (hn.algolia.com,
free, no key), pulls every Greenhouse, Ashby and Lever board linked in its top-level posts, and
lists the boards the sweep does not read yet. --add appends them to postings/boards.jsonl (source
hn). It never writes postings: the sweep reads the boards and the usual filters apply. Writes one
run report line (portal hn_hiring) unless --dry-run. Exit 2 when the API cannot be read."""
import argparse
import datetime as dt
import html
import json
import re
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import boards  # noqa: E402
import lib  # noqa: E402
from ats_search import write_runs  # noqa: E402

API = "https://hn.algolia.com/api/v1"
HREF = re.compile(r"""https?://[^\s"'<>]+""")


def latest_thread():
    d = lib.fetch_json(f"{API}/search_by_date?tags=story,author_whoishiring&hitsPerPage=10")
    for h in d.get("hits", []):
        if (h.get("title") or "").lower().startswith("ask hn: who is hiring"):
            return h["objectID"], h["title"]
    raise lib.FetchError("no 'Who is hiring?' thread in the newest whoishiring stories")


def post_urls(item):
    """Every URL in the thread's top-level posts (one per company)."""
    out = []
    for c in item.get("children") or []:
        out += [u.rstrip(".,);") for u in HREF.findall(html.unescape(c.get("text") or ""))]
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--vault", required=True)
    ap.add_argument("--add", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--today")
    a = ap.parse_args()
    portals_cfg = lib.load_yaml(a.vault, "profile/portals.yaml")
    run_id = uuid.uuid4().hex[:8]
    try:
        sid, title = latest_thread()
        item = lib.fetch_json(f"{API}/items/{sid}")
    except (lib.Blocked, lib.FetchError) as e:
        stop = "blocked" if isinstance(e, lib.Blocked) else "error"
        if not a.dry_run:
            write_runs(a.vault, [lib.report(run_id, "hn_hiring", "whoishiring", 0, 0, stop, kept=0, error=str(e))])
        print(f"FAILED hn_hiring: {stop} {e}", file=sys.stderr)
        sys.exit(2)
    posts = len(item.get("children") or [])
    found = boards.from_urls(post_urls(item))
    today = dt.date.fromisoformat(a.today) if a.today else None
    if a.add and not a.dry_run:
        new = boards.add(a.vault, portals_cfg, found, "hn", today)
    else:
        excl = boards.excluded(portals_cfg)
        new = {}
        for ats in boards.ATS:
            have = set(boards.sweep_list(a.vault, portals_cfg, ats)) | set(boards.watched(portals_cfg, ats))
            n = sorted(b for b in found[ats] if b not in have and not boards.is_excluded(b, "", excl))
            if n:
                new[ats] = n
    linked = sum(len(v) for v in found.values())
    if not a.dry_run:
        write_runs(a.vault, [lib.report(run_id, "hn_hiring", f"story:{sid}", 1, posts, "no_more_pages", kept=0,
                                        boards=linked, new_boards=sum(map(len, new.values())))])
    print(f"hn_hiring: {title}: {posts} posts, {linked} ATS boards linked, {sum(map(len, new.values()))} new"
          + (" added to postings/boards.jsonl" if a.add and not a.dry_run else ""))
    for ats, bl in new.items():
        print(f"  {ats}: {', '.join(bl)}")


if __name__ == "__main__":
    main()
