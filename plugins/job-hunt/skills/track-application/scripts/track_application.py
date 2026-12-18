#!/usr/bin/env python3
"""Application note helper. Standard library only. Never touches email or submits anything.

  track_application.py create --vault V (--key K | --note PATH) [--date YYYY-MM-DD] [--dry-run]
  track_application.py update --vault V --app YYYY-MM/FOLDER [--status S] [--date D] [--applied D]
                              [--next-step TEXT] [--next-step-date D] [--clear-next-step]
                              [--contact NAME]... [--event TEXT] [--dry-run]
  track_application.py list   --vault V [--status S] [--open] [--due DATE]
  track_application.py check  --vault V
  track_application.py ready  --vault V --app YYYY-MM/FOLDER [--date D] [--dry-run]
  track_application.py wrapup --vault V --app YYYY-MM/FOLDER [--library DIR] [--folder-root PATH] [--json]

create: turns a posting note in postings/inbox/ or postings/shortlist/ into applications/YYYY-MM/<company>-<role>/
  (posting.md, application.md with status draft), sets the ledger decision to picked, and moves the note.
  YYYY-MM is the month of --date (today by default). The folder never moves after that.
ready: draft to ready only when check-resume, the letter checks and the PDF page counts pass.
wrapup: prints the closing links block (PDF and MD links, posting URL, LinkedIn, salary line, range math, bare number).
        With --library DIR (Project threads) it copies the resume and letter upload PDFs and their MDs into DIR
        under the short upload names and lists them under "Attach as file cards:"; the reply attaches them and
        prints no Resume or Cover letter line, because text links to files do not render in Project threads.
        Without it, links are vault-relative.
update: sets status (forward only; rejected and withdrawn from any open status), next step, contacts,
  and adds one timeline line. Ledger outcome follows status through ledger.py.
Exit 0 ok, 2 refused or checks failed, 1 failure."""
import argparse
import json
import subprocess
import re
import shutil
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[2] / "ingest-postings" / "scripts"))
sys.path.insert(0, str(HERE.parents[2] / "mail-check" / "scripts"))
sys.path.insert(0, str(HERE.parents[2] / "check-resume" / "scripts"))
sys.path.insert(0, str(HERE.parents[2] / "find-postings" / "scripts"))
import ledger  # noqa: E402
import graph_tags  # noqa: E402
from resume_lib import packet_pdf  # noqa: E402
import pay_band  # noqa: E402
from mail_check import split_note, fm_get, fm_set, RANK, TERMINAL, OUT_RANK, app_notes, app_folder, resolve_app  # noqa: E402

STATUSES = ("draft", "ready", "applied", "screening", "interviewing", "offer", "rejected", "withdrawn")
STATUS_OUTCOME = {"screening": "screen", "interviewing": "interview", "offer": "offer", "rejected": "rejection"}
DASHBOARD = "dashboard: stale. Rebuild and republish it with pipeline-dashboard."
FIELDS = ("company", "role", "posting", "applied", "source", "status", "status_date", "next_step", "next_step_date", "contacts")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def die(msg, code=2):
    print(msg, file=sys.stderr)
    sys.exit(code)


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")


def q(s):
    return json.dumps(s, ensure_ascii=False)


def need_date(v, name):
    if v and not DATE.fullmatch(v):
        die(f"{name} must be YYYY-MM-DD")
    return v


def parse_list(raw):
    raw = raw.strip()
    if raw in ("", "[]"):
        return []
    try:
        v = json.loads(raw)
        if isinstance(v, list):
            return [str(x) for x in v]
    except json.JSONDecodeError:
        pass
    return [x.strip().strip("\"'") for x in raw.strip("[]").split(",") if x.strip()]


def find_note(vault, key, note):
    if note:
        p = Path(note)
        return p if p.is_file() else die(f"no such note: {note}")
    hits = []
    for d in ("inbox", "shortlist"):
        for f in sorted((Path(vault) / "postings" / d).glob("*.md")):
            try:
                if fm_get(split_note(f.read_text())[0], "key").startswith(key):
                    hits.append(f)
            except ValueError:
                continue
    if len(hits) != 1:
        die(f"key {key}: expected one posting note in postings/inbox or postings/shortlist, found {len(hits)}")
    return hits[0]


def find_app(v, app):
    try:
        d = resolve_app(v, app)
    except ValueError as e:
        die(str(e))
    if d is None:
        die(f"no such application: {v / 'applications' / app}")
    return d / "application.md"


def create(a):
    v = Path(a.vault)
    day = need_date(a.date, "--date") or date.today().isoformat()
    note = find_note(v, a.key, a.note)
    fm, body = split_note(note.read_text())
    company, title, key = fm_get(fm, "company"), fm_get(fm, "title"), fm_get(fm, "key")
    if not (company and title and key):
        die(f"{note}: needs company, title and key in its frontmatter")
    if not any(d.get("key") == key for _, _, d in ledger.read_ledger(v)):
        die(f"key {key} has no ledger line; postings enter only through ingest-postings")
    folder = f"{slug(company)}-{slug(title)}"
    dest = v / "applications" / day[:7] / folder
    if list((v / "applications").glob(f"*/{folder}")):
        die(f"{folder} already exists in another month folder; refusing to create a duplicate")
    if dest.exists():
        die(f"{dest} already exists; refusing to overwrite")
    posting = fm_set(fm, "status", "picked")
    app = "\n".join(["---", f"company: {q(company)}", f"role: {q(title)}", 'posting: "[[posting]]"', "applied:",
                     f"source: {q(fm_get(fm, 'source'))}", "status: draft", f"status_date: {day}",
                     'next_step: ""', "next_step_date:", "contacts: []", "---", f"- {day} draft", ""])
    print(f"{'dry run: ' if a.dry_run else ''}create applications/{day[:7]}/{folder} from {note.name}; ledger decision picked; note moved")
    if a.dry_run:
        return
    dest.mkdir(parents=True)
    verticals = graph_tags.load_verticals(v)
    posting_text = graph_tags.retag(f"---\n{posting}\n---\n{body}", verticals)
    (dest / "posting.md").write_text(posting_text)
    (dest / "application.md").write_text(graph_tags.retag(app, verticals, posting_text))
    ledger.update_line(v, key, {"decision": "picked"})
    note.unlink()
    print(DASHBOARD)


def timeline(body, line):
    return body.rstrip("\n") + ("\n" if body.strip() else "") + line + "\n"


def update(a, allow_ready=False):
    v = Path(a.vault)
    day = need_date(a.date, "--date") or date.today().isoformat()
    need_date(a.applied, "--applied")
    need_date(a.next_step_date, "--next-step-date")
    p = find_app(v, a.app)
    fm, body = split_note(p.read_text())
    cur = fm_get(fm, "status") or "ready"
    lines, outcome, status_changed = [], None, False
    if a.status:
        if a.status not in STATUSES:
            die(f"status must be one of {STATUSES}")
        if a.status == "ready" and not allow_ready and cur != "ready":
            die("a packet becomes ready only through the ready command, which runs the checks")
        if a.status == "draft" and cur != "draft":
            die("status only moves forward: a packet cannot go back to draft")
        if cur == "draft" and a.status not in ("draft", "ready", "withdrawn"):
            die(f"{a.app} is draft; run the ready command first, or withdraw it. A draft is not sent")
        if a.status != cur:
            if cur in TERMINAL:
                die(f"{a.app} is {cur}; a closed application does not change status")
            if a.status not in TERMINAL and RANK[a.status] < RANK.get(cur, 0):
                die(f"status only moves forward: {cur} to {a.status} refused")
            fm = fm_set(fm, "status", a.status)
            fm = fm_set(fm, "status_date", day)
            status_changed = True
            lines.append(f"- {day} {a.status}")
            if a.status == "applied" and not fm_get(fm, "applied"):
                fm = fm_set(fm, "applied", a.applied or day)
            outcome = STATUS_OUTCOME.get(a.status)
    if a.applied and a.applied != fm_get(fm, "applied"):
        fm = fm_set(fm, "applied", a.applied)
    if a.clear_next_step:
        fm = re.sub(r"^next_step:.*$", 'next_step: ""', fm, flags=re.M)
        fm = re.sub(r"^next_step_date:.*$", "next_step_date:", fm, flags=re.M)
    if a.next_step:
        fm = re.sub(r"^next_step:.*$", lambda _m: f"next_step: {q(a.next_step)}", fm, count=1, flags=re.M)
        if a.next_step_date:
            fm = fm_set(fm, "next_step_date", a.next_step_date)
    elif a.next_step_date:
        fm = fm_set(fm, "next_step_date", a.next_step_date)
    if a.contact:
        have = parse_list((re.search(r"^contacts:[ \t]*(.*)$", fm, re.M) or [None, ""])[1])
        new = [c for c in a.contact if c not in have]
        if new:
            fm = re.sub(r"^contacts:.*$", lambda _m: "contacts: [" + ", ".join(q(x) for x in have + new) + "]", fm, count=1, flags=re.M)
            lines.append(f"- {day} contact added: {', '.join(new)}")
    if a.event:
        ev = re.sub(r"\s+", " ", a.event).strip()
        if ev:
            lines.append(f"- {day} {ev}")
    if not lines and fm == split_note(p.read_text())[0]:
        print(f"{a.app}: nothing to change")
        return
    for l in lines:
        body = timeline(body, l)
    print(f"{'dry run: ' if a.dry_run else ''}{a.app}: " + "; ".join(l[13:] if l.startswith("- ") else l for l in lines))
    if a.dry_run:
        return
    p.write_text(f"---\n{fm}\n---\n{body}")
    if status_changed:
        print(DASHBOARD)
    if outcome:
        post = p.parent / "posting.md"
        key = fm_get(split_note(post.read_text())[0], "key") if post.is_file() else ""
        row = next((d for _, _, d in ledger.read_ledger(v) if d.get("key") == key), None) if key else None
        if not row:
            print(f"warning: no ledger line for {a.app}; outcome {outcome} not recorded", file=sys.stderr)
        else:
            cur_out = row.get("outcome")
            if outcome == "rejection" or (cur_out != "rejection" and OUT_RANK[outcome] > OUT_RANK.get(cur_out, 0)):
                ledger.update_line(v, key, {"outcome": outcome})


def load(vault):
    out = []
    for f in app_notes(vault):
        try:
            fm, body = split_note(f.read_text())
        except ValueError:
            die(f"{f}: no frontmatter")
        out.append((f, fm, body))
    return out


def lst(a):
    rows = []
    for f, fm, _ in load(a.vault):
        st = fm_get(fm, "status") or "ready"
        if a.status and st != a.status:
            continue
        if a.open and st in TERMINAL:
            continue
        nd = fm_get(fm, "next_step_date")
        if a.due and not (nd and nd <= a.due and st not in TERMINAL):
            continue
        rows.append((app_folder(f), st, fm_get(fm, "status_date"), nd, fm_get(fm, "next_step")))
    print("| application | status | since | next date | next step |\n|---|---|---|---|---|")
    for r in rows:
        print("| " + " | ".join(x or "" for x in r) + " |")
    print(f"{len(rows)} application{'s' if len(rows) != 1 else ''}")


def check(a):
    errs, apps = [], load(a.vault)
    verticals = graph_tags.load_verticals(a.vault)
    for f, fm, body in apps:
        n = app_folder(f)
        for k in FIELDS:
            if not re.search(rf"^{k}:", fm, re.M):
                errs.append(f"{n}: missing field {k}")
        st = fm_get(fm, "status")
        if st not in STATUSES:
            errs.append(f"{n}: bad status {st!r}")
        if fm_get(fm, "status_date") and not DATE.fullmatch(fm_get(fm, "status_date")):
            errs.append(f"{n}: bad status_date")
        if st in ("applied", "screening", "interviewing", "offer") and not fm_get(fm, "applied"):
            errs.append(f"{n}: status {st} but applied is blank")
        if slug(fm_get(fm, "company")) + "-" + slug(fm_get(fm, "role")) != f.parent.name:
            errs.append(f"{n}: folder name does not match company and role")
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", f.parent.parent.name):
            errs.append(f"{n}: month folder {f.parent.parent.name!r} is not YYYY-MM")
        if not (f.parent / "posting.md").is_file():
            errs.append(f"{n}: missing posting.md")
        for name in ("application.md", "posting.md"):
            p = f.parent / name
            if p.is_file() and graph_tags.retag(p.read_text(), verticals, graph_tags.sibling(p)) != p.read_text():
                errs.append(f"{n}: {name} tags are out of date; run graph_tags.py backfill")
        tl = [l for l in body.splitlines() if l.strip()]
        if not tl:
            errs.append(f"{n}: empty timeline")
        for l in tl:
            if not re.match(r"- \d{4}-\d{2}-\d{2} \S", l):
                errs.append(f"{n}: bad timeline line {l[:40]!r}")
        dates = [l[2:12] for l in tl if re.match(r"- \d{4}-\d{2}-\d{2} ", l)]
        if dates != sorted(dates):
            errs.append(f"{n}: timeline not in date order")
    for e in errs:
        print(e, file=sys.stderr)
    print(f"checked {len(apps)} application{'s' if len(apps) != 1 else ''}, {len(errs)} problem{'s' if len(errs) != 1 else ''}")
    sys.exit(2 if errs else 0)


def discard(a):
    """The applicant will not apply: a draft or ready packet is withdrawn and its posting is marked passed."""
    v = Path(a.vault)
    p = find_app(v, a.app)
    fm, _ = split_note(p.read_text())
    cur = fm_get(fm, "status") or "ready"
    if cur not in ("draft", "ready"):
        die(f"{a.app} is {cur}; only a draft or ready packet can be discarded. Use update --status withdrawn after an application was sent")
    day = need_date(a.date, "--date") or date.today().isoformat()
    post = p.parent / "posting.md"
    key = fm_get(split_note(post.read_text())[0], "key") if post.is_file() else ""
    row = next((d for _, _, d in ledger.read_ledger(v) if d.get("key") == key), None) if key else None
    if not row:
        die(f"{a.app}: no ledger line for its posting key; nothing changed")
    reason = re.sub(r"\s+", " ", a.reason or "").strip()
    ev = "discarded, not applying" + (f": {reason}" if reason else "")
    ns = argparse.Namespace(vault=a.vault, app=a.app, status="withdrawn", date=day, applied=None, next_step=None, next_step_date=None,
                            clear_next_step=True, contact=None, event=ev, dry_run=a.dry_run)
    update(ns)
    print(f"{'dry run: ' if a.dry_run else ''}ledger decision picked to passed")
    if not a.dry_run:
        ledger.update_line(v, key, {"decision": "passed"})


def gate(v, d):
    """Run every check a packet must pass before it is ready. Returns a list of failures."""
    fails = []
    rel = d.relative_to(v)
    resume, letter = d / "resume.md", d / "cover-letter.md"
    rpdf, lpdf = packet_pdf(d, "resume"), packet_pdf(d, "cover-letter")
    for f in (resume, letter):
        if not f.is_file():
            fails.append(f"{f.name} is missing")
    for f, md in ((rpdf, resume), (lpdf, letter)):
        if not f.is_file():
            fails.append(f"{f.name} is missing. Build it with build-pdf, then run ready again")
        elif md.is_file() and f.stat().st_mtime + 1 < md.stat().st_mtime:
            fails.append(f"{f.name} is older than {md.name}. Build it again")
    skills = HERE.parents[2]
    if resume.is_file() and rpdf.is_file():
        r = subprocess.run([sys.executable, str(skills / "check-resume" / "scripts" / "check_resume.py"), "--vault", str(v), str(resume)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            fails.append("check-resume failed:\n" + "\n".join("    " + l for l in r.stdout.splitlines() if l.strip().startswith("-") or "ERROR" in l))
    if letter.is_file():
        r = subprocess.run([sys.executable, str(skills / "cover-letter" / "scripts" / "cover_letter.py"), "check", "--vault", str(v), "--app", str(rel)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            fails.append("cover-letter check failed:\n" + "\n".join("    " + l for l in r.stdout.splitlines() if l.strip().startswith("-") or "ERROR" in l))
    if lpdf.is_file():
        n = len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", lpdf.read_bytes()))
        if n != 1:
            fails.append(f"{lpdf.name} is {n} pages, not one")
    return fails


def ready(a):
    """draft to ready, only when every check passes."""
    v = Path(a.vault)
    p = find_app(v, a.app)
    fm, _ = split_note(p.read_text())
    cur = fm_get(fm, "status") or "ready"
    if cur == "ready":
        print(f"{a.app}: already ready")
        return
    if cur != "draft":
        die(f"{a.app} is {cur}; only a draft becomes ready")
    fails = gate(v, p.parent)
    if fails:
        print(f"{a.app} stays draft. Not ready:", file=sys.stderr)
        for f in fails:
            print(f"  - {f}", file=sys.stderr)
        sys.exit(2)
    ns = argparse.Namespace(vault=a.vault, app=a.app, status="ready", date=a.date, applied=None, next_step=None, next_step_date=None,
                            clear_next_step=False, contact=None, event="checks passed, ready to submit", dry_run=a.dry_run)
    update(ns, allow_ready=True)


def scalar(text, key):
    m = re.search(rf"^\s*{key}:\s*([0-9.]+)", text, re.M)
    return float(m.group(1)) if m else None


def band(raw):
    """Posted pay text to (bottom, top) in dollars, or None."""
    vals = []
    for num, k in re.findall(r"\$?\s*(\d[\d,]*(?:\.\d+)?)\s*([kK])?", raw or ""):
        x = float(num.replace(",", "")) * (1000 if k else 1)
        if x >= 20000:
            vals.append(x)
    if not vals:
        return None
    return min(vals), max(vals)


def wrapup(a):
    """The closing block for a kit reply. Reads only the vault; the walk-away figure is never read."""
    v = Path(a.vault)
    p = find_app(v, a.app)
    d = p.parent
    rel = d.relative_to(v)
    post_fm, post_body = split_note((d / "posting.md").read_text())
    app_text = (v / "profile" / "applicant.md").read_text()
    li = re.search(r"LinkedIn:\s*(https?://\S+)", app_text)
    if not li:
        die("profile/applicant.md has no LinkedIn line")
    crit = (v / "profile" / "criteria.yaml").read_text()
    sal = crit.split("salary:", 1)[-1].split("\n\n")[0]
    target, thr, pct = scalar(sal, "target_ask"), scalar(sal, "threshold"), scalar(sal, "percent_of_range")
    if None in (target, thr, pct):
        die("profile/criteria.yaml salary needs target_ask, threshold and percent_of_range")
    b = band(fm_get(post_fm, "salary"))
    from_text = ""
    if not b:  # salary field blank: fall back to a dollar range in the posting text
        t = pay_band.band_in_text(post_body)
        if t:
            b, from_text = t[:2], " Read from the posting text; the salary field is blank."
    note = None
    if not b:
        number = target
        note = "No posted band, so the target ask. No range math."
    else:
        lo, hi = b
        if hi < thr:
            number = hi
        else:
            number = max(lo + pct / 100 * (hi - lo), thr)
        number = int(number / 1000 + 0.5) * 1000
        if hi > lo:
            up = (number - lo) / (hi - lo) * 100
            note = f"Posted range ${lo:,.0f} to ${hi:,.0f}. ${number:,.0f} is {up:.0f}% up the band, ${hi - number:,.0f} under the top."
        else:
            note = f"Posted figure ${hi:,.0f}. No range math."
        note += from_text
    number = int(number)
    url = fm_get(post_fm, "url")
    if a.json:  # for the Mac app's to-do details: absolute paths, nothing copied
        files = {}
        for base in ("resume", "cover-letter"):
            md, pdf = d / f"{base}.md", packet_pdf(d, base)
            files[base] = {"md": str(md.resolve()) if md.is_file() else None, "pdf": str(pdf.resolve()) if md.is_file() and pdf.is_file() else None}
        print(json.dumps({"folder": str(d.resolve()), "resume": files["resume"], "cover_letter": files["cover-letter"],
                          "posting": url or None, "linkedin": li.group(1),
                          "salary_line": f"${number:,} base, flexible on total compensation and benefits.",
                          "salary_note": note, "number": number}, ensure_ascii=False))
        return
    out, attach = [], []
    lib = Path(a.library) if a.library else None
    root = a.folder_root.rstrip("/") if a.folder_root else str(v.resolve())
    out.append(f"Folder: {root}/{rel}/")
    if lib:
        lib.mkdir(parents=True, exist_ok=True)
    for label, base in (("Resume", "resume"), ("Cover letter", "cover-letter")):
        if not (d / f"{base}.md").is_file():
            out.append(f"{label}: none")
            continue
        pdf = packet_pdf(d, base)
        ups = pdf.name != f"{base}.pdf"
        if not lib:
            parts = [f"[PDF]({rel}/{pdf.name})" if pdf.is_file() else "PDF missing", f"[MD]({rel}/{base}.md)"]
            out.append(f"{label}: " + " | ".join(parts))
            continue
        if pdf.is_file():
            shutil.copyfile(pdf, lib / pdf.name)
            attach.append(lib / pdf.name)
        else:
            out.append(f"{label}: PDF missing. Rebuild it with build-pdf.")
        md = lib / (pdf.stem + ".md" if ups else f"{base}.md")
        shutil.copyfile(d / f"{base}.md", md)
        attach.append(md)
    out += [f"Posting: {url or 'no live URL on the posting note'}", f"LinkedIn: {li.group(1)}",
            f'Salary line: "${number:,} base, flexible on total compensation and benefits."', note, f"Bare number: {number}"]
    print("\n".join(out))
    if attach:
        print("\nAttach as file cards:\n" + "\n".join(str(x) for x in attach))
    print(f"\nIf the PDFs are missing, rebuild them from the markdown: build-pdf/scripts/build_pdf.py all --vault {v} {rel}", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c, u, l, k, x, r, w = (sub.add_parser(y) for y in ("create", "update", "list", "check", "discard", "ready", "wrapup"))
    for s in (c, u, l, k, x, r, w):
        s.add_argument("--vault", required=True)
    c.add_argument("--key")
    c.add_argument("--note")
    c.add_argument("--date")
    u.add_argument("--app", required=True)
    u.add_argument("--status")
    u.add_argument("--date")
    u.add_argument("--applied")
    u.add_argument("--next-step", dest="next_step")
    u.add_argument("--next-step-date", dest="next_step_date")
    u.add_argument("--clear-next-step", action="store_true", dest="clear_next_step")
    u.add_argument("--contact", action="append")
    u.add_argument("--event")
    for s in (r, w):
        s.add_argument("--app", required=True)
    r.add_argument("--date")
    w.add_argument("--folder-root", dest="folder_root",
                   help="the vault's path on the applicant's computer, for the Folder line; default: this vault's path")
    w.add_argument("--json", action="store_true", help="print the block as JSON with absolute paths (the Mac app's to-do details)")
    w.add_argument("--library", help="copy PDFs and MDs here and link to them, e.g. /mnt/project-files/pdfs/<folder>")
    x.add_argument("--app", required=True)
    x.add_argument("--date")
    x.add_argument("--reason")
    for s in (c, u, x, r):
        s.add_argument("--dry-run", action="store_true", dest="dry_run")
    l.add_argument("--status")
    l.add_argument("--open", action="store_true")
    l.add_argument("--due")
    n = ap.parse_args()
    if not (Path(n.vault) / "profile").is_dir():
        die(f"{n.vault}/profile is missing", 1)
    if n.cmd == "create" and not (n.key or n.note):
        die("give --key or --note")
    {"create": create, "update": update, "discard": discard, "ready": ready, "wrapup": wrapup, "list": lst, "check": check}[n.cmd](n)


if __name__ == "__main__":
    main()
