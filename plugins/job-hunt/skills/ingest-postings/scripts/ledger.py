#!/usr/bin/env python3
"""Posting key and ledger helpers. Standard library only.

Library: normalize_url, make_key, urls, read_ledger, append_lines, update_line, relink_line.
CLI (other skills call these; nothing else writes the ledger):
  ledger.py lookup --vault V --key K
  ledger.py update --vault V --key K [--score N] [--reasons a,b] [--decision picked|passed|ignored]
                   [--outcome response|screen|interview|offer|rejection] [--criteria-v N]
Ledger files are append-only except that update may change score, reasons, decision, outcome
and criteria_v on a posting's own line, and relink_posting.py may change url and old_urls.
A relinked line keeps its key (made from the first URL) and lists earlier URLs in old_urls; anything
that matches postings by URL must use urls(line), which returns the current URL and the old ones."""
import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl, urlencode

TRACKING = re.compile(r"^(utm_.*|gh_src|lever-source|lever-origin|ref|refid|source|src|fbclid|gclid|session_id|sessionid|sid)$", re.I)
FIELDS = ("key", "url", "company", "title", "source", "found", "score", "reasons", "decision", "outcome", "criteria_v")
DECISIONS = ("picked", "passed", "ignored")
OUTCOMES = ("response", "screen", "interview", "offer", "rejection", "closed")  # closed: the posting page is gone; only with decision passed


def norm_text(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def normalize_url(url):
    p = urlsplit(url.strip())
    host = p.netloc.lower()
    host = host[4:] if host.startswith("www.") else host
    q = sorted((k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not TRACKING.match(k))
    path = p.path.rstrip("/") or ""
    return f"{host}{path}" + (f"?{urlencode(q)}" if q else "")


def make_key(company, title, url, text=""):
    """Key over company, title and URL. A pasted posting with no URL uses a hash of its text in place of the URL."""
    third = normalize_url(url) if (url or "").strip() else "text:" + hashlib.sha256(norm_text(text).encode()).hexdigest()[:16]
    raw = "|".join((norm_text(company), norm_text(title), third))
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def urls(d):
    """Every URL a ledger line answers to: its current url, then any old_urls left by a relink."""
    return [u for u in [d.get("url") or ""] + list(d.get("old_urls") or []) if u]


def ledger_dir(vault):
    return Path(vault) / "postings" / "ledger"


def read_ledger(vault):
    """Return [(path, line_no, dict)] for every ledger line. A corrupt line is an error."""
    out = []
    for f in sorted(ledger_dir(vault).glob("*.jsonl")):
        for n, line in enumerate(f.read_text().splitlines(), 1):
            if not line.strip():
                continue
            try:
                out.append((f, n, json.loads(line)))
            except json.JSONDecodeError as e:
                sys.exit(f"corrupt ledger line {f}:{n}: {e}")
    return out


def append_lines(vault, month, lines):
    d = ledger_dir(vault)
    d.mkdir(parents=True, exist_ok=True)
    with open(d / f"{month}.jsonl", "a") as fh:
        for l in lines:
            fh.write(json.dumps(l, ensure_ascii=False, separators=(",", ":")) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def _rewrite(vault, key, change):
    hits = [(f, n) for f, n, d in read_ledger(vault) if d.get("key") == key]
    if len(hits) != 1:
        sys.exit(f"key {key}: expected exactly one ledger line, found {len(hits)}")
    f, n = hits[0]
    lines = f.read_text().splitlines()
    d = json.loads(lines[n - 1])
    change(d)
    lines[n - 1] = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
    fd, tmp = tempfile.mkstemp(dir=f.parent, suffix=".tmp")
    with os.fdopen(fd, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    os.replace(tmp, f)
    return d


def update_line(vault, key, changes):
    allowed = {"score", "reasons", "decision", "outcome", "criteria_v"}
    bad = set(changes) - allowed
    if bad:
        sys.exit(f"ledger update may not change: {sorted(bad)}")
    if changes.get("decision") not in (None, *DECISIONS):
        sys.exit(f"decision must be one of {DECISIONS}")
    if changes.get("outcome") not in (None, *OUTCOMES):
        sys.exit(f"outcome must be one of {OUTCOMES}")
    return _rewrite(vault, key, lambda d: d.update(changes))


def relinked(d, new_url):
    """The url and old_urls a line gets when its posting moves to new_url. The key never changes."""
    n = normalize_url(new_url)
    old, seen = [], {n}
    for u in urls(d):
        if normalize_url(u) not in seen:
            seen.add(normalize_url(u))
            old.append(u)
    return {"url": new_url.strip(), "old_urls": old}


def relink_line(vault, key, new_url):
    return _rewrite(vault, key, lambda d: d.update(relinked(d, new_url)))


def retitle_line(vault, key, title):
    """Correct the title after a relink, from the employer's own page. Only relink_posting.py calls it; the key never changes."""
    return _rewrite(vault, key, lambda d: d.update({"title": title.strip()}))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    lk = sub.add_parser("lookup")
    up = sub.add_parser("update")
    for s in (lk, up):
        s.add_argument("--vault", required=True)
        s.add_argument("--key", required=True)
    up.add_argument("--score", type=int)
    up.add_argument("--reasons")
    up.add_argument("--decision")
    up.add_argument("--outcome")
    up.add_argument("--criteria-v", type=int, dest="criteria_v")
    a = ap.parse_args()
    if a.cmd == "lookup":
        hits = [d for _, _, d in read_ledger(a.vault) if d.get("key") == a.key]
        if not hits:
            sys.exit(f"no ledger line for key {a.key}")
        print(json.dumps(hits[0]))
        return
    ch = {k: v for k, v in (("score", a.score), ("decision", a.decision), ("outcome", a.outcome),
                            ("criteria_v", a.criteria_v)) if v is not None}
    if a.reasons is not None:
        ch["reasons"] = [r for r in a.reasons.split(",") if r]
    if not ch:
        sys.exit("nothing to update")
    print(json.dumps(update_line(a.vault, a.key, ch)))


if __name__ == "__main__":
    main()
