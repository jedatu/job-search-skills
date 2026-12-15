#!/usr/bin/env python3
"""Compare aggregator outputs against postings found by hand.

  aggregator_test.py --known known.jsonl --result jsearch=js.jsonl --result jobspipe=jp.jsonl

known.jsonl: one line per hand-found posting: {"url","company","title"}.
result files: find_postings.py --out files, one per provider (run each with --portal).
A known posting is caught when its normalized URL matches, or its company and title match.
Prints a markdown table: caught, unique catches, direct ATS links, and links on sources the
applicant never scrapes (LinkedIn, Indeed, Workday) so they can be judged for use."""
import argparse
import json
import re
import sys
from urllib.parse import urlsplit

AVOID = ("linkedin.com", "indeed.com", "myworkdayjobs.com", "workday")
ATS = ("greenhouse.io", "lever.co", "ashbyhq.com")


def nurl(u):
    p = urlsplit((u or "").lower())
    return (p.netloc.removeprefix("www.") + p.path).rstrip("/")


def nkey(c, t):
    f = lambda s: re.sub(r"[^a-z0-9]+", "", (s or "").lower())
    return f(c) + "|" + f(t)


def load(path):
    return [json.loads(l) for l in open(path) if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--known", required=True)
    ap.add_argument("--result", action="append", required=True, help="name=path")
    a = ap.parse_args()
    known = load(a.known)
    if not known:
        sys.exit("known list is empty: the test needs postings found by hand")
    res = {}
    for r in a.result:
        name, _, path = r.partition("=")
        if not path:
            sys.exit("--result needs name=path")
        res[name] = load(path)
    caught = {}
    for name, rows in res.items():
        urls = {nurl(r["url"]) for r in rows}
        keys = {nkey(r["company"], r["title"]) for r in rows}
        caught[name] = {i for i, k in enumerate(known)
                        if nurl(k["url"]) in urls or nkey(k["company"], k["title"]) in keys}
    print(f"Known postings: {len(known)}\n")
    print("| Provider | Returned | Caught | Recall | Caught only here | Direct ATS links | Avoided-source links |")
    print("|---|---|---|---|---|---|---|")
    for name, rows in res.items():
        others = set().union(*(c for n, c in caught.items() if n != name)) if len(res) > 1 else set()
        host = lambda r: urlsplit(r["url"]).netloc.lower()
        ats = sum(any(h in host(r) for h in ATS) for r in rows)
        av = sum(any(h in host(r) for h in AVOID) for r in rows)
        c = caught[name]
        print(f"| {name} | {len(rows)} | {len(c)} | {len(c)/len(known):.0%} | {len(c - others)} | {ats} | {av} |")
    print("\nMissed by every provider:")
    miss = [k for i, k in enumerate(known) if not any(i in c for c in caught.values())]
    for k in miss or []:
        print(f"- {k['company']}: {k['title']}")
    if not miss:
        print("- none")


if __name__ == "__main__":
    main()
