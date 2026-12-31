#!/usr/bin/env python3
"""setup-profile helper. Python 3.10+, needs PyYAML.

  init  --vault V [--dry-run]   create the vault skeleton from the templates; never overwrites
  check --vault V [--strict]    validate profile/ and report what is unfilled or inconsistent

Exit codes: 0 ok, 1 problems found, 2 missing vault or file.
"""
import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.exit("setup_profile.py needs PyYAML (pip install pyyaml)")

SKILL = Path(__file__).resolve().parent.parent
TEMPLATES = SKILL / "references" / "templates"
CHECK_RESUME = SKILL.parent / "check-resume" / "scripts" / "check_resume.py"

DIRS = [
    "postings/inbox", "postings/shortlist", "postings/ledger", "postings/runs",
    "applications", "reviews", "prep-materials", "linkedin", "communication", "tracking/mail-checks",
]
REQUIRED = ["applicant.md", "career-narrative.md", "criteria.yaml", "searches.yaml",
            "portals.yaml", "skills.yaml", "resume-em.md", "bullet-bank.md", "summary-bank.md"]
OPTIONAL = ["resume-ic.md", "career-index.md", "companies.yaml", "application-answers.md", "coaching-notes.md", "ranking-rubric.md"]
PORTALS = {"greenhouse", "lever", "ashby", "sweep", "ats_search", "aggregator", "indeed_connector"}
PROVIDERS = {"jsearch", "jobspipe"}
TODO = re.compile(r"\bTODO\b")
CONTACT = ["Name", "Email for applications", "Phone"]


def targets():
    """(template path, vault-relative path) for every file init creates."""
    for f in sorted(TEMPLATES.rglob("*")):
        if f.is_file():
            rel = f.relative_to(TEMPLATES)
            yield f, Path(".gitignore") if str(rel) == "gitignore" else rel


def init(a):
    v = Path(a.vault)
    v.mkdir(parents=True, exist_ok=True)
    made, kept = [], []
    for src, rel in targets():
        dst = v / rel
        if dst.exists():
            kept.append(str(rel))
            continue
        made.append(str(rel))
        if not a.dry_run:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
    for d in DIRS:
        keep = v / d / ".gitkeep"
        if not keep.exists() and not any((v / d).glob("*") if (v / d).is_dir() else []):
            made.append(f"{d}/.gitkeep")
            if not a.dry_run:
                keep.parent.mkdir(parents=True, exist_ok=True)
                keep.touch()
    verb = "would create" if a.dry_run else "created"
    print(f"{verb} {len(made)} files; {len(kept)} already existed and were left alone")
    for m in made:
        print(f"  + {m}")
    for k in kept:
        print(f"  = {k}")
    print("next: fill the profile with the applicant (SKILL.md interview), then run check")
    return 0


class Report:
    def __init__(self):
        self.errors, self.warns, self.info = [], [], []

    def err(self, m):
        self.errors.append(m)

    def warn(self, m):
        self.warns.append(m)


def load_yaml(p, r):
    try:
        d = yaml.safe_load(p.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        r.err(f"profile/{p.name}: not valid YAML: {str(e).splitlines()[0]}")
        return None
    if not isinstance(d, dict):
        r.err(f"profile/{p.name}: must be a mapping")
        return None
    return d


def is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def check_applicant(text, r):
    for label in CONTACT:
        m = re.search(rf"^- {re.escape(label)}:[ \t]*(.*)$", text, re.M)
        if not m or not m.group(1).strip() or TODO.search(m.group(1)):
            r.err(f"profile/applicant.md: '- {label}:' is empty")
    if not re.search(r"^## Job mail\s*$", text, re.M):
        r.warn("profile/applicant.md: no '## Job mail' section; mail-check needs a Gmail query")
    if not re.search(r"^## Resume checks\s*$", text, re.M):
        r.warn("profile/applicant.md: no '## Resume checks' section; check-resume skips those rules")
    if not re.search(r"^## Letter checks\s*$", text, re.M):
        r.warn("profile/applicant.md: no '## Letter checks' section; cover-letter skips those rules")


def check_criteria(d, r):
    if not is_int(d.get("criteria_v")):
        r.err("profile/criteria.yaml: criteria_v must be an integer")
    s = d.get("salary")
    if not isinstance(s, dict):
        r.err("profile/criteria.yaml: salary section is missing")
        return
    for k in ("target_ask", "threshold"):
        if not is_int(s.get(k)) or s[k] <= 0:
            r.err(f"profile/criteria.yaml: salary.{k} must be a positive whole number")
    p = s.get("percent_of_range")
    if not is_int(p) or not 0 <= p <= 100:
        r.err("profile/criteria.yaml: salary.percent_of_range must be 0 to 100")
    if is_int(s.get("target_ask")) and is_int(s.get("threshold")) and s["threshold"] > s["target_ask"]:
        r.err("profile/criteria.yaml: salary.threshold is above salary.target_ask")
    if s.get("basis") not in ("base", "total"):
        r.err("profile/criteria.yaml: salary.basis must be base or total")
    if s.get("walk_away") is None:
        r.warn("profile/criteria.yaml: no salary.walk_away; offer review has no floor to protect")
    elif not is_int(s["walk_away"]):
        r.err("profile/criteria.yaml: salary.walk_away must be a whole number")
    elif is_int(s.get("threshold")) and s["walk_away"] > s["threshold"]:
        r.warn("profile/criteria.yaml: salary.walk_away is above salary.threshold")
    ov = d.get("scoring_overrides")
    if ov is not None and not isinstance(ov, dict):
        r.err("profile/criteria.yaml: scoring_overrides must be a mapping")
    elif isinstance(ov, dict) and "weights" in ov:
        w = ov["weights"]
        if not isinstance(w, dict) or abs(sum(x for x in w.values() if isinstance(x, (int, float))) - 1.0) > 1e-6:
            r.err("profile/criteria.yaml: scoring_overrides.weights must sum to 1.0")


def check_searches(d, r):
    tracks = d.get("tracks")
    if not isinstance(tracks, dict) or not tracks:
        r.err("profile/searches.yaml: tracks is empty")
    else:
        for name, t in tracks.items():
            if isinstance(t, dict) and not isinstance(t.get("titles_drop_soft", []), list):
                r.err(f"profile/searches.yaml: track {name} titles_drop_soft must be a list")
            tm = t.get("title_match") if isinstance(t, dict) else None
            if tm is not None:
                if not isinstance(tm, dict):
                    r.err(f"profile/searches.yaml: track {name} title_match must be a mapping")
                else:
                    for k in ("levels", "roles", "exclude", "search"):
                        if not isinstance(tm.get(k, []), list):
                            r.err(f"profile/searches.yaml: track {name} title_match.{k} must be a list")
                    if not tm.get("levels") or not (tm.get("roles") or tm.get("bare")):
                        r.err(f"profile/searches.yaml: track {name} title_match needs levels and roles (or bare: true)")
            keep = t.get("titles_keep") if isinstance(t, dict) else None
            if not keep or not isinstance(keep, list):
                r.err(f"profile/searches.yaml: track {name} has no titles_keep")
    loc = d.get("locations")
    if not isinstance(loc, dict) or not loc.get("countries"):
        r.err("profile/searches.yaml: locations.countries is empty")
    elif not loc.get("remote") and not loc.get("onsite"):
        r.err("profile/searches.yaml: locations allows neither remote nor any onsite city")
    if not is_int(d.get("max_age_days")) or d["max_age_days"] <= 0:
        r.err("profile/searches.yaml: max_age_days must be a positive whole number")
    pay = d.get("pay") or {}
    if pay.get("min_base_usd") is not None and not is_int(pay["min_base_usd"]):
        r.err("profile/searches.yaml: pay.min_base_usd must be a whole number or null")


def check_portals(d, r):
    ports = d.get("portals")
    if not isinstance(ports, dict):
        r.err("profile/portals.yaml: portals is missing")
        return
    for name, p in ports.items():
        if name not in PORTALS:
            r.err(f"profile/portals.yaml: unknown portal {name}")
        elif not isinstance(p, dict) or not isinstance(p.get("enabled"), bool):
            r.err(f"profile/portals.yaml: {name}.enabled must be true or false")
    ag = ports.get("aggregator") or {}
    if ag.get("enabled") and ag.get("provider") not in PROVIDERS:
        r.err("profile/portals.yaml: aggregator.provider must be jsearch or jobspipe")
    ats = [ports.get(n) or {} for n in ("greenhouse", "lever", "ashby")]
    sw = ports.get("sweep") or {}
    if not isinstance(sw.get("exclude_companies", []), list):
        r.err("profile/portals.yaml: sweep.exclude_companies must be a list")
    if sw.get("relocation", "keep") not in ("keep", "preferred_only"):
        r.err("profile/portals.yaml: sweep.relocation must be keep or preferred_only")
    if (not any(p.get("enabled") and p.get("boards") for p in ats) and not (ports.get("ats_search") or {}).get("enabled")
            and not sw.get("enabled")):
        r.warn("profile/portals.yaml: no ATS board and no ATS search; find-postings will find nothing")


def check_companies(d, r):
    for name, e in (d.get("companies") or {}).items():
        if not isinstance(e, dict) or e.get("type") not in ("tech", "non_tech"):
            r.err(f"profile/companies.yaml: {name}: type must be tech or non_tech")


def check_skills(d, r):
    skills = d.get("skills")
    if not isinstance(skills, dict) or not skills:
        r.err("profile/skills.yaml: rate at least one technology under skills:")
        return
    seen = {}
    for name, e in skills.items():
        if not isinstance(e, dict) or e.get("level") not in ("strong", "some", "none") or e.get("kind") not in ("language", "platform"):
            r.err(f"profile/skills.yaml: {name}: needs level strong, some or none and kind language or platform")
            continue
        for n in [name] + list(e.get("aliases") or []):
            k = str(n).strip().lower()
            if k in seen and seen[k] != name:
                r.err(f"profile/skills.yaml: {n} names both {seen[k]} and {name}")
            seen[k] = name


def check_narrative(text, r):
    heads = re.split(r"^### ", text, flags=re.M)[1:]
    if not heads:
        r.err("profile/career-narrative.md: no '###' sections")
        return
    def mark(h):
        body = h.split("\n", 1)[1] if "\n" in h else ""
        if re.search(r"\*\*Open\b", body):
            return "Open"
        return "Locked" if re.search(r"\*\*Locked\b", body) else None
    marks = [mark(h) for h in heads]
    for h, m in zip(heads, marks):
        if m is None:
            r.err(f"profile/career-narrative.md: section '{h.splitlines()[0]}' is not marked Locked or Open")
    r.info.append(f"career narrative: {len(marks)} sections, {marks.count("Open")} with an Open item")


def check_index(narr, idx, r):
    heads = [h.strip() for h in re.findall(r"^### (.+)$", narr, re.M)]
    for h in heads:
        if h not in idx:
            r.warn(f"profile/career-index.md: no row for narrative heading '{h}'")


def scan_walk_away(vault, value, r):
    pats = [re.compile(rf"(?<![\d,.]){re.escape(f'{value:,}')}(?![\d,])"),
            re.compile(rf"(?<![\d,.]){value}(?![\d,])")]
    if value >= 1000 and value % 1000 == 0:
        pats.append(re.compile(rf"(?<![\d,.$]){value // 1000}k\b", re.I))
    for f in vault.rglob("*"):
        rel = f.relative_to(vault)
        if (not f.is_file() or rel.parts[0] in ("profile", ".git", ".obsidian")
                or f.suffix not in (".md", ".yaml", ".yml", ".json", ".jsonl", ".txt")):
            continue
        try:
            t = f.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if any(p.search(t) for p in pats):
            r.warn(f"{rel}: holds a number equal to the walk-away figure; confirm it is posted pay, not the walk-away")


def run_check_resume(vault, base, r):
    p = subprocess.run([sys.executable, str(CHECK_RESUME), "--vault", str(vault), str(vault / "profile" / base)],
                       capture_output=True, text=True)
    if p.returncode != 0:
        lines = [l for l in p.stdout.splitlines() if l.strip()][:6]
        r.err(f"profile/{base}: check-resume failed: " + " | ".join(lines))


def check(a):
    vault = Path(a.vault)
    prof = vault / "profile"
    if not prof.is_dir():
        print(f"missing vault folder: {prof} (run init first)")
        return 2
    r = Report()
    for f in REQUIRED:
        if not (prof / f).is_file():
            r.err(f"missing profile/{f}")
    for f in OPTIONAL:
        if not (prof / f).is_file():
            r.warn(f"no profile/{f} (optional)")
    todo_files = set()
    for f in sorted(prof.glob("*")):
        if f.is_file() and f.suffix in (".md", ".yaml", ".yml"):
            n = sum(1 for line in f.read_text(encoding="utf-8").splitlines() if TODO.search(line))
            if n:
                todo_files.add(f.name)
                r.err(f"profile/{f.name}: {n} line(s) still say TODO")
    txt = lambda n: (prof / n).read_text(encoding="utf-8") if (prof / n).is_file() else None
    if txt("applicant.md"):
        check_applicant(txt("applicant.md"), r)
    crit = None
    for name, fn in (("criteria.yaml", check_criteria), ("searches.yaml", check_searches),
                     ("portals.yaml", check_portals), ("companies.yaml", check_companies),
                     ("skills.yaml", check_skills)):
        if (prof / name).is_file():
            d = load_yaml(prof / name, r)
            if d is not None:
                fn(d, r)
                if name == "criteria.yaml":
                    crit = d
    if txt("career-narrative.md"):
        check_narrative(txt("career-narrative.md"), r)
        if txt("career-index.md"):
            check_index(txt("career-narrative.md"), txt("career-index.md"), r)
    for base in ("resume-em.md", "resume-ic.md"):
        if (prof / base).is_file() and not {base, "bullet-bank.md", "summary-bank.md", "applicant.md"} & todo_files:
            if CHECK_RESUME.is_file():
                run_check_resume(vault, base, r)
            else:
                r.err("check-resume skill is missing from the plugin")
        elif (prof / base).is_file():
            r.warn(f"profile/{base}: check-resume skipped until the TODO lines are filled")
    wa = ((crit or {}).get("salary") or {}).get("walk_away")
    if is_int(wa):
        scan_walk_away(vault, wa, r)
    for i in r.info:
        print(i)
    for w in r.warns:
        print(f"! {w}")
    for e in r.errors:
        print(f"x {e}")
    bad = len(r.errors) + (len(r.warns) if a.strict else 0)
    print(f"{len(r.errors)} problems, {len(r.warns)} warnings")
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init")
    i.add_argument("--vault", required=True)
    i.add_argument("--dry-run", action="store_true")
    c = sub.add_parser("check")
    c.add_argument("--vault", required=True)
    c.add_argument("--strict", action="store_true", help="warnings fail too")
    a = ap.parse_args(argv)
    return init(a) if a.cmd == "init" else check(a)


if __name__ == "__main__":
    sys.exit(main())
