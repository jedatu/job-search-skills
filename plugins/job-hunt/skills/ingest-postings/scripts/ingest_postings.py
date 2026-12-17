#!/usr/bin/env python3
"""ingest-postings: the only writer of postings. Standard library only.

  ingest_postings.py --vault V --input postings.jsonl [--today YYYY-MM-DD] [--dry-run] [--rejects FILE] [--refresh-text]

For each line: validate against references/posting.schema.json, build the key, skip anything already
in the ledger or earlier in this batch, write postings/inbox/<note>.md and one ledger line.
Notes are written first, ledger lines last, so a failed run never records a posting it has no note for.
--refresh-text: a line that is already in the ledger replaces the body of its existing note (inbox or
shortlist) with the new text, and fills a blank location or salary. Frontmatter, ledger and decisions are
untouched. Use it when a posting was first saved from a summary and its real page has since been read, then
re-rank the printed keys. Without the flag duplicates write nothing.
Exit 0 all valid; 2 some lines invalid (valid ones still ingested); 1 hard failure."""
import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger  # noqa: E402
import graph_tags  # noqa: E402

SCHEMA = json.loads((Path(__file__).resolve().parent.parent / "references" / "posting.schema.json").read_text())
TYPES = {"string": str, "number": (int, float), "array": list}


def validate(obj, schema=SCHEMA):
    """Checks the schema subset it uses: required, type, minLength, pattern, array items."""
    errs = []
    if not isinstance(obj, dict):
        return ["line is not a JSON object"]
    failed = set()
    for f in schema["required"]:
        if f == "url" and obj.get("source") == "paste" and not (obj.get("url") or "").strip():
            continue  # a pasted posting may have no URL; its key then comes from its text
        v = obj.get(f)
        if not isinstance(v, str) or not v.strip():
            errs.append(f"missing or empty {f}")
            failed.add(f)
    for f, spec in schema["properties"].items():
        if f in failed or f not in obj or obj[f] is None or (f == "url" and obj[f] == "" and obj.get("source") == "paste"):
            continue
        v = obj[f]
        t = spec["type"] if isinstance(spec["type"], list) else [spec["type"]]
        if isinstance(v, bool) or not any(isinstance(v, TYPES[x]) for x in t):
            errs.append(f"{f} must be {'/'.join(t)}")
            continue
        if "pattern" in spec and isinstance(v, str) and not re.match(spec["pattern"], v.strip()):
            errs.append(f"{f} does not match {spec['pattern']}")
        if spec.get("items") and isinstance(v, list) and not all(isinstance(i, str) for i in v):
            errs.append(f"{f} items must be strings")
    return errs


def slug(s, n):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:n].strip("-")


def q(s):
    return json.dumps(s, ensure_ascii=False)  # JSON strings are valid YAML


def posted_date(s):
    """The employer's posting date as YYYY-MM-DD, or "" when unknown. Takes ISO text or epoch s/ms."""
    if s in (None, ""):
        return ""
    s = str(s).strip()
    try:
        if s.isdigit():
            n = int(s)
            return dt.datetime.fromtimestamp(n / 1000 if n > 1e11 else n, dt.timezone.utc).date().isoformat()
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return ""


def note_text(p, key, found):
    ql = lambda xs: "[" + ", ".join(q(x) for x in xs) + "]"
    head = [
        "---",
        f"key: {key}",
        f"source: {q(p['source'].strip())}",
        f"url: {q((p.get('url') or '').strip())}",
        f"company: {q(p['company'].strip())}",
        f"title: {q(p['title'].strip())}",
        f"location: {q((p.get('location') or '').strip())}",
        f'salary: {q((p.get("salary") or "").strip())}',
        f"found: {found}",
        f"posted: {posted_date(p.get('posted'))}",
        "status: new",
        "score:",
        "reasons: []",
        "stretch: false",
        f"technologies: {ql(p.get('technologies') or [])}",
        f"certifications: {ql(p.get('certifications') or [])}",
        "criteria_v:",
        'summary: ""',
        "---",
    ]
    return "\n".join(head) + "\n" + p["text"].strip() + "\n"


def find_note(vault, key):
    for folder in ("inbox", "shortlist"):
        for path in (vault / "postings" / folder).glob(f"*-{key[:8]}.md"):
            if re.search(rf"^key: {key}$", path.read_text(), re.M):
                return path
    return None


def refresh_note(path, p):
    """Swap the body for p['text']; fill blank location or salary. Returns True when the file changed."""
    old = path.read_text()
    m = re.match(r"(---\n.*?\n---\n)", old, re.S)
    if not m:
        sys.exit(f"note has no frontmatter, refusing to refresh: {path}")
    head = m.group(1)
    for f in ("location", "salary"):
        v = (p.get(f) or "").strip()
        if v:
            head = re.sub(rf'^{f}: ""$', f"{f}: {q(v)}", head, count=1, flags=re.M)
    new = head + p["text"].strip() + "\n"
    if new == old:
        return False
    path.write_text(new)
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vault", required=True)
    ap.add_argument("--input", required=True)
    ap.add_argument("--today", default=dt.date.today().isoformat())
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--rejects")
    ap.add_argument("--refresh-text", action="store_true")
    a = ap.parse_args()
    vault, inp = Path(a.vault), Path(a.input)
    if not (vault / "profile").is_dir():
        sys.exit(f"not a vault (no profile/): {vault}")
    if not inp.is_file():
        sys.exit(f"input file missing: {inp}")
    try:
        dt.date.fromisoformat(a.today)
    except ValueError:
        sys.exit(f"--today must be YYYY-MM-DD: {a.today}")

    seen_keys, seen_urls = set(), set()
    for _, _, d in ledger.read_ledger(vault):
        seen_keys.add(d.get("key"))
        if d.get("url"):
            seen_urls.add(ledger.normalize_url(d["url"]))

    seen_by_url = {}
    for _, _, d in ledger.read_ledger(vault):
        if d.get("url"):
            seen_by_url[ledger.normalize_url(d["url"])] = d["key"]
    verticals = graph_tags.load_verticals(vault)
    inbox = vault / "postings" / "inbox"
    new, dups, bad, notes = [], 0, [], []
    refresh = []
    for n, line in enumerate(inp.read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            p = json.loads(line)
        except json.JSONDecodeError as e:
            bad.append({"line": n, "errors": [f"not JSON: {e}"]})
            continue
        errs = validate(p)
        if errs:
            bad.append({"line": n, "errors": errs, "url": p.get("url") if isinstance(p, dict) else None})
            continue
        url = (p.get("url") or "").strip()
        key = ledger.make_key(p["company"], p["title"], url, p["text"])
        nurl = ledger.normalize_url(url) if url else None
        if key in seen_keys or (nurl and nurl in seen_urls):
            dups += 1
            if a.refresh_text:
                refresh.append((key if key in seen_keys else seen_by_url.get(nurl, key), p))
            continue
        seen_keys.add(key)
        if nurl:
            seen_urls.add(nurl)
        name = f"{a.today}-{slug(p['company'], 30)}-{slug(p['title'], 40)}-{key[:8]}.md"
        notes.append((inbox / name, graph_tags.retag(note_text(p, key, a.today), verticals)))
        new.append({"key": key, "url": url, "company": p["company"].strip(),
                    "title": p["title"].strip(), "source": p["source"].strip(), "found": a.today,
                    "score": None, "reasons": [], "decision": None, "outcome": None, "criteria_v": None})

    if not a.dry_run:
        inbox.mkdir(parents=True, exist_ok=True)
        for path, text in notes:
            if path.exists():
                sys.exit(f"inbox note already exists, refusing to overwrite: {path}")
        for path, text in notes:
            path.write_text(text)
        if new:
            ledger.append_lines(vault, a.today[:7], new)
    refreshed, missing = [], []
    for key, p in refresh:
        path = find_note(vault, key)
        if path is None:
            missing.append(key)
        elif a.dry_run:
            refreshed.append(key)
        elif refresh_note(path, p):
            refreshed.append(key)
    if bad and a.rejects:
        Path(a.rejects).write_text("".join(json.dumps(b) + "\n" for b in bad))
    tag = " (dry run, nothing written)" if a.dry_run else ""
    print(f"ingest-postings{tag}: new {len(new)}, duplicate {dups}, invalid {len(bad)}")
    if a.refresh_text:
        print(f"  text refreshed {len(refreshed)}, no note found {len(missing)}")
        for k in refreshed:
            print(f"  refreshed {k}")
        for k in missing:
            print(f"  no note for {k}", file=sys.stderr)
    for b in bad:
        print(f"  invalid line {b['line']}: {'; '.join(b['errors'])}", file=sys.stderr)
    sys.exit(2 if bad else 0)


if __name__ == "__main__":
    main()
