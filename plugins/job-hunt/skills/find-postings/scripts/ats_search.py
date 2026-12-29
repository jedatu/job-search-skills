#!/usr/bin/env python3
"""ATS site search helper. The searches themselves are the agent's WebSearch tool.

  ats_search.py translate --vault V
      print the searches as JSON: id, query and allowed_domains. Run every one with WebSearch,
      passing query as the query and allowed_domains as its domain filter (site: in the query
      text is ignored by the tool).
  ats_search.py harvest --vault V --results R [--add] [--dry-run] [--today YYYY-MM-DD]
      R: JSON object {"<id>": ["result url", ...], ...} with one key per search id, an
      empty list for a search that found nothing. Writes one run report line per query to
      postings/runs/. A query missing from R gets a report line with stop_reason error
      ("query not run") and the exit code is 2, so a run cannot skip searches quietly.
      Lists boards in the results that the sweep does not read yet; --add appends them to
      postings/boards.jsonl (source ats_search) so the next sweep reads them.
  ats_search.py harvest --vault V --urls F
      old form: F is a text file of result URLs; lists new boards only, writes nothing.
Exit 0 ok, 1 bad input, 2 queries missing."""
import argparse
import datetime as dt
import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import boards  # noqa: E402
import lib  # noqa: E402
from portals import ats_search  # noqa: E402


def write_runs(vault, lines):
    rp = Path(vault) / "postings" / "runs" / f"{dt.date.today():%Y-%m}.jsonl"
    rp.parent.mkdir(parents=True, exist_ok=True)
    with rp.open("a") as f:
        f.writelines(json.dumps(l, ensure_ascii=False) + "\n" for l in lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["translate", "harvest"])
    ap.add_argument("--vault", required=True)
    ap.add_argument("--results")
    ap.add_argument("--urls")
    ap.add_argument("--add", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--today")
    a = ap.parse_args()
    searches = lib.load_yaml(a.vault, "profile/searches.yaml")
    portals_cfg = lib.load_yaml(a.vault, "profile/portals.yaml")
    if a.cmd == "translate":
        print(json.dumps(ats_search.translate(searches), indent=1))
        return
    if a.urls:  # old form, proposal only
        new = ats_search.harvest(Path(a.urls).read_text().split(), portals_cfg)
        print(json.dumps(new, indent=1) if new else "{}")
        return
    if not a.results:
        sys.exit("harvest needs --results (or --urls)")
    try:
        res = json.loads(Path(a.results).read_text())
    except (OSError, json.JSONDecodeError) as e:
        sys.exit(f"cannot read {a.results}: {e}")
    if not isinstance(res, dict):
        sys.exit("results must be a JSON object of query -> list of URLs")
    planned = [q["id"] for q in ats_search.translate(searches)]
    run_id = uuid.uuid4().hex[:8]
    lines, urls, missing = [], [], []
    for q in planned:
        if q not in res or not isinstance(res[q], list):
            missing.append(q)
            lines.append(lib.report(run_id, "ats_search", q, 0, 0, "error", kept=0, error="query not run"))
            continue
        found = boards.from_urls(res[q])
        urls += res[q]
        lines.append(lib.report(run_id, "ats_search", q, 1, len(res[q]), "no_more_pages", kept=0,
                                boards=sum(len(v) for v in found.values())))
    extra = [q for q in res if q not in planned]
    found = boards.from_urls(urls)
    today = dt.date.fromisoformat(a.today) if a.today else None
    if a.add and not a.dry_run:
        new = boards.add(a.vault, portals_cfg, found, "ats_search", today)
    else:
        excl = boards.excluded(portals_cfg)
        new = {}
        for ats in boards.ATS:
            have = set(boards.sweep_list(a.vault, portals_cfg, ats)) | set(boards.watched(portals_cfg, ats))
            n = sorted(b for b in found[ats] if b not in have and not boards.is_excluded(b, "", excl))
            if n:
                new[ats] = n
    if not a.dry_run:
        write_runs(a.vault, lines)
    n = sum(map(len, new.values()))
    print(f"ats_search: {len(planned) - len(missing)} of {len(planned)} queries run, {len(urls)} result URLs, "
          f"{n} new boards " + ("added to postings/boards.jsonl" if a.add and not a.dry_run else "not yet read by the sweep"))
    for ats, bl in new.items():
        print(f"  {ats}: {', '.join(bl)}")
    if extra:
        print(f"  ignored {len(extra)} result keys that are not translated queries", file=sys.stderr)
    if missing:
        print(f"MISSING {len(missing)} queries were not run:", file=sys.stderr)
        for q in missing:
            print(f"  {q}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
