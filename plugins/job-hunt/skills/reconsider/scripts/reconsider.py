#!/usr/bin/env python3
"""reconsider helper. PyYAML required (pip install pyyaml); otherwise standard library.

  reconsider.py list --vault V [--all] [--out snapshot.jsonl]
      Passed postings from the ledger. Default: only those ranked under an older criteria_v, or never
      ranked. --all adds the rest. Prints JSONL: key, company, title, url, found, score, reasons,
      criteria_v, stale, note (path or null), fetch (ok | no_url | blocked_source), company_type.
      --out writes the same lines as the before-snapshot for `report`.
  reconsider.py restore --vault V --input fresh.jsonl --manifest restored.json
      For passed postings with no note: writes postings/inbox/ notes (status passed, blank score and
      criteria_v) from freshly fetched text so rank-postings can score them. Line: {"key", "text",
      "location", "salary", "technologies", "certifications"}. Company, title, URL and source come
      from the ledger. The manifest lists the notes created.
  reconsider.py report --vault V --before snapshot.jsonl
      Before and after score per key. A reopen candidate crossed shortlist_min upward and is not gated.
  reconsider.py reopen --vault V --keys a,b
      After the applicant agrees: clears the ledger decision, sets note status shortlisted and moves
      the note to postings/shortlist/.
  reconsider.py settle --vault V --manifest restored.json
      Deletes notes `restore` created whose posting is still passed (no full-text archive)."""
import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
SK = HERE.parents[1]
sys.path.insert(0, str(SK / "rank-postings" / "scripts"))
sys.path.insert(0, str(SK / "ingest-postings" / "scripts"))
import ledger  # noqa: E402
import ingest_postings as ing  # noqa: E402
import rank_postings as rp  # noqa: E402

BLOCKED = ("linkedin.com", "indeed.com", "myworkdayjobs.com", "myworkday.com")


def fetch_class(url):
    if not (url or "").strip():
        return "no_url"
    host = urlsplit(url.strip()).netloc.lower()
    return "blocked_source" if any(host == b or host.endswith("." + b) for b in BLOCKED) else "ok"


def passed(vault, cfg, show_all):
    notes = rp.find_notes(vault)
    out = []
    for _, _, d in ledger.read_ledger(vault):
        if d.get("decision") != "passed" or d.get("outcome") == "closed":  # a closed posting cannot be reconsidered
            continue
        cv = d.get("criteria_v")
        stale = not isinstance(cv, int) or cv < cfg["_v"]
        if not stale and not show_all:
            continue
        p = notes.get(d["key"])
        out.append({"key": d["key"], "company": d.get("company"), "title": d.get("title"), "url": d.get("url"),
                    "found": d.get("found"), "score": d.get("score"), "reasons": d.get("reasons") or [],
                    "criteria_v": cv, "stale": stale, "note": str(p.relative_to(vault)) if p else None,
                    "fetch": fetch_class(d.get("url")), "company_type": rp.company_type(d.get("company", ""), cfg)})
    return out


def cmd_list(a):
    cfg = rp.config(a.vault)
    rows = passed(Path(a.vault), cfg, a.all)
    for r in rows:
        print(json.dumps(r))
    if a.out:
        Path(a.out).write_text("".join(json.dumps(r) + "\n" for r in rows))
    need = sum(1 for r in rows if not r["note"] and r["fetch"] == "ok")
    skip = sum(1 for r in rows if not r["note"] and r["fetch"] != "ok")
    print(f"passed {len(rows)} (criteria_v {cfg['_v']}); need a fresh fetch {need}; cannot fetch {skip}", file=sys.stderr)


def cmd_restore(a):
    vault = Path(a.vault)
    cfg = rp.config(a.vault)
    by_key = {r["key"]: r for r in passed(vault, cfg, True)}
    made, rejects = [], []
    for n, line in enumerate(Path(a.input).read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            j = json.loads(line)
        except json.JSONDecodeError as e:
            rejects.append(f"line {n}: invalid JSON: {e}")
            continue
        r = by_key.get(j.get("key")) if isinstance(j, dict) else None
        err = None
        if r is None:
            err = "key is not a passed posting in the ledger"
        elif r["note"]:
            err = f"note already exists: {r['note']} (rank it with --keys)"
        elif r["fetch"] != "ok":
            err = f"posting cannot be fetched ({r['fetch']})"
        elif not isinstance(j.get("text"), str) or not j["text"].strip():
            err = "text is required"
        if err:
            rejects.append(f"line {n}: {err}")
            continue
        src = next(d for _, _, d in ledger.read_ledger(vault) if d["key"] == j["key"])
        p = {"source": src.get("source") or "unknown", "url": src["url"], "company": src["company"], "title": src["title"],
             "text": j["text"], "location": j.get("location") or "", "salary": j.get("salary") or "",
             "technologies": j.get("technologies") or [], "certifications": j.get("certifications") or []}
        text = ing.note_text(p, j["key"], src["found"]).replace("status: new\n", "status: passed\n", 1)
        name = f"{src['found']}-{ing.slug(src['company'], 30)}-{ing.slug(src['title'], 40)}-{j['key'][:8]}.md"
        path = vault / "postings" / "inbox" / name
        if path.exists():
            rejects.append(f"line {n}: would overwrite {name}")
            continue
        made.append((j["key"], path, text))
    for key, path, text in made:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    Path(a.manifest).write_text(json.dumps([{"key": k, "path": str(p.relative_to(vault))} for k, p, _ in made]))
    print(f"restored {len(made)}, rejected {len(rejects)}; manifest {a.manifest}")
    for r in rejects:
        print("rejected " + r, file=sys.stderr)
    sys.exit(2 if rejects else 0)


def cmd_report(a):
    vault = Path(a.vault)
    cfg = rp.config(a.vault)
    now = {d["key"]: d for _, _, d in ledger.read_ledger(vault)}
    cand = 0
    for line in Path(a.before).read_text().splitlines():
        if not line.strip():
            continue
        b = json.loads(line)
        n = now.get(b["key"])
        if n is None:
            sys.exit(f"key {b['key']} is no longer in the ledger")
        reranked = n.get("criteria_v") == cfg["_v"] and (b.get("criteria_v") != cfg["_v"] or n.get("score") != b.get("score")
                                                         or n.get("reasons") != b.get("reasons"))
        gated = any(r.startswith("gate:") for r in n.get("reasons") or [])
        before, after = b.get("score"), n.get("score")
        crossed = after is not None and after >= cfg["shortlist_min"] and (before is None or before < cfg["shortlist_min"])
        if not reranked:
            verdict = "not re-scored, or unchanged"
        elif gated:
            verdict = "gated"
        elif crossed:
            verdict = "reopen candidate"
            cand += 1
        elif after is not None and after >= cfg["shortlist_min"]:
            verdict = "already above shortlist when passed"
        else:
            verdict = "stays passed"
        print(json.dumps({"key": b["key"], "company": b["company"], "title": b["title"], "before": before, "after": after,
                          "band_before": None if before is None else rp.band_name(before, cfg),
                          "band_after": None if after is None else rp.band_name(after, cfg),
                          "reasons": n.get("reasons"), "verdict": verdict}))
    print(f"reopen candidates {cand}", file=sys.stderr)


def cmd_reopen(a):
    vault = Path(a.vault)
    notes = rp.find_notes(vault)
    keys = [k for k in a.keys.split(",") if k]
    state = {d["key"]: d for _, _, d in ledger.read_ledger(vault)}
    for k in keys:  # check everything before writing anything
        if k not in state or state[k].get("decision") != "passed":
            sys.exit(f"key {k} is not a passed posting in the ledger")
        if k not in notes:
            sys.exit(f"key {k} has no note; restore it and rank it first")
    for k in keys:
        path = notes[k]
        text, m, fm = rp.read_note(path)
        new = "---\n" + rp.set_fm(m.group(1), {"status": "shortlisted"}) + "\n---\n" + text[m.end():]
        target = vault / "postings" / "shortlist" / path.name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(new)
        if target != path:
            path.unlink()
        ledger.update_line(vault, k, {"decision": None})
    print(f"reopened {len(keys)}")


def cmd_settle(a):
    vault = Path(a.vault)
    state = {d["key"]: d for _, _, d in ledger.read_ledger(vault)}
    notes = rp.find_notes(vault)  # ranking may have moved a restored note to shortlist/
    gone = 0
    for e in json.loads(Path(a.manifest).read_text()):
        p = notes.get(e["key"])
        if p and state.get(e["key"], {}).get("decision") == "passed":
            p.unlink()
            gone += 1
    print(f"deleted {gone} restored notes still passed")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("list", "restore", "report", "reopen", "settle"):
        s = sub.add_parser(name)
        s.add_argument("--vault", required=True)
        if name == "list":
            s.add_argument("--all", action="store_true")
            s.add_argument("--out")
        if name == "restore":
            s.add_argument("--input", required=True)
            s.add_argument("--manifest", required=True)
        if name == "report":
            s.add_argument("--before", required=True)
        if name == "reopen":
            s.add_argument("--keys", required=True)
        if name == "settle":
            s.add_argument("--manifest", required=True)
    a = ap.parse_args()
    {"list": cmd_list, "restore": cmd_restore, "report": cmd_report, "reopen": cmd_reopen, "settle": cmd_settle}[a.cmd](a)


if __name__ == "__main__":
    main()
