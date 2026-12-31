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
      Removes the NEW entries that contain each fragment. Each fragment must match one entry, or several
      entries that hold the same link (a link pasted more than once; all copies go), and its link must be
      in the ledger. A link saved under the employer's URL instead is cleared with
      <fragment>=<key>, where key is that posting's ledger key.
  note_leads.py process --vault V --keys a,b [--frag f1=key1,f2=key2] [--expired a] [--note NAME | --html FILE --out FILE]
      Moves handled links to PROCESSED: removes each NEW entry named in --frag (fragment=key), adds one row
      per key built from the vault (company link and title, rank, found, status, salary, summary), then sorts
      the whole PROCESSED table by found date, newest first, higher rank first within a day. A key that already
      has a row (same link) is not added twice. --expired marks keys whose page was closed. Saves the note body
      to the backup folder first, and refuses to write if the note changed since it was read.
  note_leads.py refresh --vault V [--dry-run] [--note NAME | --html FILE --out FILE] [--backup-dir D]
      Brings the Status cell of each PROCESSED row in step with the vault: the application note's status and
      applied date, else the ledger decision (Closed, not Passed, for a posting that closed). Only the Status cell changes; rank, summary and order stay.
      Any text in the cell beyond the status, such as a typed note, is kept after the new status.
      An Applied or later application status (Screening, Interviewing, ...) is never replaced without an application, and a row the vault says nothing about is left alone. Writes only
      when a cell changed, after the same backup and changed-note check as process. --dry-run prints changes.
  note_leads.py reasons --vault V [--dry-run] [--note NAME | --html FILE --out FILE] [--backup-dir D]
      Backfill for rows added before Excluded rows carried a reason: fills the empty Summary cell of each row ranked
      Excluded with the posting's summary, else its reason codes in plain words. Never changes a cell that has
      text, the Status cell or any other cell. Same backup and changed-note check as process. --dry-run prints it.
  note_leads.py relink --vault V --keys a,b [--dry-run] [--note NAME | --html FILE --out FILE] [--backup-dir D]
      After relink_posting.py moved a posting to the employer's own link: points each PROCESSED row that still
      links to one of the posting's old URLs at its current URL, and in that row's first cell drops the marker
      "(employer posting not found)" and puts the posting's corrected title. No other cell changes. Same backup
      and changed-note check as process. --dry-run prints the changes.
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
        for u in ledger.urls(d):  # a relinked posting answers to its old URLs too
            m.setdefault(ledger.normalize_url(u), d)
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


def entries_for(pre, frag):
    """The NEW entries a fragment names: exactly one, or several that all hold the same links (one link pasted
    more than once). Exits when the fragment matches nothing or entries with different links."""
    hits = [m for m in ENTRY.finditer(pre) if frag in html.unescape(m.group())]
    sets = {frozenset(ledger.normalize_url(u) for u in links(m.group())) for m in hits}
    if not hits or (len(hits) > 1 and (len(sets) != 1 or not next(iter(sets)))):
        sys.exit(f"{frag!r} matches {len(hits)} NEW entries" + (" with different links" if hits else "")
                 + ", expected 1 or copies of one link; nothing written")
    return hits


def drop(pre, hits):
    for m in sorted(hits, key=lambda m: m.start(), reverse=True):
        pre = pre[:m.start()] + pre[m.end():]
    return pre


def cmd_clear(a):
    by_url = ledger_by_url(a.vault)
    keys = {d.get("key") for d in by_url.values()}
    body = read_note(a)
    pre, post = split(body)
    items = [f for f in a.frag.split(",") if f]
    removed = 0
    for item in items:
        frag, _, key = item.partition("=")
        if key and key not in keys:
            sys.exit(f"key {key} is not in the ledger; nothing written")
        hits = entries_for(pre, frag)
        got = links(hits[0].group())
        missing = [] if key else [u for u in got if ledger.normalize_url(u) not in by_url]
        if missing:
            sys.exit(f"link not in the ledger yet, ingest it first: {missing[0]}; if it was saved under the employer's URL, "
                     f"pass <fragment>=<key>; nothing written")
        removed += len(hits)
        pre = drop(pre, hits)
    backups = Path(a.backup_dir).expanduser()
    backups.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    (backups / f"{stamp}-before.html").write_text(body)
    if read_note(a) != body:
        sys.exit("note changed since it was read; nothing written, run again")
    write_note(a, pre + MARK + post)
    print(f"cleared {removed} entries for {len(items)} fragments; backup {backups / (stamp + '-before.html')}")


TD = ('<td valign="top" style="border-style: solid; border-width: 1.0px 1.0px 1.0px 1.0px; '
      'border-color: #ccc; padding: 3.0px 5.0px 3.0px 5.0px; min-width: 70px">')
BANDS = ((75, "Strong"), (60, "Good"), (45, "Moderate"), (0, "Weak"))


def fm(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    out = {}
    for line in (m.group(1).splitlines() if m else []):
        k, _, v = line.partition(":")
        v = v.strip()
        try:
            out[k.strip()] = json.loads(v) if v[:1] in '"[' else v
        except json.JSONDecodeError:
            out[k.strip()] = v
    return out


def vault_notes(vault, keys):
    """key -> frontmatter of its posting note (inbox or shortlist), and key -> applied date from application notes."""
    notes, applied = {}, {}
    for sub in ("inbox", "shortlist"):
        for f in (Path(vault) / "postings" / sub).glob("*.md"):
            d = fm(f.read_text())
            if d.get("key") in keys:
                notes[d["key"]] = d
    for f in (Path(vault) / "applications").glob("**/posting.md"):
        d = fm(f.read_text())
        if d.get("key") in keys:
            a = fm((f.parent / "application.md").read_text()) if (f.parent / "application.md").is_file() else {}
            applied[d["key"]] = a.get("applied") or ""
            notes.setdefault(d["key"], d)
    return notes, applied


def rank_text(led, expired):
    if expired:
        return "Expired"
    sc = led.get("score")
    reasons = led.get("reasons") or []
    excl = any(str(r).startswith(("excl:", "gate:")) for r in reasons)
    if not isinstance(sc, (int, float)):
        return "0 Excluded" if excl else "0 Weak"
    if excl:
        return f"{int(sc)} Excluded"
    return f"{int(sc)} " + next(n for lo, n in BANDS if sc >= lo)


REASONS = {  # plain words for an Excluded row with no written summary; applicant values never go here
    "gate:clearance": "Needs a security clearance",
    "gate:out_of_scope": "Outside the search's scope",
    "gate:deal_breaker": "Hits a deal-breaker",
    "gate:sponsorship_needed": "Work authorization does not fit",
    "gate:non_us": "Based outside the US",
    "gate:title_dropped": "Title is excluded by the search",
    "gate:keyword": "Has an excluded keyword",
    "excl:pay": "Pay band is under the floor",
    "excl:mgmt_years": "Asks for more management years than the limit",
    "excl:manages_managers": "Requires managing managers",
    "excl:stack": "Main stack is ruled out",
    "excl:language": "Needs a language not in the record",
    "loc:relocation": "would need relocation",
}


def reason_text(reasons):
    """'Needs a security clearance; would need relocation.' from gate:, excl: and relocation codes; '' when none apply."""
    out = []
    for r in reasons or []:
        r = str(r)
        if r.startswith("excl:core:"):
            out.append(f"Main work is {r.split(':', 2)[2]}, below the level needed")
        elif r in REASONS:
            out.append(REASONS[r])
    reloc = REASONS["loc:relocation"]
    out = [x for x in dict.fromkeys(out) if x != reloc] + ([reloc] if reloc in out else [])
    if out in ([], [reloc]):
        return ""
    text = "; ".join(x if i == 0 else x[0].lower() + x[1:] for i, x in enumerate(out))
    return text + "."


def summary_text(led, note):
    """The row's summary: the posting's own summary, else for an Excluded or gated posting the reason in plain words."""
    s = " ".join((note.get("summary") or "").split()[:30])
    if s:
        return s
    reasons = note.get("reasons") or led.get("reasons") or []
    if any(str(r).startswith(("excl:", "gate:")) for r in reasons):
        return reason_text(reasons)
    return ""


def status_text(led, applied):
    if applied is not None and applied:
        return f"Applied {applied}"
    if led.get("decision") == "passed":
        return "Closed" if led.get("outcome") == "closed" else "Passed"
    if led.get("decision") == "picked" or applied == "":
        return "Picked, not applied"
    return "Not applied"


LATER = ("screening", "interviewing", "offer", "rejected", "withdrawn")


def applications(vault):
    """key -> (status, applied) and normalized url -> (status, applied), from applications/**/posting.md."""
    by_key, by_url = {}, {}
    for f in (Path(vault) / "applications").glob("**/posting.md"):
        d = fm(f.read_text())
        a = fm((f.parent / "application.md").read_text()) if (f.parent / "application.md").is_file() else {}
        v = ((a.get("status") or "").strip().lower(), (a.get("applied") or "").strip())
        if d.get("key"):
            by_key[d["key"]] = v
        if d.get("url"):
            by_url[ledger.normalize_url(d["url"])] = v
    return by_key, by_url


def app_status(app, led):
    """Status cell text from an application (status, applied) and a ledger line; None when the vault says nothing."""
    if app:
        st, applied = app
        if st in LATER:
            return f"{st.capitalize()}, applied {applied}" if applied else st.capitalize()
        if applied or st == "applied":
            return f"Applied {applied}".strip()
        if st in ("draft", "ready"):
            return "Picked, not applied"
    if led:
        if led.get("decision") == "passed":
            return "Closed" if led.get("outcome") == "closed" else "Passed"  # a closed posting is not a decline
        if led.get("decision") == "picked":
            return "Picked, not applied"
    return None


STATUS_RE = re.compile(r"^(?:(?:Screening|Interviewing|Offer|Rejected|Withdrawn)(?:, applied \d{4}-\d{2}-\d{2})?"
                       r"|Applied(?: \d{4}-\d{2}-\d{2})?|Picked, not applied|Not applied|Passed|Closed)[\s.,;:-]*", re.I)


def keep_note(old):
    """Text in a Status cell beyond the status itself, such as a note someone typed; refresh keeps it."""
    return STATUS_RE.sub("", old, count=1).strip()


def status_html(text):
    e = html.escape(text)
    return f"<b>{e}</b>" if re.search(r"(^|, )[Aa]pplied", text) else e


def cmd_refresh(a):
    by_url = ledger_by_url(a.vault)
    app_key, app_url = applications(a.vault)
    body = read_note(a)
    pre, post = split(body)
    rows = list(re.finditer(r"<tr>.*?</tr>", post, re.S))
    if not rows:
        sys.exit("PROCESSED has no table; stop and look at the note")
    out, last, changed = [], 0, 0
    for r in rows[1:]:
        row = r.group()
        us = re.findall(r'href="([^"]+)"', row)
        cells = list(re.finditer(r"(<td[^>]*>)(.*?)(</td>)", row, re.S))
        if not us or len(cells) < 4:
            continue
        url = ledger.normalize_url(html.unescape(us[0]))
        led = by_url.get(url)
        app = app_url.get(url) or (app_key.get(led.get("key")) if led else None)
        new = app_status(app, led)
        c = cells[3]
        old = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", c.group(2))).split())
        if new is not None and keep_note(old):
            new = f"{new} {keep_note(old)}"
        if new is None or new == old or (re.match(r"(Applied|Screening|Interviewing|Offer|Rejected|Withdrawn)\b", old, re.I) and not app):
            continue
        cell = f"{c.group(1)}<div>{status_html(new)}</div>\n{c.group(3)}"
        row = row[:c.start()] + cell + row[c.end():]
        changed += 1
        print(json.dumps({"url": html.unescape(us[0]), "from": old, "to": new}))
        out.append(post[last:r.start()] + row)
        last = r.end()
    post = "".join(out) + post[last:]
    if a.dry_run or not changed:
        print(f"rows {len(rows) - 1}, status changes {changed}" + (" (dry run, nothing written)" if a.dry_run and changed else ""))
        return
    backups = Path(a.backup_dir).expanduser()
    backups.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    (backups / f"{stamp}-before.html").write_text(body)
    if read_note(a) != body:
        sys.exit("note changed since it was read; nothing written, run again")
    write_note(a, pre + MARK + post)
    print(f"rows {len(rows) - 1}, status changes {changed}; backup {backups / (stamp + '-before.html')}")


def cmd_reasons(a):
    """Fills the empty Summary cell of each Excluded PROCESSED row with its reason. Touches no other cell."""
    by_url = ledger_by_url(a.vault)
    body = read_note(a)
    pre, post = split(body)
    rows = list(re.finditer(r"<tr>.*?</tr>", post, re.S))
    if not rows:
        sys.exit("PROCESSED has no table; stop and look at the note")
    found = []
    for r in rows[1:]:
        us = re.findall(r'href="([^"]+)"', r.group())
        cells = list(re.finditer(r"(<td[^>]*>)(.*?)(</td>)", r.group(), re.S))
        text = [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", c.group(2))).split()) for c in cells]
        if not us or len(cells) < 6 or "Excluded" not in text[1] or text[5]:
            continue
        found.append((r, cells[5], html.unescape(us[0]), by_url.get(ledger.normalize_url(html.unescape(us[0])))))
    notes, _ = vault_notes(a.vault, {led.get("key") for *_, led in found if led})
    out, last, filled, unknown = [], 0, 0, 0
    for r, c, url, led in found:
        why = summary_text(led, notes.get(led.get("key"), {})) if led else ""
        if not why:
            unknown += 1
            print(json.dumps({"url": url, "skipped": "no reason in the vault" if led else "not in the ledger"}))
            continue
        row = r.group()
        row = row[:c.start()] + f"{c.group(1)}<div>{html.escape(why)}</div>\n{c.group(3)}" + row[c.end():]
        print(json.dumps({"url": url, "summary": why}))
        out.append(post[last:r.start()] + row)
        last = r.end()
        filled += 1
    post = "".join(out) + post[last:]
    msg = f"rows {len(rows) - 1}, Excluded with no summary {len(found)}, filled {filled}, left empty {unknown}"
    if a.dry_run or not filled:
        print(msg + (" (dry run, nothing written)" if a.dry_run and filled else ""))
        return
    backups = Path(a.backup_dir).expanduser()
    backups.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    (backups / f"{stamp}-before.html").write_text(body)
    if read_note(a) != body:
        sys.exit("note changed since it was read; nothing written, run again")
    write_note(a, pre + MARK + post)
    print(f"{msg}; backup {backups / (stamp + '-before.html')}")


def build_row(led, note, applied, expired):
    e = html.escape
    url = note.get("url") or led.get("url") or ""
    company, title = note.get("company") or led.get("company") or "", note.get("title") or led.get("title") or ""
    summary = summary_text(led, note)
    status = e(status_text(led, applied))
    if status.startswith("Applied"):
        status = f"<b>{status}</b>"
    first = (f'{TD}<div><u><a href="{e(url)}">{e(company)}</a></u><br></div>\n<div>{e(title)}</div>\n</td>')
    rest = [e(rank_text(led, expired)), e(led.get("found") or note.get("found") or ""), status, e(note.get("salary") or ""), e(summary)]
    return "<tr>" + first + "".join(f"{TD}<div>{c}</div>\n</td>" for c in rest) + "</tr>"


def row_key(row):
    """Sort key: found date newest first, then higher score."""
    c = [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", x)).split()) for x in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
    found = c[2] if len(c) > 2 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", c[2]) else "0000-00-00"
    m = re.match(r"(\d+)", c[1]) if len(c) > 1 else None
    return (found, int(m.group(1)) if m else -1)


def sort_table(post):
    rows = list(re.finditer(r"<tr>.*?</tr>", post, re.S))
    if len(rows) < 3:
        return post
    head, body = rows[0], rows[1:]
    ordered = sorted((r.group() for r in body), key=row_key, reverse=True)
    start, end = body[0].start(), body[-1].end()
    between = post[start:end]
    gaps = re.sub(r"<tr>.*?</tr>", "\x00", between, flags=re.S).split("\x00")
    if any(g.strip() for g in gaps):
        sys.exit("PROCESSED rows are not one plain table; stop and look at the note")
    return post[:start] + "".join(ordered) + post[end:]


def cmd_process(a):
    by_key = {d.get("key"): d for d in ledger_by_url(a.vault).values()}
    for _, _, d in (ledger.read_ledger(a.vault) if ledger.ledger_dir(a.vault).is_dir() else []):
        by_key.setdefault(d.get("key"), d)
    keys = [k for k in a.keys.split(",") if k]
    frags = [f.partition("=") for f in (a.frag or "").split(",") if f]
    expired = set(k for k in (a.expired or "").split(",") if k)
    for k in keys + [f[2] for f in frags] + list(expired):
        if k not in by_key:
            sys.exit(f"key {k} is not in the ledger; nothing written")
    for f, _, k in frags:
        if not k or k not in keys:
            sys.exit(f"--frag {f!r} needs =<key> with a key also in --keys; nothing written")
    notes, applied = vault_notes(a.vault, set(keys))
    body = read_note(a)
    pre, post = split(body)
    moved = 0
    for frag, _, _ in frags:
        hits = entries_for(pre, frag)
        moved += len(hits)
        pre = drop(pre, hits)
    rows = re.findall(r"<tr>.*?</tr>", post, re.S)
    if not rows:
        sys.exit("PROCESSED has no table; stop and look at the note")
    have = {ledger.normalize_url(html.unescape(u)) for r in rows[1:] for u in re.findall(r'href="([^"]+)"', r)[:1]}
    added = 0
    new_rows = ""
    for k in keys:
        led, note = by_key[k], notes.get(k, {})
        url = note.get("url") or led.get("url") or ""
        if any(ledger.normalize_url(u) in have for u in [url] + ledger.urls(led) if u):
            continue  # a row already links to this job, by its current or an old URL
        new_rows += build_row(led, note, applied.get(k), k in expired)
        added += 1
    last = list(re.finditer(r"<tr>.*?</tr>", post, re.S))[-1]
    post = post[:last.end()] + new_rows + post[last.end():]
    post = sort_table(post)
    backups = Path(a.backup_dir).expanduser()
    backups.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    (backups / f"{stamp}-before.html").write_text(body)
    if read_note(a) != body:
        sys.exit("note changed since it was read; nothing written, run again")
    write_note(a, pre + MARK + post)
    print(f"moved {moved} NEW entries, added {added} PROCESSED rows, sorted {len(rows) - 1 + added} rows newest first; "
          f"backup {backups / (stamp + '-before.html')}")


NOT_FOUND = re.compile(r"\s*\(employer posting not found\)", re.I)


def cmd_relink(a):
    """Points PROCESSED rows at a relinked posting's current URL and corrects the title in their first cell."""
    by_key = {}
    for _, _, d in (ledger.read_ledger(a.vault) if ledger.ledger_dir(a.vault).is_dir() else []):
        by_key.setdefault(d.get("key"), d)
    keys = [k for k in a.keys.split(",") if k]
    for k in keys:
        if k not in by_key:
            sys.exit(f"key {k} is not in the ledger; nothing written")
    notes, _ = vault_notes(a.vault, set(keys))
    old_to_key = {}
    for k in keys:
        cur = ledger.normalize_url(by_key[k].get("url") or "")
        for u in ledger.urls(by_key[k]):
            if ledger.normalize_url(u) != cur:
                old_to_key[ledger.normalize_url(u)] = k
    body = read_note(a)
    pre, post = split(body)
    rows = list(re.finditer(r"<tr>.*?</tr>", post, re.S))
    if not rows:
        sys.exit("PROCESSED has no table; stop and look at the note")
    out, last, changed = [], 0, 0
    for r in rows[1:]:
        row = r.group()
        m = re.search(r'href="([^"]+)"', row)
        k = old_to_key.get(ledger.normalize_url(html.unescape(m.group(1)))) if m else None
        if not k:
            continue
        led = by_key[k]
        new_url = led.get("url")
        row = row[:m.start(1)] + html.escape(new_url) + row[m.end(1):]
        cells = list(re.finditer(r"(<td[^>]*>)(.*?)(</td>)", row, re.S))
        title = notes.get(k, {}).get("title") or led.get("title") or ""
        if cells:
            c = cells[0]
            inner = NOT_FOUND.sub("", c.group(2))
            t = re.search(r"(</a>.*?</div>\s*<div>)(.*?)(</div>)", inner, re.S)
            if t and title:
                inner = inner[:t.start(2)] + html.escape(NOT_FOUND.sub("", title)) + inner[t.end(2):]
            row = row[:c.start(2)] + inner + row[c.end(2):]
        changed += 1
        print(json.dumps({"key": k, "from": html.unescape(m.group(1)), "to": new_url, "title": title}))
        out.append(post[last:r.start()] + row)
        last = r.end()
    post = "".join(out) + post[last:]
    msg = f"rows {len(rows) - 1}, relinked {changed}"
    if a.dry_run or not changed:
        print(msg + (" (dry run, nothing written)" if a.dry_run and changed else ""))
        return
    backups = Path(a.backup_dir).expanduser()
    backups.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    (backups / f"{stamp}-before.html").write_text(body)
    if read_note(a) != body:
        sys.exit("note changed since it was read; nothing written, run again")
    write_note(a, pre + MARK + post)
    print(f"{msg}; backup {backups / (stamp + '-before.html')}")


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
    for name in ("check", "seen", "clear", "process", "refresh", "reasons", "relink", "reconcile"):
        s = sub.add_parser(name)
        s.add_argument("--vault", required=True)
        if name != "seen":
            s.add_argument("--note", help="note name; default is note: in profile/note-leads.yaml")
            s.add_argument("--html")
        if name == "seen":
            s.add_argument("--company", required=True)
            s.add_argument("--title")
        if name in ("process", "relink"):
            s.add_argument("--keys", required=True)
        if name == "process":
            s.add_argument("--frag")
            s.add_argument("--expired")
        if name == "clear":
            s.add_argument("--frag", required=True)
        if name in ("refresh", "reasons", "relink"):
            s.add_argument("--dry-run", action="store_true")
        if name in ("clear", "process", "refresh", "reasons", "relink"):
            s.add_argument("--out")
            s.add_argument("--backup-dir", default="~/.job-hunt/note-backups")
    a = ap.parse_args()
    if a.cmd in ("clear", "process", "refresh", "reasons", "relink") and a.html and not a.out and not getattr(a, "dry_run", False):
        sys.exit(f"--html needs --out for {a.cmd}")
    {"check": cmd_check, "seen": cmd_seen, "clear": cmd_clear, "process": cmd_process, "refresh": cmd_refresh, "reasons": cmd_reasons, "relink": cmd_relink, "reconcile": cmd_reconcile}[a.cmd](a)


if __name__ == "__main__":
    main()
