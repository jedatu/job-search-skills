#!/usr/bin/env python3
"""Mail check helpers. Standard library only. The agent reads Gmail and classifies each message;
this script does the deterministic work: the search window, matching a message to an application
note, the status and ledger updates, and the report. It never touches email.

  mail_check.py window --vault V [--today YYYY-MM-DD]
  mail_check.py apply  --vault V --input messages.jsonl [--date YYYY-MM-DD] [--time HH:MM] [--ingested N] [--dry-run]

Message line (JSON): message_id, thread_id, date (YYYY-MM-DD), kind, company, role, and optional
req, detail, link, next_step, next_step_date, noise_kind.
kind: confirmation | rejection | screen | interview | assessment | recruiter | incomplete | offer | alert | noise
Exit 0 ok, 2 some lines invalid or unmatched, 1 failure."""
import argparse
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ingest-postings" / "scripts"))
import ledger  # noqa: E402

def app_notes(vault):
    """All application notes. Layout: applications/YYYY-MM/<company>-<role>/application.md."""
    return sorted((Path(vault) / "applications").glob("*/*/application.md"))


def app_folder(f):
    """The folder as a path under applications/, for example 2026-12/acme-staff-engineer."""
    return f"{f.parent.parent.name}/{f.parent.name}"


def resolve_app(vault, app):
    """Turn --app into an application folder. Accepts 2026-12/name, applications/2026-12/name, or a bare name
    when exactly one month folder holds it. Returns None when nothing matches; raises ValueError when ambiguous."""
    root = Path(vault) / "applications"
    app = str(app).strip().strip("/")
    if app.startswith("applications/"):
        app = app[len("applications/"):]
    if (root / app / "application.md").is_file():
        return root / app
    if "/" not in app:
        hits = [f.parent for f in root.glob(f"*/{app}/application.md")]
        if len(hits) > 1:
            raise ValueError(f"{app} is in more than one month folder: " + ", ".join(app_folder(h / "application.md") for h in hits))
        if hits:
            return hits[0]
    return None


KINDS = ("confirmation", "rejection", "screen", "interview", "assessment", "recruiter", "incomplete", "offer", "alert", "noise")
RESPONSE_KINDS = KINDS[:8]
RANK = {"draft": -1, "ready": 0, "applied": 1, "screening": 2, "interviewing": 3, "offer": 4}
TERMINAL = ("rejected", "withdrawn")
TARGET = {"confirmation": "applied", "rejection": "rejected", "screen": "screening", "assessment": "screening",
          "recruiter": "screening", "interview": "interviewing", "offer": "offer"}
OUTCOME = {"rejection": "rejection", "screen": "screen", "assessment": "response", "recruiter": "response",
           "interview": "interview", "offer": "offer"}
OUT_RANK = {"response": 1, "screen": 2, "interview": 3, "offer": 4}
ACTION = ("screen", "interview", "assessment", "recruiter", "incomplete", "offer")
STOP = {"the", "a", "an", "of", "and", "for", "at", "in", "inc", "llc", "corp", "co", "company", "group"}


def toks(s):
    return {t for t in ledger.norm_text(s).split() if t not in STOP}


def split_note(text):
    m = re.match(r"---\n(.*?)\n---\n?(.*)\Z", text, re.S)
    if not m:
        raise ValueError("no frontmatter")
    return m.group(1), m.group(2)


def fm_get(fm, key):
    m = re.search(rf"^{key}:[ \t]*(.*)$", fm, re.M)
    return m.group(1).strip().strip('"').strip("'") if m else ""


def fm_set(fm, key, value):
    line = f"{key}: {value}" if value == "" or re.fullmatch(r"[A-Za-z0-9_.:/-]+", value) else f'{key}: "{value}"'
    if re.search(rf"^{key}:.*$", fm, re.M):
        return re.sub(rf"^{key}:.*$", lambda _m: line, fm, count=1, flags=re.M)
    return fm + "\n" + line


def load_apps(vault):
    apps = []
    for f in app_notes(vault):
        try:
            fm, body = split_note(f.read_text())
        except ValueError:
            sys.exit(f"{f}: no frontmatter")
        apps.append({"folder": app_folder(f), "path": f, "fm": fm, "body": body,
                     "company": fm_get(fm, "company"), "role": fm_get(fm, "role"), "status": fm_get(fm, "status") or "ready"})
    return apps


def match_app(msg, apps):
    c = toks(msg["company"])
    cands = [a for a in apps if c and (toks(a["company"]) == c or toks(a["company"]) <= c or c <= toks(a["company"]))]
    if len(cands) > 1 and msg.get("req"):
        def hay(a):
            post = a["path"].parent / "posting.md"
            return (a["fm"] + a["body"] + (post.read_text() if post.is_file() else "")).lower()
        by_req = [a for a in cands if msg["req"].lower() in hay(a)]
        if by_req:
            cands = by_req
    if len(cands) > 1 and msg.get("role"):
        r = toks(msg["role"])
        scored = sorted(((len(r & toks(a["role"])) / max(len(r | toks(a["role"])), 1), a) for a in cands), key=lambda x: -x[0])
        if scored[0][0] >= 0.8 and scored[0][0] > scored[1][0]:
            cands = [scored[0][1]]
    # Never match a terminal application when an open one also fits.
    if len(cands) > 1:
        open_ = [a for a in cands if a["status"] not in TERMINAL]
        if len(open_) == 1:
            cands = open_
    return cands


def app_key(vault, app, rows):
    post = app["path"].parent / "posting.md"
    if post.is_file():
        try:
            k = fm_get(split_note(post.read_text())[0], "key")
            if k:
                return k
        except ValueError:
            pass
    c, t = ledger.norm_text(app["company"]), ledger.norm_text(app["role"])
    hits = [d["key"] for _, _, d in rows if ledger.norm_text(d.get("company")) == c and ledger.norm_text(d.get("title")) == t]
    return hits[0] if len(hits) == 1 else None


def validate(msg):
    for k in ("message_id", "date", "kind"):
        if not msg.get(k):
            return f"missing {k}"
    if msg["kind"] not in KINDS:
        return f"kind must be one of {KINDS}"
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", msg["date"]):
        return "date must be YYYY-MM-DD"
    if msg["kind"] in RESPONSE_KINDS and not (msg.get("company") and msg.get("role")):
        return "company and role are required for a response"
    return None


def window(vault, today):
    ap = Path(vault) / "profile" / "applicant.md"
    if not ap.is_file():
        sys.exit(f"missing {ap}")
    m = re.search(r"Gmail query:\s*`([^`]+)`", ap.read_text())
    if not m:
        sys.exit("profile/applicant.md has no 'Gmail query: `...`' line under Job mail")
    q = m.group(1)
    reports = sorted(p.stem for p in (Path(vault) / "tracking" / "mail-checks").glob("*.md") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.stem))
    if reports:
        last = date.fromisoformat(reports[-1])
        q += " after:" + (last - timedelta(days=1)).strftime("%Y/%m/%d")
        print(json.dumps({"query": q, "last_run": reports[-1], "note": "starts one day early; rerun is safe, recorded messages are skipped"}))
    else:
        print(json.dumps({"query": q + " newer_than:4d", "last_run": None}))


def plan(vault, msgs):
    """Return a result dict per message. Pure: writes nothing."""
    apps = load_apps(vault)
    rows = ledger.read_ledger(vault)
    out = []
    for msg in msgs:
        r = {"message_id": msg["message_id"], "kind": msg["kind"], "company": msg.get("company", ""), "role": msg.get("role", ""),
             "date": msg["date"], "link": msg.get("link", ""), "detail": msg.get("detail", ""), "noise_kind": msg.get("noise_kind", ""), "result": None}
        if msg["kind"] not in RESPONSE_KINDS:
            r["result"] = "alert" if msg["kind"] == "alert" else "noise"
            out.append(r)
            continue
        cands = match_app(msg, apps)
        if len(cands) != 1:
            r["result"] = "ambiguous" if cands else "unmatched"
            r["candidates"] = [a["folder"] for a in cands]
            out.append(r)
            continue
        a = cands[0]
        r["folder"] = a["folder"]
        if f"gmail:{msg['message_id']}" in a["body"]:
            r["result"] = "already"
        elif msg["kind"] == "incomplete":
            r["result"] = "recorded"
            r["changes"] = {}
        else:
            tgt, cur = TARGET[msg["kind"]], a["status"]
            ch = {}
            if cur in TERMINAL:
                r["result"] = "already"
            elif tgt == "rejected" or RANK.get(tgt, 0) > RANK.get(cur, 0):
                ch["status"] = tgt
                r["result"] = "recorded"
            else:
                r["result"] = "already"
            if r["result"] == "recorded":
                r["changes"] = ch
        if r["result"] == "recorded":
            r["from"] = a["status"]
            key = app_key(vault, a, rows)
            r["key"] = key
            out_new = OUTCOME.get(msg["kind"])
            if out_new:
                cur_out = next((d.get("outcome") for _, _, d in rows if d.get("key") == key), None)
                if out_new == "rejection" or (cur_out != "rejection" and OUT_RANK[out_new] > OUT_RANK.get(cur_out, 0)):
                    r["ledger_outcome"] = out_new if key else None
        out.append(r)
    return out


def apply(vault, msgs, dry):
    res = plan(vault, msgs)
    by_id = {m["message_id"]: m for m in msgs}
    apps = {a["folder"]: a for a in load_apps(vault)}
    for r in res:
        if r["result"] != "recorded" or dry:
            continue
        msg, a = by_id[r["message_id"]], apps[r["folder"]]
        fm, body = a["fm"], a["body"]
        if "status" in r["changes"]:
            fm = fm_set(fm, "status", r["changes"]["status"])
            fm = fm_set(fm, "status_date", msg["date"])
            if r["changes"]["status"] == "applied" and not fm_get(fm, "applied"):
                fm = fm_set(fm, "applied", msg["date"])
        if msg.get("next_step"):
            fm = fm_set(fm, "next_step", msg["next_step"])
            if msg.get("next_step_date"):
                fm = fm_set(fm, "next_step_date", msg["next_step_date"])
        detail = re.sub(r"\s+", " ", msg.get("detail", "")).strip()
        line = f"- {msg['date']} {msg['kind']}" + (f". {detail}" if detail else "") + f" gmail:{msg['message_id']}"
        body = body.rstrip("\n") + ("\n" if body.strip() else "") + line + "\n"
        a["path"].write_text(f"---\n{fm}\n---\n{body}")
        if r.get("ledger_outcome"):
            ledger.update_line(vault, r["key"], {"outcome": r["ledger_outcome"]})
    return res


def report(vault, res, today, time, ingested, dry):
    link = lambda r: f" [Gmail]({r['link']})" if r.get("link") else ""
    name = lambda r: f"**{r['company']}, {r['role']}**"
    act = [r for r in res if r["kind"] in ACTION and r["result"] == "recorded"]
    lost = [r for r in res if r["result"] in ("ambiguous", "unmatched")]
    rec = [r for r in res if r["result"] == "recorded"]
    already = [r for r in res if r["result"] == "already"]
    noise = [r for r in res if r["result"] == "noise"]
    alerts = [r for r in res if r["result"] == "alert"]
    L = []
    L += ["## Needs action now", ""]
    for r in act:
        L.append(f"- {name(r)}, {r['date']}, {r['kind']}. {r['detail']}{link(r)}".replace(".  ", ". "))
    for r in lost:
        why = "matches more than one application" if r["result"] == "ambiguous" else "matches no application"
        L.append(f"- {name(r)}, {r['date']}, {r['kind']}: {why}. Say which application it belongs to.{link(r)}")
    if not act and not lost:
        L.append("None.")
    L += ["", "## Changes recorded this run", ""]
    for r in rec:
        L.append(f"- {name(r)}, {r['date']}: {r['kind']}" + (f", status {r['from']} to {r['changes']['status']}" if r.get("changes", {}).get("status") else "")
                 + (f", ledger outcome {r['ledger_outcome']}" if r.get("ledger_outcome") else "") + f".{link(r)}")
    if not rec:
        L.append("None.")
    L += ["", "## Already recorded", "", f"{len(already)} message{'s' if len(already) != 1 else ''}."]
    kinds = {}
    for r in noise:
        kinds[r.get("noise_kind") or "other"] = kinds.get(r.get("noise_kind") or "other", 0) + 1
    L += ["", "## Noise and alerts", "",
          f"{len(noise)} skipped" + (": " + ", ".join(f"{n} {k}" for k, n in sorted(kinds.items())) if kinds else "") + ".",
          f"{len(alerts)} job alert email{'s' if len(alerts) != 1 else ''} read; {ingested} new posting{'s' if ingested != 1 else ''} passed to ingest-postings."]
    d = Path(vault) / "tracking" / "mail-checks"
    p = d / f"{today}.md"
    head = f"# Job hunt mail check {today}" + (f" {time}" if time else "")
    text = head + "\n\n" + "\n".join(L) + "\n"
    if dry:
        return p, text
    d.mkdir(parents=True, exist_ok=True)
    if p.exists():
        text = p.read_text().rstrip("\n") + "\n\n---\n\n" + text
    p.write_text(text)
    return p, text


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("window")
    a = sub.add_parser("apply")
    for s in (w, a):
        s.add_argument("--vault", required=True)
    a.add_argument("--input", required=True)
    a.add_argument("--date", default=date.today().isoformat())
    a.add_argument("--time", default="")
    a.add_argument("--ingested", type=int, default=0)
    a.add_argument("--dry-run", action="store_true")
    n = ap.parse_args()
    if not (Path(n.vault) / "profile").is_dir():
        sys.exit(f"{n.vault}/profile is missing")
    if n.cmd == "window":
        return window(n.vault, None)
    msgs, bad = [], 0
    seen = set()
    for i, line in enumerate(Path(n.input).read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            m = json.loads(line)
            err = validate(m)
        except json.JSONDecodeError as e:
            m, err = None, f"bad JSON: {e}"
        if not err and m["message_id"] in seen:
            err = "duplicate message_id in input"
        if err:
            bad += 1
            print(f"line {i}: {err}", file=sys.stderr)
        else:
            seen.add(m["message_id"])
            msgs.append(m)
    res = apply(n.vault, msgs, n.dry_run)
    p, text = report(n.vault, res, n.date, n.time, n.ingested, n.dry_run)
    cnt = {}
    for r in res:
        cnt[r["result"]] = cnt.get(r["result"], 0) + 1
    print(json.dumps({"results": res}, indent=None))
    print(f"{'dry run: ' if n.dry_run else ''}" + ", ".join(f"{k} {v}" for k, v in sorted(cnt.items())) + f", invalid {bad}; report {p}")
    if not n.dry_run and any(r["result"] == "recorded" and r.get("changes", {}).get("status") for r in res):
        print("dashboard: stale. Rebuild and republish it with pipeline-dashboard.")
    sys.exit(2 if bad or cnt.get("ambiguous") or cnt.get("unmatched") else 0)


if __name__ == "__main__":
    main()
