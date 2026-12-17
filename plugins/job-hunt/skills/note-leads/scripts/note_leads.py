#!/usr/bin/env python3
"""note-leads helper. Standard library only. Reads the shared Apple Note's NEW section, checks each link
against the vault ledger and clears links once their postings are ingested. macOS only for the real note
(it calls osascript); --html FILE reads a saved copy of the note body instead, for tests and dry runs.

  note_leads.py check --vault V [--note NAME | --html FILE]
      One JSON line per link under NEW: url, normalized, status (new or seen), and for a seen link its
      key, company, title and decision. Summary on stderr. Exit 0 whether or not there are links.
  note_leads.py seen --vault V --company C [--title T]
      Ledger lines for a company, to catch the same job posted under another URL.
  note_leads.py clear --vault V --frag a,b [--note NAME | --html FILE --out FILE] [--backup-dir D]
      Removes the NEW entries that contain each fragment. Each fragment must match exactly one entry
      and its link must be in the ledger. A link saved under the employer's URL instead is cleared with
      <fragment>=<key>, where key is that posting's ledger key. Saves the note body to the backup folder first, and refuses to
      write if the note changed since it was read. The note is read and written; PROCESSED is never touched.
  note_leads.py reconcile --vault V [--note NAME | --html FILE]
      Read only. Lists rows of the old PROCESSED table whose link is not in the ledger.
"""
import argparse
import datetime as dt
import html
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ingest-postings" / "scripts"))
import ledger  # noqa: E402

MARK = "<div>PROCESSED</div>"
URL_RE = re.compile(r"https?://[^\s<>\"']+")
ENTRY = re.compile(r"<div>(?:(?!</div>).)*</div>\n(?:<div><br></div>\n)?", re.S)


def note_name(a):
    """The note to read: --note, else `note:` in <vault>/profile/note-leads.yaml. Never a default in this repo."""
    if a.note:
        return a.note
    f = Path(a.vault) / "profile" / "note-leads.yaml"
    if not f.is_file():
        sys.exit(f"missing {f}: it holds one line, note: <name of the shared Apple Note>")
    m = re.search(r"^note:\s*(.+?)\s*$", f.read_text(), re.M)
    if not m or not m.group(1).strip("\"' "):
        sys.exit(f"{f} has no note: line")
    return m.group(1).strip("\"'")


def read_note(a):
    if a.html:
        return Path(a.html).read_text()
    if sys.platform != "darwin":
        sys.exit("reading the Apple Note needs macOS (osascript). Run this on the Mac, or pass --html FILE.")
    name = note_name(a)
    r = subprocess.run(["osascript", "-e", f'tell application "Notes" to get body of note "{name}"'],
                       capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"cannot read the note {name!r}: {r.stderr.strip()}")
    return r.stdout


def write_note(a, body):
    if a.html:
        Path(a.out).write_text(body)
        return
    tmp = Path(a.backup_dir).expanduser() / "write.html"
    tmp.write_text(body)
    r = subprocess.run(["osascript", "-e", f'set h to read (POSIX file "{tmp}") as «class utf8»',
                        "-e", f'tell application "Notes" to set body of note "{note_name(a)}" to h'], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"cannot write the note: {r.stderr.strip()}")


def split(body):
    parts = body.split(MARK)
    if len(parts) != 2:
        sys.exit("PROCESSED heading not found exactly once; stop and look at the note")
    return parts


def links(pre):
    seen, out = set(), []
    for u in re.findall(r'href="([^"]+)"', pre) + URL_RE.findall(html.unescape(re.sub(r"<[^>]+>", " ", pre))):
        u = html.unescape(u).rstrip(".,);")
        if u not in seen and URL_RE.fullmatch(u):
            seen.add(u)
            out.append(u)
    return out


def ledger_by_url(vault):
    if not (Path(vault) / "profile").is_dir():
        sys.exit(f"not a vault (no profile/): {vault}")
    m = {}  # a vault with no postings yet has no ledger folder: nothing is seen
    for _, _, d in (ledger.read_ledger(vault) if ledger.ledger_dir(vault).is_dir() else []):
        if d.get("url"):
            m.setdefault(ledger.normalize_url(d["url"]), d)
    return m


def cmd_check(a):
    by_url = ledger_by_url(a.vault)
    n_new = n_seen = 0
    for u in links(split(read_note(a))[0]):
        norm = ledger.normalize_url(u)
        d = by_url.get(norm)
        row = {"url": u, "normalized": norm, "status": "seen" if d else "new"}
        if d:
            row.update({k: d.get(k) for k in ("key", "company", "title", "decision")})
            n_seen += 1
        else:
            n_new += 1
        print(json.dumps(row))
    print(f"new {n_new}, seen {n_seen}" if n_new + n_seen else "nothing under NEW", file=sys.stderr)


def cmd_seen(a):
    c = ledger.norm_text(a.company)
    t = ledger.norm_text(a.title) if a.title else ""
    for _, _, d in ledger.read_ledger(a.vault):
        if ledger.norm_text(d.get("company")) == c and (not t or t in ledger.norm_text(d.get("title"))):
            print(json.dumps({k: d.get(k) for k in ("key", "company", "title", "url", "found", "score", "decision")}))


def cmd_clear(a):
    by_url = ledger_by_url(a.vault)
    keys = {d.get("key") for d in by_url.values()}
    body = read_note(a)
    pre, post = split(body)
    items = [f for f in a.frag.split(",") if f]
    for item in items:
        frag, _, key = item.partition("=")
        if key and key not in keys:
            sys.exit(f"key {key} is not in the ledger; nothing written")
        hits = [m for m in ENTRY.finditer(pre) if frag in html.unescape(m.group())]
        if len(hits) != 1:
            sys.exit(f"{frag!r} matches {len(hits)} NEW entries, expected 1; nothing written")
        got = links(hits[0].group())
        missing = [] if key else [u for u in got if ledger.normalize_url(u) not in by_url]
        if missing:
            sys.exit(f"link not in the ledger yet, ingest it first: {missing[0]}; if it was saved under the employer's URL, "
                     f"pass <fragment>=<key>; nothing written")
        pre = pre[:hits[0].start()] + pre[hits[0].end():]
    backups = Path(a.backup_dir).expanduser()
    backups.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    (backups / f"{stamp}-before.html").write_text(body)
    if read_note(a) != body:
        sys.exit("note changed since it was read; nothing written, run again")
    write_note(a, pre + MARK + post)
    print(f"cleared {len(items)} entries; backup {backups / (stamp + '-before.html')}")


def cmd_reconcile(a):
    by_url = ledger_by_url(a.vault)
    post = split(read_note(a))[1]
    rows = re.findall(r"<tr>.*?</tr>", post, re.S)[1:]
    missing = 0
    for r in rows:
        us = re.findall(r'href="([^"]+)"', r)
        cells = [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split()) for c in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)]
        if us and ledger.normalize_url(html.unescape(us[0])) in by_url:
            continue
        missing += 1
        print(json.dumps({"url": html.unescape(us[0]) if us else "", "cells": cells[:3]}))
    print(f"rows {len(rows)}, not in the ledger {missing}", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "seen", "clear", "reconcile"):
        s = sub.add_parser(name)
        s.add_argument("--vault", required=True)
        if name != "seen":
            s.add_argument("--note", help="note name; default is note: in profile/note-leads.yaml")
            s.add_argument("--html")
        if name == "seen":
            s.add_argument("--company", required=True)
            s.add_argument("--title")
        if name == "clear":
            s.add_argument("--frag", required=True)
            s.add_argument("--out")
            s.add_argument("--backup-dir", default="~/.job-hunt/note-backups")
    a = ap.parse_args()
    if a.cmd == "clear" and a.html and not a.out:
        sys.exit("--html needs --out for clear")
    {"check": cmd_check, "seen": cmd_seen, "clear": cmd_clear, "reconcile": cmd_reconcile}[a.cmd](a)


if __name__ == "__main__":
    main()
