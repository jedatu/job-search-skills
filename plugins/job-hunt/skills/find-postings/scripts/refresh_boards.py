#!/usr/bin/env python3
"""Rebuild the public board directory, references/boards/<ats>.txt, from public lists on GitHub.

  refresh_boards.py [--verify] [--workers 8]

Sources are MIT-licensed lists of company board slugs (see SOURCES). Slugs are lowercased and
merged with the current directory, so a board never drops out because a source lost it.
--verify asks each board's public API once and keeps only boards that answer 200; boards that
answer 404 are dropped. Any other answer keeps the board. Hosts: raw.githubusercontent.com and,
with --verify, the three ATS API hosts. Standard library only. Prints counts; exit 1 when a source
cannot be read."""
import argparse
import concurrent.futures as cf
import csv
import datetime as dt
import io
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boards  # noqa: E402

RAW = "https://raw.githubusercontent.com/"
SOURCES = {  # (repo, path, format); both repos are MIT licensed
    "greenhouse": [("kalil0321/ats-scrapers", "main/ats-companies/greenhouse.csv", "csv"),
                   ("edwarddgao/openapply", "main/slugs/cc_greenhouse_FINAL.txt", "txt")],
    "ashby": [("kalil0321/ats-scrapers", "main/ats-companies/ashby.csv", "csv"),
              ("edwarddgao/openapply", "main/slugs/cc_ashby_FINAL.txt", "txt")],
    "lever": [("kalil0321/ats-scrapers", "main/ats-companies/lever.csv", "csv"),
              ("edwarddgao/openapply", "main/slugs/cc_lever_FINAL.txt", "txt")],
}
API = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json&limit=1",
}
UA = {"User-Agent": "job-hunt-refresh-boards/0.1"}
DENYLIST = Path.home() / ".config" / "job-hunt" / "denylist.txt"  # tools/build-denylist.py; this repo is public


def denied(slugs):
    """Slugs holding a local denylist value. The directory is committed to a public repo, so these stay out."""
    if not DENYLIST.is_file():
        return set()
    ents = [l.strip().lower() for l in DENYLIST.read_text().splitlines() if l.strip()]
    return {s for s in slugs if any(e in s for e in ents)}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read().decode()


def read_source(repo, path, fmt):
    """{slug: name or ""}."""
    text = get(RAW + repo + "/" + path)
    if fmt == "csv":
        return {r["slug"]: (r.get("name") or "").strip() for r in csv.DictReader(io.StringIO(text)) if r.get("slug")}
    return {l.strip(): "" for l in text.splitlines() if l.strip() and not l.startswith("#")}


def alive(ats, slug):
    try:
        urllib.request.urlopen(urllib.request.Request(API[ats].format(slug), headers=UA), timeout=30).close()
        return True
    except urllib.error.HTTPError as e:
        return e.code != 404
    except Exception:
        return True  # a network hiccup is not proof the board is gone


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    boards.DIR.mkdir(parents=True, exist_ok=True)
    failed = False
    for ats, srcs in SOURCES.items():
        p = boards.DIR / f"{ats}.txt"
        names = {boards.norm(k): v for k, v in boards._read(ats).items()} if p.is_file() else {}
        slugs = set(names)
        before = len(slugs)
        for repo, path, fmt in srcs:
            try:
                got = {}
                for s, n in read_source(repo, path, fmt).items():
                    got[boards.norm(s)] = n
                    if n and not names.get(boards.norm(s)):
                        names[boards.norm(s)] = n.replace("\t", " ")
            except Exception as e:  # noqa: BLE001
                print(f"FAILED {ats} {repo}/{path}: {e}", file=sys.stderr)
                failed = True
                continue
            slugs |= {s for s in got if boards.valid(s)}
        deny = denied(slugs)
        slugs -= deny
        bad_names = denied({n.lower() for n in names.values() if n})
        names = {s: n for s, n in names.items() if n.lower() not in bad_names}  # keep the board, drop the name
        dead = 0
        if a.verify:
            with cf.ThreadPoolExecutor(a.workers) as ex:
                ok = dict(zip(sorted(slugs), ex.map(lambda s: alive(ats, s), sorted(slugs))))
            dead = sum(1 for v in ok.values() if not v)
            slugs = {s for s, v in ok.items() if v}
        head = (f"# {ats} board slugs, public. Built {dt.date.today()} by refresh_boards.py from "
                + ", ".join(f"github.com/{r}" for r, _, _ in srcs) + " (MIT).\n")
        p.write_text(head + "".join(s + ("\t" + names[s] if names.get(s) else "") + "\n" for s in sorted(slugs)))
        print(f"{ats}: {len(slugs)} boards (was {before}" + (f", {dead} dead dropped" if a.verify else "")
              + (f", {len(deny)} left out by the local denylist" if deny else "") + ")")
    if not DENYLIST.is_file():
        print(f"warning: no {DENYLIST}; run tools/build-denylist.py before committing the directory", file=sys.stderr)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
