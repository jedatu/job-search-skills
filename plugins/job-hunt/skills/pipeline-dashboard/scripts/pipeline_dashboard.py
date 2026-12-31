#!/usr/bin/env python3
"""Pipeline dashboard builder. Reads a vault, writes one self-contained HTML file. Standard library, plus
PyYAML to read profile/skills.yaml through rank-postings' skill_levels.py.

  pipeline_dashboard.py build --vault V --out FILE [--today YYYY-MM-DD] [--json FILE]
  pipeline_dashboard.py app --out FILE --skills-repo URL

Reads applications/*/*/application.md, postings/{inbox,shortlist}/*.md, postings/ledger/*.jsonl,
postings/runs/*.jsonl and profile/ (skills.yaml for skill levels; the record's text for certifications).
Writes only FILE (and --json if given). Put FILE outside the public repo: it holds applicant data.
Exit 0 ok, 1 failure."""
import argparse
import json
import re
import sys
from collections import Counter
from urllib.parse import urlsplit, parse_qs
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "ingest-postings" / "scripts"))
sys.path.insert(0, str(HERE.parents[1] / "mail-check" / "scripts"))
import ledger  # noqa: E402
from mail_check import split_note, fm_get  # noqa: E402
sys.path.insert(0, str(HERE.parents[1] / "rank-postings" / "scripts"))
import skill_levels  # noqa: E402
import rank_postings  # noqa: E402

TARGET_MIN, TARGET_MAX = 3, 5
ORDER = ["draft", "ready", "applied", "screening", "interviewing", "offer", "rejected", "withdrawn"]
OPEN = ("draft", "ready", "applied", "screening", "interviewing", "offer")
BANDS = [("75-100", 75, 101), ("60-74", 60, 75), ("40-59", 40, 60), ("0-39", 0, 40)]
NON_ADVANCE_RUN_STOPS = {"no_more_pages", "max_pages", "complete", "done"}


def parse_list(s):
    s = s.strip()
    if not s or s == "[]":
        return []
    try:
        v = json.loads(s)
        return [str(x) for x in v] if isinstance(v, list) else []
    except json.JSONDecodeError:
        return [x.strip().strip('"\'') for x in s.strip("[]").split(",") if x.strip()]


def d(s):
    try:
        return date.fromisoformat(s.strip())
    except (ValueError, AttributeError):
        return None


def sunday_of(day):
    """Weeks run Sunday to Saturday."""
    return day - timedelta(days=(day.weekday() + 1) % 7)


def weekly(sent, today):
    if not sent:
        return []
    by = {}
    for a in sent:
        by.setdefault(sunday_of(d(a["applied"])), []).append(a)
    out, w = [], sunday_of(today)
    first = min(by)
    while w >= first:
        items = sorted(by.get(w, []), key=lambda a: (a["applied"], a["company"]))
        out.append({"start": w.isoformat(), "end": (w + timedelta(days=6)).isoformat(), "count": len(items),
                    "apps": [{k: a[k] for k in ("folder", "company", "role", "status", "applied", "url")} for a in items]})
        w -= timedelta(days=7)
    return out


PREPPED = re.compile(r"^- (\d{4}-\d{2}-\d{2}) interview done\b", re.M)


def prepped_since(body, status_date):
    """True when the timeline records "interview done" on or after the current status began: the interview happened."""
    return any(not status_date or m.group(1) >= status_date for m in PREPPED.finditer(body))


NOTHING_NEXT = "nothing next"


def nothing_next(body):
    """True when the newest timeline line says "nothing next": the applicant closed the last step and chose not to set
    another. Any later line, such as a status change, ends it."""
    lines = [l for l in body.splitlines() if re.match(r"^- \d{4}-\d{2}-\d{2} ", l)]
    return bool(lines) and lines[-1].rstrip().endswith(NOTHING_NEXT)


def load_applications(vault, today):
    apps = []
    for f in sorted((vault / "applications").glob("*/*/application.md")):
        try:
            fm, body = split_note(f.read_text())
        except ValueError:
            sys.exit(f"{f}: no frontmatter")
        folder = f.parent
        status = fm_get(fm, "status") or "ready"
        found, posted, url, key = "", "", "", ""
        if (folder / "posting.md").is_file():
            try:
                pfm = split_note((folder / "posting.md").read_text())[0]
                found, posted, url, key = fm_get(pfm, "found"), fm_get(pfm, "posted"), fm_get(pfm, "url"), fm_get(pfm, "key")
            except ValueError:
                pass
        apps.append({
            "folder": f"{folder.parent.name}/{folder.name}", "key": key, "company": fm_get(fm, "company"), "role": fm_get(fm, "role"),
            "status": status, "status_date": fm_get(fm, "status_date"), "applied": fm_get(fm, "applied"),
            "source": fm_get(fm, "source"), "found": found, "posted": posted, "url": url, "next_step": fm_get(fm, "next_step"), "next_step_date": fm_get(fm, "next_step_date"),
            "contacts": parse_list(fm_get(fm, "contacts")),
            "has_resume": (folder / "resume.md").is_file(), "has_letter": (folder / "cover-letter.md").is_file(),
            "has_prep": ((folder / "company-cheat-sheet.md").is_file() and (folder / "talking-points.md").is_file())
                        or prepped_since(body, fm_get(fm, "status_date")),
            "nothing_next": nothing_next(body),
        })
    return apps


def load_postings(vault):
    notes = []
    for sub in ("inbox", "shortlist"):
        for f in sorted((vault / "postings" / sub).glob("*.md")):
            try:
                fm, _ = split_note(f.read_text())
            except ValueError:
                continue
            notes.append({"key": fm_get(fm, "key"), "where": sub, "status": fm_get(fm, "status"), "company": fm_get(fm, "company"),
                          "title": fm_get(fm, "title"), "url": fm_get(fm, "url"), "location": fm_get(fm, "location"),
                          "salary": fm_get(fm, "salary"), "found": fm_get(fm, "found"), "posted": fm_get(fm, "posted"), "score": fm_get(fm, "score"),
                          "stretch": fm_get(fm, "stretch") == "true", "reasons": parse_list(fm_get(fm, "reasons")), "technologies": parse_list(fm_get(fm, "technologies")),
                          "tech_preferred": parse_list(fm_get(fm, "tech_preferred")), "tech_core": parse_list(fm_get(fm, "tech_core")),
                          "certifications": parse_list(fm_get(fm, "certifications")), "summary": fm_get(fm, "summary")})
    return notes


def profile_text(vault):
    p = vault / "profile"
    parts = []
    for name in ("applicant.md", "career-narrative.md", "resume-em.md", "resume-ic.md", "bullet-bank.md", "summary-bank.md"):
        if (p / name).is_file():
            parts.append((p / name).read_text(errors="ignore"))
    return "\n".join(parts).lower()


def requirements(notes, held_text, levels):
    """Both boxes come from the same notes and the same rule: technologies with how they are asked and the
    applicant's level from profile/skills.yaml, and the gaps rank-postings derived from them."""
    def held(name):
        return bool(re.search(r"(?<![a-z0-9])" + re.escape(name.lower()) + r"(?![a-z0-9])", held_text))
    tech = {}
    for n in notes:
        pref = {skill_levels.norm(t) for t in n["tech_preferred"]}
        core = {skill_levels.norm(t) for t in n["tech_core"]}
        seen = set()
        for t in n["technologies"]:
            t = t.strip()
            if not t:
                continue
            e = skill_levels.lookup(levels, t)
            name = e["name"] if e else t
            k = skill_levels.norm(name)
            if k in seen:
                continue
            seen.add(k)
            r = tech.setdefault(k, {"name": name, "count": 0, "required": 0, "preferred": 0, "core": 0,
                                    "level": e["level"] if e else "unrated"})
            r["count"] += 1
            nt = skill_levels.norm(t)
            r["core" if nt in core else "preferred" if nt in pref else "required"] += 1
    out = {"technologies": sorted(tech.values(), key=lambda r: (-r["count"], r["name"].lower()))[:15]}
    c = Counter(x.strip() for n in notes for x in n["certifications"] if x.strip())
    out["certifications"] = [{"name": k, "count": v, "held": held(k)} for k, v in c.most_common(15)]
    names = {skill_levels.slug(e["name"]): e["name"] for e in levels.values()}
    gaps = {}
    for n in notes:
        for code in n["reasons"]:
            for prefix, field in (("skills:missing:", "missing"), ("skills:core_some:", "core_some"), ("excl:core:", "core_excluded"),
                                  ("override:core:", "core_excluded")):
                if code.startswith(prefix):
                    name = code[len(prefix):]
                    g = gaps.setdefault(name, {"name": names.get(name, name), "count": 0, "missing": 0, "core_some": 0, "core_excluded": 0})
                    g["count"] += 1
                    g[field] += 1
    out["gaps"] = sorted(gaps.values(), key=lambda g: (-g["count"], g["name"].lower()))[:15]
    return out


def run_health(vault):
    rows = []
    for f in sorted((vault / "postings" / "runs").glob("*.jsonl")):
        for line in f.read_text().splitlines():
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    sys.exit(f"corrupt run line in {f}")
    if not rows:
        return {"last_run": None, "portals": [], "problems": []}
    last_id = rows[-1].get("run_id")
    last = [r for r in rows if r.get("run_id") == last_id]
    portals = {}
    for r in last:
        p = portals.setdefault(r.get("portal", "?"), {"portal": r.get("portal", "?"), "queries": 0, "results": 0, "kept": 0, "stops": Counter()})
        p["queries"] += 1
        p["results"] += int(r.get("results") or 0)
        p["kept"] += int(r.get("kept") or 0)
        p["stops"][r.get("stop_reason") or "unknown"] += 1
    out = []
    for p in portals.values():
        p["stops"] = dict(p["stops"])
        out.append(p)
    problems = [{"portal": r.get("portal"), "query": r.get("query"), "stop_reason": r.get("stop_reason")}
                for r in last if (r.get("stop_reason") or "unknown") not in NON_ADVANCE_RUN_STOPS]
    return {"last_run": {"run_id": last_id, "ts": last[0].get("ts", "")}, "portals": out, "problems": problems, "queries": len(last)}


def money(n):
    return f"${n / 1000:g}k" if n % 1000 == 0 else f"${n:,}"


def reason_labels(vault):
    """Values the Why chips name, from the same config rank-postings scores with. Never the floor or walk-away."""
    cfg = rank_postings.config(vault)
    sal = rank_postings.load_yaml(Path(vault) / "profile" / "criteria.yaml")["salary"]
    places = [p for p in cfg["location"].get("preferred_places") or [] if len(p) > 2] or list(cfg["location"].get("preferred_places") or [])
    near = cfg["pay"].get("near_threshold") or 0
    return {"target": money(sal["target_ask"]), "threshold": money(sal["threshold"]), "near": money(near) if near else "",
            "places": "/".join(places) or "preferred place", "cap": cfg["skills"]["core_some_cap"]}


# Companies tab. An application counts as applied when it has an applied date or reached a status that
# needs one; drafts, ready packets and packets withdrawn before sending do not count.
APPLIED_STATUSES = ("screening", "interviewing", "offer", "rejected")
# Hosts that relist other employers' postings: never a career site.
AGGREGATORS = ("linkedin.com", "indeed.com", "jobgether.com", "glassdoor.com", "ziprecruiter.com", "builtin.com", "wellfound.com")
# ATS hosts whose posting URL does not hold the employer's board: no career site can be derived.
NO_BOARD = ("paylocity.com", "workforcenow.adp.com")
# Path segments where a single posting starts: the career site is everything before it.
POSTING_SEGMENTS = {"job", "jobs", "positions", "position", "roles", "role", "postings", "posting", "j", "jobdetail", "detail", "details", "apply", "offer", "opening", "openings"}
POSTING_ID = re.compile(r"^(?=(?:\D*\d){3})[\w-]{6,}$|^[0-9a-f-]{20,}$", re.I)
NAME_SUFFIX = re.compile(r"\b(inc|llc|ltd|corp|corporation|co|company|plc)\b\.?$", re.I)


def career_site(url):
    """The employer's job board, derived from a posting URL by fixed rules, or "" when it cannot be."""
    try:
        u = urlsplit((url or "").strip())
    except ValueError:
        return ""
    host = (u.hostname or "").lower()
    if u.scheme != "https" or not host:
        return ""
    if any(host == h or host.endswith("." + h) for h in AGGREGATORS + NO_BOARD):
        return ""
    segs = [s for s in u.path.split("/") if s]
    if host.endswith("greenhouse.io"):
        board = (parse_qs(u.query).get("for") or [""])[0] or (segs[0] if segs and segs[0] not in ("embed",) else "")
        return f"https://job-boards.greenhouse.io/{board}" if board else ""
    if host in ("jobs.ashbyhq.com", "jobs.lever.co", "apply.workable.com"):
        return f"https://{host}/{segs[0]}" if segs else ""
    keep = []
    for s in segs:
        if s.lower() in POSTING_SEGMENTS:
            break
        keep.append(s)
    marker_last = len(keep) == len(segs) - 1
    had_id = False
    while keep and POSTING_ID.search(keep[-1]):  # a trailing posting id, as in /careers/<uuid>
        keep.pop()
        had_id = True
    if marker_last and had_id:  # /<slug>/<id>/job/: the whole path is the posting
        keep = []
    return f"https://{host}" + ("/" + "/".join(keep) if keep else "")


def name_key(name):
    n = re.sub(r"[^\w\s]", " ", name or "").strip()
    n = NAME_SUFFIX.sub("", n).strip()
    return re.sub(r"\s+", " ", n).lower()


def display_name(names):
    """Shared leading words of the spellings, case from a capitalized spelling; else the most used spelling."""
    words = [re.sub(r"[^\w\s&.-]", " ", NAME_SUFFIX.sub("", re.sub(r"[,.]+\s*$", "", n.strip())).strip()).split() for n in names]
    common = []
    for ws in zip(*words):
        if len({w.lower() for w in ws}) != 1:
            break
        common.append(next((w for w in ws if w[:1].isupper()), ws[0]))
    if common:
        return " ".join(common)
    return Counter(names).most_common(1)[0][0]


def companies(apps):
    """One row per company applied to: spellings folded by name, and by a shared career site."""
    applied = [a for a in apps if d(a["applied"]) or a["status"] in APPLIED_STATUSES]
    groups = []  # each: {"keys": set, "sites": set, "apps": []}
    for a in applied:
        k, site = name_key(a["company"]), career_site(a["url"])
        hit = [g for g in groups if k in g["keys"] or (site and site in g["sites"])]
        g = hit[0] if hit else {"keys": set(), "sites": set(), "apps": []}
        if not hit:
            groups.append(g)
        for other in hit[1:]:
            g["keys"] |= other["keys"]; g["sites"] |= other["sites"]; g["apps"] += other["apps"]
            groups.remove(other)
        g["keys"].add(k)
        if site:
            g["sites"].add(site)
        g["apps"].append(a)
    rows = []
    for g in groups:
        ga = sorted(g["apps"], key=lambda a: a["applied"] or a["status_date"] or "", reverse=True)
        names = [a["company"] for a in ga]
        sites = [career_site(a["url"]) for a in ga]
        site = Counter(s for s in sites if s).most_common(1)
        last = next((a for a in ga if a["url"].startswith("https://")), None)
        shown = display_name(names)
        rows.append({"company": shown, "aliases": sorted({n for n in names if name_key(n) != name_key(shown)}),
                     "count": len(ga), "last_applied": max((a["applied"] for a in ga if a["applied"]), default=""),
                     "career_site": site[0][0] if site else "", "last_posting": "" if site or not last else last["url"],
                     "roles": [{"role": a["role"], "status": a["status"], "applied": a["applied"]} for a in ga]})
    rows.sort(key=lambda r: (-r["count"], r["company"].lower()))
    return rows


def build(vault, today):
    vault = Path(vault)
    if not (vault / "profile").is_dir():
        sys.exit(f"missing vault folder: {vault / 'profile'}")
    apps = load_applications(vault, today)
    rows = [r for _, _, r in ledger.read_ledger(vault)] if ledger.ledger_dir(vault).is_dir() else []
    notes = load_postings(vault)
    iso = today.isoformat()
    week_start = sunday_of(today)

    sent = [a for a in apps if d(a["applied"])]
    sent_today = [a for a in sent if d(a["applied"]) == today]
    sent_week = [a for a in sent if week_start <= d(a["applied"]) <= today]
    ready = [a for a in apps if a["status"] == "ready"]
    packet_ok = [a for a in ready if a["has_resume"] and a["has_letter"]]

    status_counts = Counter(a["status"] for a in apps)
    shortlist_keys = {n["key"] for n in notes if n["where"] == "shortlist"}
    picked_keys = {r["key"] for r in rows if r.get("decision") == "picked"}
    funnel = [
        {"stage": "Found", "n": len(rows)},
        {"stage": "Shortlisted or picked", "n": len(shortlist_keys | picked_keys)},
        {"stage": "Applied (ever)", "n": len(sent)},
        {"stage": "Screening now", "n": status_counts["screening"]},
        {"stage": "Interviewing now", "n": status_counts["interviewing"]},
        {"stage": "Offer now", "n": status_counts["offer"]},
        {"stage": "Rejected", "n": status_counts["rejected"]},
        {"stage": "Withdrawn", "n": status_counts["withdrawn"]},
    ]

    def age(a):
        """Days since the employer posted it; days since found when the posted date is unknown."""
        f = d(a.get("posted")) or d(a["found"])
        return (today - f).days if f else None

    def age_found(a):
        return not d(a.get("posted")) and bool(d(a["found"]))

    todos = []
    for a in apps:
        if a["status"] == "draft":
            todos.append({"kind": "packet", "folder": a["folder"], "company": a["company"], "role": a["role"], "posting_age": age(a), "age_found": age_found(a), "url": a["url"],
                          "note": "draft, not ready to submit until the checks pass"})
    for a in ready:
        missing = [n for n, ok in (("resume", a["has_resume"]), ("cover letter", a["has_letter"])) if not ok]
        todos.append({"kind": "send" if not missing else "packet", "folder": a["folder"], "company": a["company"], "role": a["role"], "posting_age": age(a), "age_found": age_found(a), "url": a["url"],
                      "note": "packet ready, submit by hand" if not missing else "missing " + " and ".join(missing)})
    for a in apps:
        if a["status"] in ("screening", "interviewing") and not a["has_prep"]:
            todos.append({"kind": "prep", "folder": a["folder"], "company": a["company"], "role": a["role"], "posting_age": age(a), "age_found": age_found(a), "url": a["url"], "note": "interview prep not built"})
        if a["status"] in OPEN and a["status"] not in ("draft", "ready"):
            nd = d(a["next_step_date"])
            if nd and nd <= today:
                todos.append({"kind": "due", "folder": a["folder"], "company": a["company"], "role": a["role"], "posting_age": age(a), "age_found": age_found(a), "url": a["url"],
                              "note": f"next step due {a['next_step_date']}: {a['next_step']}", "next_step": a["next_step"]})
            elif not a["next_step"] and not a["nothing_next"] and a["status"] in ("screening", "interviewing", "offer"):
                todos.append({"kind": "nonext", "folder": a["folder"], "company": a["company"], "role": a["role"], "posting_age": age(a), "age_found": age_found(a), "url": a["url"], "note": "no next step recorded"})

    todos.sort(key=lambda t: (t["posting_age"] is None, t["posting_age"] or 0, t["company"]))

    fam = Counter()
    for r in rows:
        for code in r.get("reasons") or []:
            m = re.match(r"(skills:missing|skills:core_some|excl:core|override:core):", code)
            fam[m.group(1) if m else code] += 1
    reasons = [{"code": k, "n": v} for k, v in fam.most_common()]
    bands = []
    for label, lo, hi in BANDS:
        in_band = [r for r in rows if isinstance(r.get("score"), (int, float)) and lo <= r["score"] < hi]
        # A posting closed before a decision is not a decline, so it stays out of the pick rate.
        decided = [r for r in in_band if r.get("decision") in ("picked", "passed") and r.get("outcome") != "closed"]
        picked = [r for r in in_band if r.get("decision") == "picked"]
        bands.append({"band": label, "n": len(in_band), "picked": len(picked), "passed": len(decided) - len(picked),
                      "undecided": sum(1 for r in in_band if not r.get("decision")),
                      "pick_rate": round(100 * len(picked) / len(decided)) if decided else None})

    decided = {r["key"] for r in rows if r.get("decision")}
    leads = []
    for n in notes:
        if n["status"] != "shortlisted" or n["key"] in decided or not n["score"].lstrip("-").isdigit():
            continue
        leads.append({k: n[k] for k in ("key", "company", "title", "url", "location", "salary", "found", "stretch", "reasons", "summary")} | {"score": int(n["score"]), "posting_age": age(n), "age_found": age_found(n)})
    leads.sort(key=lambda x: (-x["score"], x["company"]))
    # Filtered: every posting that is not a lead and is not in a packet. Stage: Passed (you declined it), Closed (no longer available),
    # Gated (a rule dropped it before grading, no score), Ruled out (graded, then failed a hard rule), Low score (graded under
    # shortlist_min, no rule failed), Not scored (not graded yet), Picked (picked, no packet found). Every posting lands on one tab.
    note_by_key = {n["key"]: n for n in notes}
    fields = ("key", "company", "title", "url", "location", "salary", "found", "reasons", "summary")
    filtered, seen = [], set()

    def add(stage, n, score):
        seen.add(n["key"])
        filtered.append({k: n[k] for k in fields} | {"stage": stage, "score": score})

    for r in rows:
        if r.get("decision") != "passed" or r["key"] in seen:
            continue
        n = note_by_key.get(r["key"]) or {}
        sc = r.get("score")
        add("Closed" if r.get("outcome") == "closed" else "Passed", {"key": r["key"], "company": r.get("company") or n.get("company", ""), "title": r.get("title") or n.get("title", ""),
                       "url": r.get("url") or n.get("url", ""), "location": n.get("location", ""), "salary": n.get("salary", ""),
                       "found": r.get("found") or n.get("found", ""), "reasons": r.get("reasons") or n.get("reasons", []),
                       "summary": n.get("summary", "")}, sc if isinstance(sc, (int, float)) else None)
    for n in notes:
        if n["key"] in decided or n["key"] in seen:
            continue
        if any(c.startswith("gate:") for c in n["reasons"]):
            add("Gated", n, None)
        elif n["score"].lstrip("-").isdigit() and any(c.startswith("excl:") for c in n["reasons"]):
            add("Ruled out", n, int(n["score"]))
    # Whatever is left is on no other tab: not a lead, not in a packet, and not caught above.
    shortlist_min = rank_postings.config(vault)["shortlist_min"]
    packet_keys = {a["key"] for a in apps if a["key"]}
    lead_keys = {x["key"] for x in leads}
    state = {r["key"]: r for r in rows}

    def rest(n, r):
        sc = n.get("score", "")
        score = int(sc) if str(sc).lstrip("-").isdigit() else r.get("score") if isinstance(r.get("score"), (int, float)) else None
        if r.get("decision") == "picked" or n.get("status") in ("picked", "applied"):
            stage = "Picked"
        elif score is None:
            stage = "Not scored"
        elif score < shortlist_min:
            stage = "Low score"
        else:
            stage = "Not shortlisted"
        add(stage, n, score)

    for n in notes:
        if n["key"] not in seen and n["key"] not in lead_keys and n["key"] not in packet_keys:
            rest(n, state.get(n["key"]) or {})
    for r in rows:  # a ledger line whose note is gone
        if r["key"] not in seen and r["key"] not in lead_keys and r["key"] not in packet_keys:
            rest({"key": r["key"], "company": r.get("company", ""), "title": r.get("title", ""), "url": r.get("url", ""), "location": "",
                  "salary": "", "found": r.get("found", ""), "reasons": r.get("reasons") or [], "summary": "", "score": "", "status": ""}, r)
    filtered.sort(key=lambda x: (x["score"] is None, -(x["score"] or 0), x["company"]))
    stage_counts = Counter(x["stage"] for x in filtered)
    # Where every posting is: one tab each. The parts add up to every posting the vault holds.
    every = set(state) | {n["key"] for n in notes}
    in_packets = len((every & packet_keys) - seen - lead_keys)  # a discarded packet is counted once, under Passed
    placement = [{"where": "Leads", "n": len(leads)}] + [{"where": "Filtered: " + k, "n": v} for k, v in stage_counts.most_common()] + \
                [{"where": "Applications", "n": in_packets}]

    data_companies = companies(apps)
    apps_sorted = sorted(apps, key=lambda a: (ORDER.index(a["status"]) if a["status"] in ORDER else 99, a["status_date"] or ""), reverse=False)
    data = {
        "built": iso, "today": {"date": iso, "target_min": TARGET_MIN, "target_max": TARGET_MAX, "ready": len(ready),
                                "packets_complete": len(packet_ok), "sent_today": len(sent_today), "sent_week": len(sent_week),
                                "week_start": week_start.isoformat()},
        "funnel": funnel, "placement": placement, "postings_total": len(every), "leads": leads, "companies": data_companies, "filtered": filtered, "weeks": weekly(sent, today), "applications": apps_sorted, "todos": todos,
        "requirements": requirements(notes, profile_text(vault), skill_levels.load(vault)),
        "run_health": run_health(vault), "reasons": reasons, "bands": bands, "labels": reason_labels(vault),
        "counts": {"applications": len(apps), "ledger": len(rows), "posting_notes": len(notes), "leads": len(leads), "filtered": len(filtered), "filtered_stages": dict(stage_counts),
                   "companies": len(data_companies)},
    }
    return data


def render(data):
    tpl = (HERE.parent / "assets" / "dashboard.html").read_text()
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    if "__DATA__" not in tpl:
        sys.exit("template has no __DATA__ marker")
    return tpl.replace("<!--APP_MANIFEST-->\n", "").replace("<!--APP_SCRIPT-->\n", "").replace("__DATA__", blob)


def render_app(skills_repo):
    """The Mac app page: the same template with no data and the desktop runner inlined. Holds no applicant data."""
    if not re.fullmatch(r"https://[\w.-]+/[\w.-]+/[\w.-]+?(\.git)?", skills_repo):
        sys.exit(f"--skills-repo must be an https git URL, got {skills_repo!r}")
    tpl = (HERE.parent / "assets" / "dashboard.html").read_text()
    js = (HERE.parent / "assets" / "app.js").read_text().replace("__SKILLS_REPO__", skills_repo)
    if "</script" in js.lower():
        sys.exit("app.js must not contain a closing script tag")
    for marker in ("__DATA__", "<!--APP_MANIFEST-->", "<!--APP_SCRIPT-->", "<title>Job search dashboard</title>"):
        if marker not in tpl:
            sys.exit(f"template has no {marker} marker")
    manifest = '<script type="application/json" id="claude-artifacts-manifest">{"permissions": ["full-access"]}</script>'
    return (tpl.replace("<title>Job search dashboard</title>", "<title>Job search app</title>")
            .replace("<!--APP_MANIFEST-->", manifest).replace("<!--APP_SCRIPT-->", "<script>\n" + js + "</script>")
            .replace("__DATA__", "null"))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--vault", required=True)
    b.add_argument("--out", required=True)
    b.add_argument("--today")
    b.add_argument("--json")
    m = sub.add_parser("app")
    m.add_argument("--out", required=True)
    m.add_argument("--skills-repo", required=True, dest="skills_repo")
    a = ap.parse_args()
    if a.cmd == "app":
        out = Path(a.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_app(a.skills_repo))
        print(f"app page: wrote {out} (no applicant data)")
        return
    today = date.fromisoformat(a.today) if a.today else date.today()
    data = build(a.vault, today)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(data))
    if a.json:
        Path(a.json).write_text(json.dumps(data, indent=1, ensure_ascii=False))
    t, c = data["today"], data["counts"]
    print(f"dashboard: {c['applications']} applications, {c['ledger']} ledger lines, {c['posting_notes']} posting notes; "
          f"ready {t['ready']}, sent today {t['sent_today']}, sent this week {t['sent_week']}; {c['leads']} leads to pick, {c['filtered']} filtered, {c['companies']} companies applied to; wrote {out}")


if __name__ == "__main__":
    main()
