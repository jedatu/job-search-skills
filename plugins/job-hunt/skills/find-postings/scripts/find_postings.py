#!/usr/bin/env python3
"""Run enabled code portals, apply the shared filter, write postings JSONL and run reports.

  find_postings.py --vault VAULT --out postings.jsonl [--portal NAME ...] [--dry-run]

Reads VAULT/profile/searches.yaml and portals.yaml. Appends one report line per query to
VAULT/postings/runs/YYYY-MM.jsonl (skipped with --dry-run). Writes kept postings, one JSON
line each, to --out for ingest-postings. It never writes into postings/inbox or the ledger.
Exit 0 all portals ran; 2 a portal was blocked or errored; 1 bad input."""
import argparse
import datetime as dt
import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import employer  # noqa: E402
import lib  # noqa: E402
import shared_filter  # noqa: E402
from portals import ats_feeds, jsearch, jobspipe, sweep  # noqa: E402

CODE_PORTALS = {
    "greenhouse": ats_feeds, "lever": ats_feeds, "ashby": ats_feeds,
    "jsearch": jsearch, "jobspipe": jobspipe, "sweep": sweep,
}


def enabled(portals_cfg, only):
    ps = portals_cfg.get("portals") or {}
    names = []
    for n, c in ps.items():
        if n in CODE_PORTALS and (c or {}).get("enabled"):
            names.append(n)
    agg = ps.get("aggregator") or {}
    if agg.get("enabled"):
        prov = agg.get("provider")
        if prov not in ("jsearch", "jobspipe"):
            sys.exit("portals.aggregator.provider must be jsearch or jobspipe")
        names.append(prov)
    if only:
        bad = [o for o in only if o not in CODE_PORTALS]
        if bad:
            sys.exit(f"unknown or non-code portal: {bad}")
        names = [n for n in names if n in only]
    return names


def portal_cfg(portals_cfg, name):
    ps = portals_cfg.get("portals") or {}
    if name in ("jsearch", "jobspipe"):
        return {**(ps.get("aggregator") or {}), **(ps.get(name) or {})}
    return ps.get(name) or {}


PRIOR_DAYS = 14


def prior_postings(vault, today):
    """Inbox and shortlist notes found in the last PRIOR_DAYS days, for the duplicate check."""
    import re
    out = []
    since = (today or dt.date.today()) - dt.timedelta(days=PRIOR_DAYS)
    for sub in ("inbox", "shortlist"):
        for p in sorted((Path(vault) / "postings" / sub).glob("*.md")):
            t = p.read_text()
            m = re.match(r"---\n(.*?)\n---\n", t, re.S)
            if not m:
                continue
            fm = {}
            for line in m.group(1).splitlines():
                k, _, v = line.partition(":")
                v = v.strip()
                try:
                    fm[k] = json.loads(v) if v[:1] == '"' else v
                except json.JSONDecodeError:
                    fm[k] = v
            d = lib.parse_date(fm.get("found"))
            if d and d >= since:
                out.append({"company": fm.get("company"), "title": fm.get("title"), "url": fm.get("url"),
                            "location": fm.get("location"), "salary": fm.get("salary"), "text": t[m.end():]})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--vault", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--portal", action="append")
    ap.add_argument("--today", help="YYYY-MM-DD, for tests; default today")
    ap.add_argument("--dry-run", action="store_true", help="do not write run reports")
    ap.add_argument("--max-age-days", type=int, help="one-off backfill: use this posting age limit instead of searches.yaml max_age_days")
    a = ap.parse_args()

    searches = lib.load_yaml(a.vault, "profile/searches.yaml")
    if a.max_age_days:
        searches["max_age_days"] = a.max_age_days
    portals_cfg = lib.load_yaml(a.vault, "profile/portals.yaml")
    names = enabled(portals_cfg, a.portal)
    if not names:
        sys.exit("no code portal is enabled in profile/portals.yaml")

    today = dt.date.fromisoformat(a.today) if a.today else None
    run_id = uuid.uuid4().hex[:8]
    ctx, lines, kept_all, failed = {"vault": a.vault, "portals_cfg": portals_cfg, "today": today}, [], [], 0
    for n in names:
        for q, found, pages, stop, err in CODE_PORTALS[n].run(n, searches, portal_cfg(portals_cfg, n), ctx):
            kept, dropped = shared_filter.apply(found, searches, today)
            kept_all += kept
            extra = {"kept": len(kept), "dropped": dropped}
            if n == "sweep":  # the portal filtered already; report its own counts
                st = ctx["sweep_stats"][q.split(":", 1)[1]]
                extra = {"kept": len(kept), "dropped": st["dropped"],
                         **{k: st[k] for k in ("boards", "ok", "dead", "blocked", "errors", "jobs")},
                         **({"excluded": st["excluded"]} if st.get("excluded") else {})}
            if err:
                extra["error"] = err
                failed += 1
            lines.append(lib.report(run_id, n, q, pages, len(found), stop, **extra))
    if "credits_remaining" in ctx:
        for l in lines:
            l["credits_remaining"] = ctx["credits_remaining"].get(l["portal"])

    before = len(kept_all)
    kept_all, dup = employer.collapse(kept_all, prior_postings(a.vault, today))
    lines.append(lib.report(run_id, "dedupe", "same job, recruiter reposts, relists", 1, before, "no_more_pages",
                            kept=len(kept_all), **dup))
    Path(a.out).write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in kept_all))
    if not a.dry_run:
        rp = Path(a.vault) / "postings" / "runs" / f"{dt.date.today():%Y-%m}.jsonl"
        rp.parent.mkdir(parents=True, exist_ok=True)
        with rp.open("a") as f:
            f.writelines(json.dumps(l, ensure_ascii=False) + "\n" for l in lines)
    by = {}
    for l in lines:
        by.setdefault(l["portal"], [0, 0])
        by[l["portal"]][0] += l["results"]
        by[l["portal"]][1] += l["kept"]
    print(f"run {run_id}: {len(lines)} queries, {len(kept_all)} postings kept -> {a.out}")
    for p, (r, k) in by.items():
        if p != "dedupe":
            print(f"  {p}: {r} found, {k} kept")
    print(f"  dedupe: {dup['collapsed']} near-identical roles folded into one, {dup['reposts']} recruiter reposts and {dup.get('relists', 0)} relists dropped")
    for l in lines:
        if l["stop_reason"] in ("blocked", "error"):
            print(f"  FAILED {l['portal']} {l['query']}: {l['stop_reason']} {l.get('error','')}", file=sys.stderr)
    sys.exit(2 if failed else 0)


if __name__ == "__main__":
    main()
