#!/usr/bin/env python3
"""Cheap pass before full ranking, built from rank_postings.py's own rules and the vault profile, so
the two cannot drift. A posting is dropped only when the ranking would certainly keep it off the
shortlist. When the data to judge is missing (no pay band, unknown location), the posting is kept.

Drops, in order (reason codes match the ranking's):
  gate:non_us, gate:title_dropped, gate:keyword  the ranking's own gates (auto_read)
  excl:pay                                       posted band top under pay.floor
  excl:core:<tech>                               the title names a technology as the job's main work, and
                                                 skills.yaml rates it none, or some for a platform
  skills:core_some:<tech>                        the title names a language rated some: capped at core_some_cap,
                                                 which is under shortlist_min
  ceiling                                        even perfect judgment scores (100 on every dimension) plus the
                                                 location, pay and company adjustments stay under shortlist_min
A title that also names a technology rated strong is never dropped for its technology: the posting
accepts several, as in "Java or Kotlin". A technology that is part of the company's name is the
company's product, not the job's stack, and is ignored.

  prefilter.py audit --vault V    replays the filter on every ranked posting note in the inbox, the
                                  shortlist and application packets; prints what it would have dropped
                                  that scored at or above shortlist_min or that the applicant picked or applied to.
Library use: cfg = rank_postings.config(vault); check(posting, cfg) -> (reason or None, flags)."""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rank_postings as rp  # noqa: E402
import skill_levels  # noqa: E402

config = rp.config


def _title_terms(cfg):
    """[(regex, record)] for every skill name and alias, built once per config."""
    if "_title_terms" not in cfg:
        out = []
        for key, rec in cfg["_levels"].items():
            if len(key) < 2:
                continue  # one letter ("c") is too ambiguous in a title
            if len(key) <= 3 and key == rec["name"].lower():
                rx = re.compile(r"(?<![A-Za-z0-9.#+])" + re.escape(rec["name"]) + r"(?![A-Za-z0-9#+])")  # Go, iOS: case kept
            elif len(key) <= 3:
                continue  # short aliases such as ts, js, k8s are left to the full ranking
            else:
                rx = re.compile(r"(?<![A-Za-z0-9.#+])" + re.escape(key) + r"(?![A-Za-z0-9#+])", re.I)
            out.append((rx, rec))
        cfg["_title_terms"] = out
    return cfg["_title_terms"]


def title_tech(title, cfg):
    """Skill records the title names, longest match first, without one name inside another."""
    found, spans = [], []
    hits = []
    for rx, rec in _title_terms(cfg):
        for m in rx.finditer(title or ""):
            hits.append((m.start(), m.end(), rec))
    for s, e, rec in sorted(hits, key=lambda h: h[0] - h[1]):
        if any(s < e2 and s2 < e for s2, e2 in spans):
            continue
        spans.append((s, e))
        if rec not in found:
            found.append(rec)
    return found


def check(p, cfg, relocation="keep"):
    """p: a find-postings line (title, company, location, salary, text). Returns (reason or None, flags).
    relocation="preferred_only" also drops loc:relocation (a move outside location.preferred_places).
    That is a volume switch, not a ranking rule: the ranking only lowers such a score."""
    fm = {"title": p.get("title") or "", "company": p.get("company") or "", "location": p.get("location") or "",
          "salary": p.get("salary") or ""}
    auto = rp.auto_read(fm, p.get("text") or "", cfg)
    flags = []
    if auto["gates"]:
        return auto["gates"][0], flags
    adj, codes = rp.adjustments(auto, {}, cfg)
    if "excl:pay" in codes:
        return "excl:pay", flags
    if relocation == "preferred_only" and "loc:relocation" in codes:
        return "loc:relocation", flags
    if not auto["band"]:
        flags.append("pay:unknown")
    if auto["country"] == "unknown" or auto["work_mode"] == "unknown":
        flags.append("loc:unverified")
    cap = False
    company = fm["company"].lower()
    recs = [r for r in title_tech(fm["title"], cfg) if r["name"].lower() not in company]  # "Grafana Ops" at Grafana Labs is a product
    if recs and not any(r["level"] == "strong" for r in recs):
        names = [r["name"] for r in recs]
        tcodes, cap, _ = skill_levels.assess(names, [], names, cfg["_levels"])
        excl = [c for c in tcodes if c.startswith("excl:")]
        if excl:
            return excl[0], flags
    ceiling = max(0, min(100, round(100 + adj)))
    if cap:
        ceiling = min(ceiling, cfg["skills"]["core_some_cap"])
        if ceiling < cfg["shortlist_min"]:
            return [c for c in tcodes if c.startswith("skills:core_some:")][0], flags
    if ceiling < cfg["shortlist_min"]:
        return "ceiling", flags
    return None, flags


def apply(postings, cfg):
    kept, dropped = [], {}
    for p in postings:
        why, flags = check(p, cfg)
        if why:
            k = ":".join(why.split(":")[:2])
            dropped[k] = dropped.get(k, 0) + 1
        else:
            if flags:
                p = {**p, "prefilter_flags": flags}
            kept.append(p)
    return kept, dropped


def cmd_audit(a):
    cfg = config(a.vault)
    v = Path(a.vault)
    ledger = {}
    for f in sorted((v / "postings" / "ledger").glob("*.jsonl")):
        for line in f.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                ledger[r["key"]] = r
    notes = [p for sub in ("inbox", "shortlist") for p in sorted((v / "postings" / sub).glob("*.md"))]
    notes += sorted(v.glob("applications/*/*/posting.md"))
    seen, total, dropped, bad = set(), 0, {}, []
    for path in notes:
        text = path.read_text()
        m = re.match(r"---\n(.*?)\n---\n", text, re.S)
        if not m:
            continue
        _, _, fm = rp.read_note(path)
        key = fm.get("key")
        if not key or key in seen:
            continue
        seen.add(key)
        total += 1
        p = {"title": fm.get("title"), "company": fm.get("company"), "location": fm.get("location"),
             "salary": fm.get("salary"), "text": text[m.end():]}
        why, _ = check(p, cfg)
        if not why:
            continue
        dropped[why] = dropped.get(why, 0) + 1
        led = ledger.get(key, {})
        score = led.get("score") if led.get("score") is not None else (int(fm["score"]) if str(fm.get("score", "")).isdigit() else None)
        decision = led.get("decision") or fm.get("status")
        if (score is not None and score >= cfg["shortlist_min"]) or decision in ("picked", "applied") or "applications" in path.parts:
            bad.append((score, decision, fm.get("company"), fm.get("title"), why))
    print(f"audit: {total} posting notes replayed, {sum(dropped.values())} would be dropped")
    for k, n in sorted(dropped.items(), key=lambda x: -x[1]):
        print(f"  {n:>4}  {k}")
    print(f"would-drop with score >= {cfg['shortlist_min']} or picked/applied: {len(bad)}")
    for s, d, c, t, w in sorted(bad, key=lambda b: -(b[0] or 0)):
        print(f"  {s if s is not None else '--':>3}  {d or '-':<11} {c} | {t}  [{w}]")
    sys.exit(1 if bad and a.strict else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["audit"])
    ap.add_argument("--vault", required=True)
    ap.add_argument("--strict", action="store_true", help="exit 1 when a picked or well-scored posting would be dropped")
    a = ap.parse_args()
    cmd_audit(a)


if __name__ == "__main__":
    main()
