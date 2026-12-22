#!/usr/bin/env python3
"""Assemble a tailored resume from a base and the approved banks, then check it.

  tailor_resume.py inventory --vault V --base em|ic     base annotated with fact and slot IDs
  tailor_resume.py bank --vault V [--kind bullets|summary] [--match TEXT]
                                                         every ID, use number, use and wording
  tailor_resume.py build --vault V --plan plan.json --out resume.md

The plan holds choices only, never wording. Every sentence and bullet comes from the base or
a bank, word for word, so the agent cannot introduce new text here. See references/plan.md.
Exit 0 on a passing build, 1 when the check fails, 2 on a bad plan or a missing vault file.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "check-resume" / "scripts"))
import resume_lib as R  # noqa: E402


class PlanError(Exception):
    pass


def split_ref(ref):
    sid, _, n = ref.partition(":")
    return sid.strip(), (int(n) if n else 1)


def expand(bank, ref, what):
    """A ref 'id' or 'id:N' (N is the 1-based use number) -> the use's quoted lines."""
    sid, n = split_ref(ref)
    if sid not in bank:
        raise PlanError(f"{what}: unknown ID '{sid}'")
    uses = bank[sid]["uses"]
    if not 1 <= n <= len(uses):
        raise PlanError(f"{what}: '{sid}' has {len(uses)} use(s), not {n}")
    return list(uses[n - 1]["lines"])


def base_parts(vault, base):
    fn = R.BASES.get(base)
    if not fn:
        raise PlanError(f"base must be one of {sorted(R.BASES)}")
    text = R.read(vault, fn)
    pt = R.parse(text)
    return text, pt


def inventory(vault, base):
    text, pt = base_parts(vault, base)
    bids = R.id_index(R.read_bank(vault, "bullet-bank.md"))
    sids = R.id_index(R.read_bank(vault, "summary-bank.md"))

    def tag(ids, t):
        hit = ids.get(R.norm(t))
        return f"{hit[0]}:{hit[1] + 1}" if hit else None

    out = {"base": base, "header": [l for _, l in pt["header"]], "summary": [], "skills": [l for _, l in pt["skills"]], "jobs": []}
    for _, line in pt["summary"]:
        out["summary"].append([{"text": s, "ref": tag(sids, s)} for s in R.sentences(line)])
    for j in R.jobs(text):
        out["jobs"].append({"heading": j["heading"], "dates": j["dates"], "title": j["title"],
                            "bullets": [{"text": b, "ref": tag(bids, b)} for b in j["bullets"]]})
    out["education"] = [l for _, l in pt["education"]]
    return out


def bank_listing(vault, kind, match):
    res = {}
    for k, fn in (("bullets", "bullet-bank.md"), ("summary", "summary-bank.md")):
        if kind and kind != k:
            continue
        for sid, e in R.read_bank(vault, fn).items():
            uses = [{"use": i + 1, "label": u["label"], "lines": u["lines"]} for i, u in enumerate(e["uses"])]
            if match and match.lower() not in json.dumps(uses).lower() and match.lower() not in sid:
                continue
            res[sid] = {"kind": k, "avoid": sorted(e["avoid"]), "requires": e["requires"], "uses": uses}
    return res


def bold_once(line, phrase, where):
    if line.count(phrase) != 1:
        raise PlanError(f"{where}: bold phrase '{phrase}' must appear exactly once in the bullet, found {line.count(phrase)}")
    return line.replace(phrase, f"**{phrase}**", 1)


def build(vault, plan):
    base = plan.get("base")
    text, pt = base_parts(vault, base)
    bb, sb = R.read_bank(vault, "bullet-bank.md"), R.read_bank(vault, "summary-bank.md")
    bids = R.id_index(bb)
    head = [l for _, l in pt["header"]]
    if len(head) < 3:
        raise PlanError("the base header needs name, title and contact lines")
    title = plan.get("title") or head[1]
    if "\n" in title or title.startswith("#"):
        raise PlanError("title must be one plain line")

    if "summary" in plan:
        paras = []
        for i, para in enumerate(plan["summary"], 1):
            paras.append(" ".join(l for ref in para for l in expand(sb, ref, f"summary paragraph {i}")))
    else:
        paras = [l for _, l in pt["summary"]]

    if "skills" in plan:
        skills, loose = [], []
        for g in plan["skills"]:
            label = None
            if isinstance(g, dict):
                label, g = (g.get("label") or "").strip(), g.get("terms", [])
                if not label:
                    raise PlanError("a labeled skills group needs a label")
            g = [t.strip() for t in g if t.strip()]
            if not g:
                raise PlanError("a skills group is empty")
            sentence = g[0] + "." if len(g) == 1 else (" and ".join(g) if len(g) == 2 else ", ".join(g[:-1]) + ", and " + g[-1]) + "."
            if label is None:
                loose.append(sentence)
                continue
            if loose:
                skills.append(" ".join(loose)); loose = []
            if re.match(r"[a-z][a-z]", sentence):
                sentence = sentence[0].upper() + sentence[1:]
            skills.append(f"{label}: {sentence}")
        if loose:
            skills.append(" ".join(loose))
    else:
        skills = [l for _, l in pt["skills"]]

    base_jobs = R.jobs(text)
    overrides = {}
    for jb in plan.get("jobs", []):
        hits = [i for i, j in enumerate(base_jobs) if jb["match"] in j["title"] and (not jb.get("company") or jb["company"] in j["heading"])]
        if len(hits) != 1:
            raise PlanError(f"job match '{jb['match']}' hits {len(hits)} jobs on the base. Add company or a longer match")
        overrides[hits[0]] = jb
    bold = plan.get("bold", {})
    used_bold = set()
    out_jobs = []
    for i, j in enumerate(base_jobs):
        if i in overrides:
            bl = []
            for ref in overrides[i]["bullets"]:
                bl += [("- " + l) for l in expand(bb, ref, f"job '{overrides[i]['match']}'")]
        else:
            bl = ["- " + b for b in j["bullets"]]
        final = []
        for b in bl:
            hit = bids.get(R.norm(b[2:]))
            if hit and hit[0] in bold:
                b = bold_once(b, bold[hit[0]], hit[0])
                used_bold.add(hit[0])
            final.append(b)
        out_jobs.append((j, final))
    for k in bold:
        if k not in used_bold:
            raise PlanError(f"bold key '{k}' matches no bullet on the resume")

    md = [head[0], "", title, "", head[2], "", "## Summary", ""]
    for p in paras:
        md += [p, ""]
    md += ["## Skills", ""] + [s for s in skills] + ["", "## Experience", ""]
    for j, bl in out_jobs:
        md += [j["heading"], "", j["dates"], "", j["title"], ""] + bl + [""]
    md += ["## Education", ""] + [l for _, l in pt["education"]]
    return "\n".join(md).rstrip() + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("inventory"); a.add_argument("--vault", required=True); a.add_argument("--base", required=True)
    b = sub.add_parser("bank"); b.add_argument("--vault", required=True); b.add_argument("--kind", choices=["bullets", "summary"]); b.add_argument("--match")
    c = sub.add_parser("build"); c.add_argument("--vault", required=True); c.add_argument("--plan", required=True); c.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "inventory":
            print(json.dumps(inventory(args.vault, args.base), indent=1, ensure_ascii=False))
            return 0
        if args.cmd == "bank":
            print(json.dumps(bank_listing(args.vault, args.kind, args.match), indent=1, ensure_ascii=False))
            return 0
        plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
        md = build(args.vault, plan)
    except (R.VaultError, PlanError, json.JSONDecodeError, KeyError) as e:
        print(f"ERROR {type(e).__name__}: {e}")
        return 2
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding="utf-8")
    fails, warns = R.check(args.vault, out)
    words = len(md.split())
    print(f"{'FAIL' if fails else 'PASS'}  {out}  base={plan['base']}  {words} words, {sum(1 for l in md.splitlines() if l.startswith('- '))} bullets")
    for m in fails:
        print(f"  - {m}")
    for m in warns:
        print(f"  ! {m}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
