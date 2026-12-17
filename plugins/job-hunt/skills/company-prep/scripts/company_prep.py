#!/usr/bin/env python3
"""Inputs and checks for interview prep files. Standard library only.

  company_prep.py inputs --vault V --app applications/YYYY-MM/<company>-<role>
  company_prep.py check  --vault V --app applications/YYYY-MM/<company>-<role>

inputs lists what exists for the application and which story files the vault holds.
check reads company-cheat-sheet.md and talking-points.md in the application folder, plus
the posting, application note and profile. Neither writes anything.
Exit 0 pass, 1 fail, 2 missing file. Nothing here sends or fetches anything.
"""
import argparse
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE / "check-resume" / "scripts"))
sys.path.insert(0, str(HERE / "cover-letter" / "scripts"))
import resume_lib as R  # noqa: E402
import cover_letter as C  # noqa: E402

CHEAT_SECTIONS = ("company", "products", "recent news", "people")
BLOCKED_HOSTS = ("linkedin.com", "indeed.com", "myworkdayjobs.com", "myworkday.com", "workday.com")
SRC = re.compile(r"\bSource:\s*(https?://\S+)\s*$")
DATE = re.compile(r"\b\d{4}-\d{2}(-\d{2})?\b")
FILLER = ["passionate about", "great fit", "leverage my skills", "hit the ground running", "drive results", "synergies"]
OPEN_STATUSES = ("draft", "ready", "applied", "screening", "interviewing", "offer")
URLS = re.compile(r"https?://\S+")


def sections(body):
    out, cur = {}, None
    for line in body.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            cur = m.group(1).lower()
            out[cur] = []
        elif cur is not None:
            out[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def bullets(text):
    return [l.strip()[2:].strip() for l in text.splitlines() if l.strip().startswith("- ")]


def narrative_sections(vault):
    """heading (normalized lower) -> set of marks found in the section."""
    try:
        t = R.read(vault, "career-narrative.md")
    except R.VaultError:
        return {}
    out = {}
    for s in re.split(r"^(?=#{1,4} )", t, flags=re.M):
        m = re.match(r"^#{1,4}\s+(.+)", s)
        if m:
            out[R.norm(m.group(1)).lower()] = set(re.findall(r"\*\*(Locked|Open)\b", s))
    return out


def style(label, text, vault, fails, rl, extra):
    plain = URLS.sub("", text)
    if "—" in plain or "–" in plain:
        fails.append(f"{label}: no em or en dashes.")
    if re.search(r"\([^)]*\)", plain):
        fails.append(f"{label}: no parentheticals.")
    low = R.norm(plain).lower()
    for w in [*FILLER, *[b.lower() for b in R.BANNED_WORDS]]:
        if re.search(rf"\b{re.escape(w)}\b", low):
            fails.append(f"{label}: banned word or phrase '{w}'.")
    for ph in extra + rl["banned"]:
        if ph.lower() in low:
            fails.append(f"{label}: applicant-banned phrase '{ph}'.")
    for emp in rl["off"]:
        if emp.lower() in low:
            fails.append(f"{label}: employer kept off applications: '{emp}'.")
    wa = C.walk_away(vault)
    if wa and wa in re.sub(r"[,$]", "", text):
        fails.append(f"{label}: the private walk-away figure appears.")


def check_source(label, line, fails):
    m = SRC.search(line)
    if not m:
        fails.append(f"{label}: each bullet must end with 'Source: <https URL>'. Bullet: '{line[:60]}'")
        return
    host = (urlparse(m.group(1)).hostname or "").lower()
    if not host or any(host == h or host.endswith("." + h) for h in BLOCKED_HOSTS):
        fails.append(f"{label}: source host '{host}' is not allowed. Never use LinkedIn, Indeed or Workday pages.")


def check_cheat(vault, app, appfm, rl, extra):
    fails, warns = [], []
    text = C.load(app / "company-cheat-sheet.md", "company-cheat-sheet.md")
    fm, body = C.frontmatter(text)
    for k in ("company", "role", "built"):
        if not fm.get(k):
            fails.append(f"cheat sheet frontmatter needs '{k}'.")
    if fm.get("built") and not re.match(r"^\d{4}-\d{2}-\d{2}$", fm["built"]):
        fails.append("cheat sheet 'built' must be YYYY-MM-DD.")
    if fm.get("company") and appfm.get("company") and fm["company"].lower() != appfm["company"].lower():
        fails.append(f"cheat sheet company '{fm['company']}' differs from application.md '{appfm['company']}'.")
    sec = sections(body)
    for name in CHEAT_SECTIONS:
        items = bullets(sec.get(name, ""))
        if name not in sec:
            fails.append(f"cheat sheet needs a '## {name.title()}' section.")
            continue
        if not items:
            fails.append(f"cheat sheet '## {name.title()}' has no bullets. If nothing public was found, write one bullet that says so with the search source.")
        for b in items:
            check_source(f"cheat sheet {name}", b, fails)
            if name == "recent news" and not DATE.search(b):
                fails.append(f"cheat sheet recent news: each bullet needs a date (YYYY-MM or YYYY-MM-DD). Bullet: '{b[:60]}'")
    if "recent news" in sec:
        t0 = date.today()
        cutoff = f"{t0.year - 1}-{t0.month:02d}"
        for b in bullets(sec["recent news"]):
            m = DATE.search(b)
            if m and m.group(0)[:7] < cutoff:
                warns.append(f"News item dated {m.group(0)} is more than a year old. Mark it as background.")
    style("cheat sheet", text, vault, fails, rl, extra)
    return fails, warns, text


def check_points(vault, app, appfm, rl, extra, cheat, posting):
    fails, warns = [], []
    text = C.load(app / "talking-points.md", "talking-points.md")
    fm, body = C.frontmatter(text)
    for k in ("company", "role", "built"):
        if not fm.get(k):
            fails.append(f"talking points frontmatter needs '{k}'.")
    if fm.get("company") and appfm.get("company") and fm["company"].lower() != appfm["company"].lower():
        fails.append(f"talking points company '{fm['company']}' differs from application.md '{appfm['company']}'.")
    sec = sections(body)
    key = next((k for k in sec if k.startswith("their needs")), None)
    if not key:
        fails.append("talking points need a '## Their needs and my proof' section with a table.")
    else:
        rows = [C.split_row(l) for l in sec[key].splitlines() if l.startswith("|") and not re.match(r"^\|[\s:|-]+\|?$", l)]
        if not rows or [c.lower() for c in rows[0]] != ["their need", "proof", "source", "why it matters"]:
            fails.append("proof table header must be: | Their need | Proof | Source | Why it matters |")
        else:
            rows = rows[1:]
            if len(rows) < 3:
                fails.append(f"proof table has {len(rows)} rows. Use at least three of their needs.")
            heads = narrative_sections(vault)
            corpus = C.record_corpus(vault)
            for i, r in enumerate(rows, 1):
                if len(r) != 4 or not all(r):
                    fails.append(f"proof row {i} needs four filled cells.")
                    continue
                need, proof, source, why = r
                kind, _, ref = source.partition(":")
                kind, ref = kind.strip().lower(), ref.strip()
                story_text = ""
                if kind == "narrative":
                    marks = heads.get(R.norm(ref).lower())
                    if marks is None:
                        fails.append(f"proof row {i}: narrative heading '{ref}' not found in profile/career-narrative.md.")
                    elif "Locked" not in marks:
                        fails.append(f"proof row {i}: narrative section '{ref}' is not marked Locked. An Open section is not ready for an interview answer.")
                    elif "Open" in marks:
                        warns.append(f"proof row {i}: '{ref}' also holds Open material. Say only the Locked part.")
                elif kind == "story":
                    p = Path(vault) / "prep-materials" / ref
                    if not ref or not p.is_file() or ".." in Path(ref).parts:
                        fails.append(f"proof row {i}: story file 'prep-materials/{ref}' does not exist.")
                    else:
                        story_text = R.norm(p.read_text(encoding="utf-8"))
                else:
                    fails.append(f"proof row {i}: source must start with 'narrative:' or 'story:'.")
                for tok in sorted(set(C.NUM.findall(proof))):
                    t = tok.strip(".,")
                    if t and t not in corpus and t not in story_text and t not in posting:
                        fails.append(f"proof row {i}: number '{t}' is not in the record, the story file or the posting. Never add a metric.")
                need_words = {w for w in re.findall(r"[a-z]{5,}", need.lower())}
                if need_words and not need_words & set(re.findall(r"[a-z]{5,}", (posting + cheat).lower())):
                    warns.append(f"proof row {i}: the need '{need[:40]}' shares no word with the posting or cheat sheet.")
    qs = bullets(sec.get("questions to ask", ""))
    if "questions to ask" not in sec:
        fails.append("talking points need a '## Questions to ask' section.")
    else:
        if len(qs) < 3:
            fails.append(f"'Questions to ask' has {len(qs)} bullets. Use three to six.")
        if len(qs) > 6:
            warns.append(f"'Questions to ask' has {len(qs)} bullets. Pick the best six.")
        for q in qs:
            if not q.endswith("?"):
                fails.append(f"'Questions to ask': each bullet is one question ending in '?'. Bullet: '{q[:60]}'")
    if not bullets(sec.get("claims to avoid", "")):
        fails.append("talking points need a '## Claims to avoid' section with at least one bullet. Take it from the narrative's 'may not say' lines.")
    style("talking points", text, vault, fails, rl, extra)
    return fails, warns


def check_all(vault, app):
    app = Path(app) if Path(app).is_absolute() else Path(vault) / app
    appnote = C.load(app / "application.md", "application.md")
    posting = C.load(app / "posting.md", "posting.md")
    afm, _ = C.frontmatter(appnote)
    rl = R.rules(vault)
    extra, _ = C.letter_rules(vault)
    f1, w1, cheat = check_cheat(vault, app, afm, rl, extra)
    f2, w2 = check_points(vault, app, afm, rl, extra, cheat, posting)
    warns = w1 + w2
    st = afm.get("status", "")
    if st in ("rejected", "withdrawn"):
        warns.append(f"application status is {st}. Prep is for a live interview.")
    elif st in ("draft", "ready"):
        warns.append(f"status is {st}. Prep is built when an interview comes up.")
    return f1 + f2, warns


def cmd_check(a):
    try:
        fails, warns = check_all(a.vault, a.app)
    except R.VaultError as e:
        print(f"ERROR {e}")
        return 2
    print(f"{'FAIL' if fails else 'PASS'}  {a.app}")
    for m in fails:
        print(f"  - {m}")
    for m in warns:
        print(f"  ! {m}")
    if not fails:
        print("  Sources, proof table, questions and style are in order. Nothing was sent.")
    return 1 if fails else 0


def cmd_inputs(a):
    vault = Path(a.vault)
    app = Path(a.app) if Path(a.app).is_absolute() else vault / a.app
    try:
        afm, _ = C.frontmatter(C.load(app / "application.md", "application.md"))
        C.load(app / "posting.md", "posting.md")
    except R.VaultError as e:
        print(f"ERROR {e}")
        return 2
    print(f"{afm.get('company')} | {afm.get('role')} | status {afm.get('status')} | next {afm.get('next_step') or 'none'} {afm.get('next_step_date') or ''}".rstrip())
    for f in ("posting.md", "resume.md", "cover-letter.md", "contact.md", "company-cheat-sheet.md", "talking-points.md"):
        print(f"{'yes' if (app / f).is_file() else 'no ':3} {f}")
    pm = vault / "prep-materials"
    files = sorted(p.relative_to(pm).as_posix() for p in pm.rglob("*.md")) if pm.is_dir() else []
    print(f"prep-materials markdown files ({len(files)}):")
    for f in files:
        print(f"  {f}")
    heads = narrative_sections(vault)
    print(f"narrative sections: {len(heads)}, Locked {sum('Locked' in m for m in heads.values())}, Open only {sum(m == {'Open'} for m in heads.values())}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("inputs", "check"):
        p = sub.add_parser(n)
        p.add_argument("--vault", required=True)
        p.add_argument("--app", required=True, help="application folder, relative to the vault")
    a = ap.parse_args(argv)
    return {"inputs": cmd_inputs, "check": cmd_check}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
