#!/usr/bin/env python3
"""review-outcomes helper. PyYAML required (pip install pyyaml); otherwise standard library.

  review_outcomes.py evidence --vault V [--today YYYY-MM-DD] [--json FILE]
      Counts only. Reads postings/ledger, postings/runs, applications/ and profile/criteria.yaml.
      Writes nothing unless --json is given.
  review_outcomes.py bump --vault V [--dry-run]
      Raises criteria_v in profile/criteria.yaml by 1 (text edit, comments kept). Run only after the
      applicant approved at least one change. Then rank-postings --stale re-scores older postings.
  review_outcomes.py check --vault V --review reviews/YYYY-MM-DD.md
      Validates a saved review file against the format in references/review-format.md.
Exit 0 ok, 1 failure."""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "ingest-postings" / "scripts"))
sys.path.insert(0, str(HERE.parents[1] / "rank-postings" / "scripts"))
sys.path.insert(0, str(HERE.parents[1] / "mail-check" / "scripts"))
import ledger  # noqa: E402
import rank_postings  # noqa: E402
from mail_check import split_note, fm_get  # noqa: E402

BANDS = [("75-100", 75, 101), ("60-74", 60, 75), ("40-59", 40, 60), ("0-39", 0, 40)]
ADVANCED = ("screen", "interview", "offer")
MIN_N = 5  # a group smaller than this is shown but never used as evidence for a change
EM_TITLE = re.compile(r"\b(manager|director|head of|vp|vice president)\b", re.I)


def declined(r):
    """The applicant passed on it. A posting that closed (decision passed, outcome closed) is not a decline."""
    return r.get("decision") == "passed" and r.get("outcome") != "closed"


def band_of(score):
    if not isinstance(score, (int, float)):
        return "unscored"
    for name, lo, hi in BANDS:
        if lo <= score < hi:
            return name
    return "unscored"


def track_of(title):
    return "em" if EM_TITLE.search(title or "") else "ic"


def rate(n, d):
    return round(n / d, 3) if d else None


def group_outcomes(rows, keyfn):
    g = defaultdict(lambda: {"postings": 0, "picked": 0, "responded": 0, "advanced": 0, "offers": 0})
    for r in rows:
        e = g[keyfn(r)]
        e["postings"] += 1
        if r.get("decision") == "picked":
            e["picked"] += 1
            if r.get("outcome"):
                e["responded"] += 1
            if r.get("outcome") in ADVANCED:
                e["advanced"] += 1
            if r.get("outcome") == "offer":
                e["offers"] += 1
    out = []
    for k, e in sorted(g.items(), key=lambda kv: str(kv[0])):
        e = dict(e, name=k, response_rate=rate(e["responded"], e["picked"]), advance_rate=rate(e["advanced"], e["picked"]),
                 enough_data=e["picked"] >= MIN_N)
        out.append(e)
    return out


def load_runs(vault):
    totals = defaultdict(lambda: {"queries": 0, "results": 0, "kept": 0})
    for f in sorted((Path(vault) / "postings" / "runs").glob("*.jsonl")):
        for line in f.read_text().splitlines():
            if line.strip():
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    sys.exit(f"corrupt run line in {f}")
                t = totals[r.get("portal", "?")]
                t["queries"] += 1
                t["results"] += int(r.get("results") or 0)
                t["kept"] += int(r.get("kept") or 0)
    return totals


def evidence(vault, today):
    vault = Path(vault)
    if not (vault / "profile" / "criteria.yaml").is_file():
        sys.exit(f"missing file: {vault / 'profile' / 'criteria.yaml'}")
    if not ledger.ledger_dir(vault).is_dir():
        sys.exit(f"missing vault folder: {ledger.ledger_dir(vault)}")
    cfg = rank_postings.config(vault)
    cutoff = cfg["shortlist_min"]
    rows = [r for _, _, r in ledger.read_ledger(vault)]
    scored = [r for r in rows if isinstance(r.get("score"), (int, float))]
    n_scored = len(scored)

    # 1. Reason codes: how many scored postings each code touches, and what happened to them.
    codes = Counter()
    by_code = defaultdict(list)
    for r in scored:
        for c in set(r.get("reasons") or []):
            codes[c] += 1
            by_code[c].append(r)
    reason_rows = []
    for c, n in codes.most_common():
        rs = by_code[c]
        reason_rows.append({"code": c, "postings": n, "share": rate(n, n_scored),
                            "picked": sum(1 for r in rs if r.get("decision") == "picked"),
                            "passed": sum(1 for r in rs if declined(r)),
                            "below_cutoff": sum(1 for r in rs if r["score"] < cutoff)})
    gated = [r for r in rows if any(c.startswith("gate:") for c in (r.get("reasons") or []))]
    gate_counts = Counter(c for r in gated for c in set(r.get("reasons") or []) if c.startswith("gate:"))

    # 2. Calibration: picks and passes against the shortlist cutoff.
    picked = [r for r in scored if r.get("decision") == "picked"]
    passed = [r for r in scored if declined(r)]
    high = [r for r in scored if r["score"] >= cutoff]
    low_picks = sorted((r for r in picked if r["score"] < cutoff), key=lambda r: r["score"])
    high_passes = sorted((r for r in passed if r["score"] >= cutoff), key=lambda r: -r["score"])
    brief = lambda r: {"key": r["key"], "company": r.get("company"), "title": r.get("title"), "score": r["score"],
                       "reasons": r.get("reasons") or [], "outcome": r.get("outcome")}
    calibration = {
        "cutoff": cutoff,
        "picks_scored": len(picked),
        "picks_at_or_above_cutoff": len(picked) - len(low_picks),
        "share_of_picks_above_cutoff": rate(len(picked) - len(low_picks), len(picked)),
        "high_scores": len(high),
        "high_scores_picked": sum(1 for r in high if r.get("decision") == "picked"),
        "share_of_high_scores_picked": rate(sum(1 for r in high if r.get("decision") == "picked"), len(high)),
        "low_picks": [brief(r) for r in low_picks[:15]],
        "high_passes": [brief(r) for r in high_passes[:15]],
    }
    bands = []
    for name, lo, hi in BANDS:
        rs = [r for r in scored if lo <= r["score"] < hi]
        bands.append({"band": name, "postings": len(rs), "picked": sum(1 for r in rs if r.get("decision") == "picked"),
                      "passed": sum(1 for r in rs if declined(r)),
                      "undecided": sum(1 for r in rs if not r.get("decision"))})

    # 3. Outcomes by band, track, source and company type.
    ctype = lambda r: cfg["_companies"].get(rank_postings.norm_company(r.get("company") or ""), "unclassified")
    outcomes = {
        "by_band": group_outcomes(rows, lambda r: band_of(r.get("score"))),
        "by_track": group_outcomes(rows, lambda r: track_of(r.get("title"))),
        "by_source": group_outcomes(rows, lambda r: r.get("source") or "unknown"),
        "by_company_type": group_outcomes(rows, ctype),
        "by_criteria_v": group_outcomes(rows, lambda r: r.get("criteria_v")),
    }

    # 4. Portal value: finds, picks and outcomes per source, beside run totals.
    runs = load_runs(vault)
    portals = []
    for e in outcomes["by_source"]:
        run = runs.get(e["name"], {})
        portals.append({"source": e["name"], "ledger_postings": e["postings"], "picked": e["picked"], "advanced": e["advanced"],
                        "run_queries": run.get("queries", 0), "run_results": run.get("results", 0), "run_kept": run.get("kept", 0)})
    unmatched_runs = sorted(set(runs) - {e["name"] for e in outcomes["by_source"]})

    return {
        "today": today.isoformat(), "criteria_v": cfg["_v"], "min_group_size": MIN_N,
        "counts": {"ledger_lines": len(rows), "scored": n_scored, "unscored": len(rows) - n_scored, "picked": sum(1 for r in rows if r.get("decision") == "picked"),
                   "passed": sum(1 for r in rows if declined(r)),
                   "closed": sum(1 for r in rows if r.get("outcome") == "closed"), "with_outcome": sum(1 for r in rows if r.get("outcome")),
                   "stale_criteria_v": sum(1 for r in scored if r.get("criteria_v") != cfg["_v"])},
        "gates": [{"code": c, "postings": n, "share_of_ledger": rate(n, len(rows))} for c, n in gate_counts.most_common()],
        "reasons": reason_rows, "calibration": calibration, "bands": bands, "outcomes": outcomes,
        "portals": portals, "runs_without_ledger_postings": unmatched_runs,
        "company_bonus": {"non_tech_bonus": cfg["company"]["non_tech_bonus"]},
    }


def print_summary(ev):
    c, cal = ev["counts"], ev["calibration"]
    print(f"criteria_v {ev['criteria_v']}; ledger {c['ledger_lines']} lines, {c['scored']} scored, {c['picked']} picked, {c['passed']} passed, {c['closed']} closed, "
          f"{c['with_outcome']} with an outcome, {c['stale_criteria_v']} scored under an older criteria_v")
    print(f"cutoff {cal['cutoff']}: picks above cutoff {cal['picks_at_or_above_cutoff']}/{cal['picks_scored']} ({cal['share_of_picks_above_cutoff']}); "
          f"high scores picked {cal['high_scores_picked']}/{cal['high_scores']} ({cal['share_of_high_scores_picked']})")
    print("top reason codes: " + (", ".join(f"{r['code']} {r['postings']}" for r in ev["reasons"][:8]) or "none"))
    small = [f"{k}:{e['name']}" for k, g in ev["outcomes"].items() for e in g if e["picked"] and not e["enough_data"]]
    if small:
        print(f"groups under {ev['min_group_size']} picks (not evidence): {', '.join(small)}")


def cmd_evidence(a):
    today = date.fromisoformat(a.today) if a.today else date.today()
    ev = evidence(a.vault, today)
    if a.json:
        Path(a.json).write_text(json.dumps(ev, indent=1))
    print_summary(ev)


V_RE = re.compile(r"^(criteria_v:\s*)(\d+)(.*)$", re.M)


def cmd_bump(a):
    p = Path(a.vault) / "profile" / "criteria.yaml"
    if not p.is_file():
        sys.exit(f"missing file: {p}")
    text = p.read_text()
    if len(V_RE.findall(text)) != 1:
        sys.exit(f"{p} must have exactly one top-level 'criteria_v: <int>' line")
    old = int(V_RE.search(text).group(2))
    if not a.dry_run:
        p.write_text(V_RE.sub(lambda m: f"{m.group(1)}{old + 1}{m.group(3)}", text, count=1))
    print(f"criteria_v {old} -> {old + 1}{' (dry run)' if a.dry_run else ''}")


def cmd_check(a):
    vault = Path(a.vault)
    f = Path(a.review)
    f = f if f.is_absolute() else vault / f
    if not f.is_file():
        sys.exit(f"missing file: {f}")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}\.md", f.name):
        sys.exit(f"review file must be named YYYY-MM-DD.md: {f.name}")
    try:
        fm, body = split_note(f.read_text())
    except ValueError:
        sys.exit(f"{f}: no frontmatter")
    problems = []
    before, after = fm_get(fm, "criteria_v_before"), fm_get(fm, "criteria_v_after")
    if not before.isdigit() or not after.isdigit():
        problems.append("frontmatter needs integer criteria_v_before and criteria_v_after")
    props = re.findall(r"^### (P\d+)\b.*?$(.*?)(?=^### P\d+\b|\Z)", body, re.M | re.S)
    states = []
    for pid, chunk in props:
        m = re.search(r"^Decision:\s*(approved|rejected|pending)\s*$", chunk, re.M)
        if not m:
            problems.append(f"{pid}: needs a line 'Decision: approved|rejected|pending'")
            continue
        states.append(m.group(1))
        for label in ("Change:", "Evidence:", "Risk:"):
            if label not in chunk:
                problems.append(f"{pid}: missing '{label}'")
        if m.group(1) == "approved" and not re.search(r"^Approved by .+ on \d{4}-\d{2}-\d{2}", chunk, re.M):
            problems.append(f"{pid}: approved without an 'Approved by <name> on <date>' line")
    if before.isdigit() and after.isdigit():
        n_ok = states.count("approved")
        if n_ok and int(after) != int(before) + 1:
            problems.append("approved changes need criteria_v_after = criteria_v_before + 1")
        if not n_ok and int(after) != int(before):
            problems.append("no approved change: criteria_v_after must equal criteria_v_before")
        cur = re.search(r"^criteria_v:\s*(\d+)", (vault / "profile" / "criteria.yaml").read_text(), re.M) if (vault / "profile" / "criteria.yaml").is_file() else None
        if not cur:
            problems.append("profile/criteria.yaml has no criteria_v")
        elif int(cur.group(1)) != int(after) and "pending" not in states:
            problems.append(f"profile/criteria.yaml criteria_v is {cur.group(1)}, review says {after}")
    if problems:
        print("\n".join(problems), file=sys.stderr)
        sys.exit(1)
    print(f"{f.name}: ok, {len(props)} proposals ({states.count('approved')} approved, {states.count('rejected')} rejected, {states.count('pending')} pending)")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("evidence")
    e.add_argument("--vault", required=True)
    e.add_argument("--today")
    e.add_argument("--json")
    b = sub.add_parser("bump")
    b.add_argument("--vault", required=True)
    b.add_argument("--dry-run", action="store_true")
    c = sub.add_parser("check")
    c.add_argument("--vault", required=True)
    c.add_argument("--review", required=True)
    a = ap.parse_args()
    {"evidence": cmd_evidence, "bump": cmd_bump, "check": cmd_check}[a.cmd](a)


if __name__ == "__main__":
    main()
