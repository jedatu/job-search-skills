"""Sweep: every public Greenhouse, Ashby and Lever board, not only the watched ones.

Translation step: the feeds take no query. The boards are the public directory
(references/boards/) plus postings/boards.jsonl, minus watched boards and excluded companies
(boards.sweep_list). Each posting passes the shared filter and then rank-postings' prefilter, so
only postings that could still reach the shortlist leave this portal. Greenhouse is read in two
steps: the light job list first, then the full text and pay only for jobs that pass on title,
location and date. Hosts: boards-api.greenhouse.io, api.lever.co, api.ashbyhq.com. No key.

cfg (profile/portals.yaml portals.sweep): enabled, ats (default all three), exclude_companies,
workers (default 8), relocation: keep (default; the ranking formula, which never drops a move) or
preferred_only (also drop jobs that need a move outside location.preferred_places). One report line per ATS: query sweep:<ats>; stats in ctx["sweep_stats"]."""
import concurrent.futures as cf
import sys
from pathlib import Path

import boards
import lib
import shared_filter
from portals import ats_feeds

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "rank-postings" / "scripts"))
import prefilter  # noqa: E402

FAIL_SHARE = 0.2  # more than this share of boards blocked or erroring marks the line failed


def _gh_list(board):
    d = lib.fetch_json(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs")
    return [lib.posting("greenhouse", j.get("absolute_url"), j.get("company_name") or board, j.get("title"), "-",
                        location=(j.get("location") or {}).get("name"),
                        posted=j.get("first_published") or j.get("updated_at"), gh_id=j.get("id"), board=board)
            for j in d.get("jobs", [])]


def _gh_full(p):
    j = lib.fetch_json(f"https://boards-api.greenhouse.io/v1/boards/{p['board']}/jobs/{p['gh_id']}?pay_transparency=true")
    text = lib.strip_html(j.get("content"))
    salary, lo, hi = ats_feeds.greenhouse_pay(j, text)
    out = {k: v for k, v in p.items() if k not in ("gh_id", "board")}
    out.update({"text": text})
    out.update({k: v for k, v in (("salary", salary), ("pay_min", lo), ("pay_max", hi)) if v})
    return out


def _fetch(ats, board):
    if ats == "greenhouse":
        return _gh_list(board)
    return ats_feeds.FETCHERS[ats](board, {})[0]


def _passes(p, searches, today, rcfg, excl, stats, text_known=True, relocation="keep"):
    if boards.is_excluded("", p.get("company"), excl):
        stats["excluded"] = stats.get("excluded", 0) + 1
        return False
    why = shared_filter.check(p, searches, today)
    if not why:
        q = p if text_known else {**p, "text": ""}
        why, flags = prefilter.check(q, rcfg, relocation)
        if not why and flags and text_known:
            p["prefilter_flags"] = flags
        why = why and "prefilter:" + ":".join(why.split(":")[:2])
    if why:
        stats["dropped"][why] = stats["dropped"].get(why, 0) + 1
        return False
    return True


def run(name, searches, cfg, ctx):
    vault, pcfg, today = ctx["vault"], ctx["portals_cfg"], ctx.get("today")
    rcfg = prefilter.config(vault)
    excl = boards.excluded(pcfg)
    workers = int(cfg.get("workers") or 8)
    reloc = cfg.get("relocation") or "keep"
    if reloc not in ("keep", "preferred_only"):
        raise SystemExit("portals.sweep.relocation must be keep or preferred_only")
    ctx.setdefault("sweep_stats", {})
    for ats in cfg.get("ats") or boards.ATS:
        blist = boards.sweep_list(vault, pcfg, ats)
        st = {"boards": len(blist), "ok": 0, "dead": 0, "blocked": 0, "errors": 0, "jobs": 0, "dropped": {}}
        errs, kept = [], []

        def one(b):
            try:
                return b, _fetch(ats, b), None
            except lib.Blocked as e:
                return b, None, ("blocked", str(e))
            except lib.FetchError as e:
                return b, None, ("dead" if "HTTP 404" in str(e) else "error", str(e))
            except Exception as e:  # noqa: BLE001  a malformed feed must not stop the other boards
                return b, None, ("error", f"{b}: {e!r}")

        with cf.ThreadPoolExecutor(workers) as ex:
            for b, found, err in ex.map(one, blist):
                if err:
                    st["dead" if err[0] == "dead" else "blocked" if err[0] == "blocked" else "errors"] += 1
                    if err[0] != "dead" and len(errs) < 5:
                        errs.append(err[1])
                    continue
                st["ok"] += 1
                st["jobs"] += len(found)
                for p in found:
                    if _passes(p, searches, today, rcfg, excl, st, text_known=(ats != "greenhouse"), relocation=reloc):
                        kept.append(p)
            if ats == "greenhouse" and kept:
                first, kept = kept, []
                for p, full in zip(first, ex.map(lambda p: _safe_full(p), first)):
                    if full is None:
                        st["errors"] += 1
                        continue
                    if _passes(full, searches, today, rcfg, excl, st, relocation=reloc):
                        kept.append(full)
        st["kept"] = len(kept)
        ctx["sweep_stats"][ats] = st
        bad = st["blocked"] + st["errors"]
        stop = "no_more_pages"
        err = None
        if blist and bad > FAIL_SHARE * len(blist):
            stop = "blocked" if st["blocked"] >= st["errors"] else "error"
            err = f"{bad} of {len(blist)} boards failed; first: {'; '.join(errs)}"
        yield f"sweep:{ats}", kept, st["ok"], stop, err


def _safe_full(p):
    try:
        return _gh_full(p)
    except Exception:  # noqa: BLE001  counted as an error by the caller
        return None
