#!/usr/bin/env python3
"""relink-posting: move a posting already in the vault to a better link. Standard library only.

  relink_posting.py --vault V --key K [--url NEW] [--title T] [--location L] [--salary S] [--dry-run]

Use it when the employer's own posting turns up for a job first saved from a job board or an aggregator.
The posting keeps its key, note, score, status, decision and any application packet. Only the link moves:
- the ledger line's url becomes NEW and the earlier URL is added to old_urls, so ingest, note-leads and
  anything else that matches by link still finds the same job from either URL;
- the posting note in postings/inbox/ or postings/shortlist/ gets url NEW;
- an application packet's posting.md with the same key gets url NEW.
It refuses when NEW already belongs to a different posting (a second record exists; join them by hand or
leave them), and does nothing when NEW is already the posting's link.
Corrections from the employer's page: --title, --location and --salary overwrite those fields in the
posting note and packet copies (ingest --refresh-text only fills blank ones). --title also sets the ledger
line's title; the key stays. A relink strips the marker " (employer posting not found)" from the title even
without --title. Leave out --url to correct a posting that already has its official link.
Then read the employer's page and run ingest_postings.py --refresh-text with a line for NEW to replace the
note's text, and re-rank the key.
Exit 0 done or nothing to do; 1 refused or failed."""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger  # noqa: E402

URL_LINE = re.compile(r'^url: .*$', re.M)
MARKER = " (employer posting not found)"


def unmark(title):
    """The title without the not-found marker that note-leads adds when only a board link was found."""
    t = (title or "").rstrip()
    return t[:-len(MARKER)].rstrip() if t.lower().endswith(MARKER.lower()) else t


def set_field(text, field, value):
    """Overwrite one frontmatter field. Returns the new text, or None when there is no frontmatter or no such field."""
    m = re.match(r"---\n.*?\n---\n", text, re.S)
    if not m or not re.search(rf"^{field}: .*$", m.group(), re.M):
        return None
    head = re.sub(rf"^{field}: .*$", lambda _: f"{field}: " + json.dumps(value, ensure_ascii=False), m.group(), count=1, flags=re.M)
    return head + text[m.end():]


def field(text, name):
    m = re.match(r"---\n.*?\n---\n", text, re.S)
    f = re.search(rf"^{name}: (.*)$", m.group(), re.M) if m else None
    if not f:
        return None
    try:
        return json.loads(f.group(1))
    except json.JSONDecodeError:
        return f.group(1).strip()


def set_url(text, url):
    """Swap the url: line in a note's frontmatter. Returns the new text, or None when there is no url line."""
    m = re.match(r"---\n.*?\n---\n", text, re.S)
    if not m:
        return None
    head = m.group()
    if URL_LINE.search(head):
        head = URL_LINE.sub(lambda _: "url: " + json.dumps(url, ensure_ascii=False), head, count=1)
    else:  # an older packet copy with no url line: add one after key
        if not re.search(r"^key: .*$", head, re.M):
            return None
        head = re.sub(r"^(key: .*)$", lambda k: k.group(1) + "\nurl: " + json.dumps(url, ensure_ascii=False), head,
                      count=1, flags=re.M)
    return head + text[m.end():]


def note_key(path):
    m = re.search(r"^key: (\S+)$", path.read_text(), re.M)
    return m.group(1) if m else None


def targets(vault, key):
    """Posting notes and packet copies that carry this key."""
    out = []
    for folder in ("inbox", "shortlist"):
        out += [p for p in (vault / "postings" / folder).glob(f"*-{key[:8]}.md") if note_key(p) == key]
    out += [p for p in (vault / "applications").glob("*/*/posting.md") if note_key(p) == key]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vault", required=True)
    ap.add_argument("--key", required=True)
    ap.add_argument("--url")
    ap.add_argument("--title")
    ap.add_argument("--location")
    ap.add_argument("--salary")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    vault, new = Path(a.vault), (a.url or "").strip()
    if not (vault / "profile").is_dir():
        sys.exit(f"not a vault (no profile/): {vault}")
    if a.url is None and a.title is None and a.location is None and a.salary is None:
        sys.exit("give --url, or a correction (--title, --location, --salary)")
    if a.url is not None and not re.match(r"^https?://\S+$", new):
        sys.exit(f"--url must be an http(s) link: {new!r}")
    if a.title is not None and not a.title.strip():
        sys.exit("--title cannot be empty")
    rows = [d for _, _, d in ledger.read_ledger(vault)]
    mine = [d for d in rows if d.get("key") == a.key]
    if len(mine) != 1:
        sys.exit(f"key {a.key}: expected exactly one ledger line, found {len(mine)}")
    d = mine[0]
    move = bool(new) and not (d.get("url") and ledger.normalize_url(d["url"]) == ledger.normalize_url(new))
    if move:
        n = ledger.normalize_url(new)
        for o in rows:
            if o.get("key") != a.key and n in {ledger.normalize_url(u) for u in ledger.urls(o)}:
                sys.exit(f"{new} already belongs to another posting, key {o['key']} ({o.get('company')}, {o.get('title')}); "
                         f"nothing written. Two records exist for this job: relink cannot join them.")
    # field corrections: the title loses the not-found marker on a move; explicit values always win
    fix = {f: v.strip() for f, v in (("title", a.title), ("location", a.location), ("salary", a.salary)) if v is not None}
    if move and "title" not in fix:
        fix["title"] = unmark(d.get("title"))  # each note copy is unmarked on its own below
    files = targets(vault, a.key)
    changes, fixed = [], {}
    for p in files:
        t = p.read_text()
        u = set_url(t, new) if move else t
        if u is None:
            sys.exit(f"note has no frontmatter key line, refusing to relink: {p}")
        for f, v in fix.items():
            old = field(u, f)
            val = unmark(old) if f == "title" and a.title is None and old is not None else v  # each copy loses its own marker
            if old is None or old == val:
                continue
            u = set_field(u, f, val)
            fixed.setdefault(f, (old, val))
        if u != t:
            changes.append((p, u))
    title = fix.get("title")
    retitle = title is not None and title != d.get("title")
    if not move and not changes and not retitle:
        print(f"relink-posting: {a.key} already links to {d.get('url')} and needs no correction; nothing to do")
        return 0
    tag = " (dry run, nothing written)" if a.dry_run else ""
    if not a.dry_run:
        for p, u in changes:
            p.write_text(u)
        # ledger last, as in ingest: a failed run leaves the ledger as it was
        if move:
            ledger.relink_line(vault, a.key, new)
        if retitle:
            ledger.retitle_line(vault, a.key, title)
    print(f"relink-posting{tag}: {a.key} {d.get('company')}, {d.get('title')}")
    if move:
        after = ledger.relinked(d, new)
        print(f"  url {d.get('url') or '(none)'} -> {after['url']}")
        print(f"  old_urls {json.dumps(after['old_urls'])}")
    if retitle:
        print(f"  ledger title -> {title}")
    for f, (old, val) in fixed.items():
        print(f"  {f} {json.dumps(old, ensure_ascii=False)} -> {json.dumps(val, ensure_ascii=False)}")
    print(f"  notes updated {len(changes)}" + ("" if files else " (no posting note found; ledger only)"))
    for p, _ in changes:
        print(f"  {p.relative_to(vault)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
