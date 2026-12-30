#!/usr/bin/env python3
"""The applicant's skill levels and the requirement rules. PyYAML required; otherwise standard library.

profile/skills.yaml:
  skills:
    TypeScript: {level: strong, kind: language, aliases: [ts]}
    Kubernetes: {level: some, kind: platform, aliases: [k8s]}
  level: strong | some | none. kind: language | platform. aliases: other names postings use.

Rules, per posting (technologies = every technology the posting names; preferred and core are subsets):
  required (not preferred) at none            -> skills:missing:<tech>
  preferred                                    -> shown, never a gap
  core at strong                               -> nothing
  core language at some                        -> skills:core_some:<tech>, total score capped (skills.core_some_cap)
  core platform at some, or core at none       -> excl:core:<tech>, Excluded, score kept
  not in skills.yaml                           -> unrated: no code, listed for the applicant to rate
  any_of group ("Kafka or Flink")              -> the posting accepts one: members rated below the applicant's best
                                                  member of the group are preferred and never core or a gap

  skill_levels.py unrated --vault V   lists technologies on posting notes that skills.yaml does not rate."""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.exit("skill_levels needs PyYAML: pip install pyyaml")

LEVELS = ("strong", "some", "none")
KINDS = ("language", "platform")


def norm(name):
    return re.sub(r"\s+", " ", (name or "").strip().lower())


def slug(name):
    return re.sub(r"[^a-z0-9+#.]+", "_", norm(name)).strip("_")


def load(vault):
    """{normalized name or alias: {"name", "level", "kind"}}. Exits on a missing or malformed file."""
    p = Path(vault) / "profile" / "skills.yaml"
    if not p.is_file():
        sys.exit(f"missing file: {p} (the applicant's skill levels; see rank-postings/SKILL.md)")
    d = yaml.safe_load(p.read_text()) or {}
    skills = d.get("skills") if isinstance(d, dict) else None
    if not isinstance(skills, dict) or not skills:
        sys.exit(f"{p}: needs a skills: mapping")
    out = {}
    for name, e in skills.items():
        if not isinstance(e, dict) or e.get("level") not in LEVELS or e.get("kind") not in KINDS:
            sys.exit(f"{p}: {name}: needs level ({'|'.join(LEVELS)}) and kind ({'|'.join(KINDS)})")
        rec = {"name": str(name), "level": e["level"], "kind": e["kind"]}
        for n in [name] + list(e.get("aliases") or []):
            k = norm(str(n))
            if k in out and out[k]["name"] != rec["name"]:
                sys.exit(f"{p}: {n} names both {out[k]['name']} and {name}")
            out[k] = rec
    return out


def lookup(levels, tech):
    return levels.get(norm(tech))


def check_subsets(technologies, preferred, core):
    """Error text, or None. preferred and core must be named in technologies and must not overlap."""
    names = {norm(t) for t in technologies}
    for field, lst in (("preferred", preferred), ("core", core)):
        extra = [t for t in lst if norm(t) not in names]
        if extra:
            return f"{field} names {extra} that are not in technologies"
    both = {norm(t) for t in preferred} & {norm(t) for t in core}
    if both:
        return f"{sorted(both)} cannot be both preferred and core"
    return None


def resolve_any_of(technologies, preferred, core, groups, levels):
    """(preferred, core) after any_of groups. The posting accepts one member of a group, so the applicant's best
    member stands for the group: every member rated below it becomes preferred and leaves core. A group whose best
    member is rated none, or unrated, changes nothing."""
    rank = {"strong": 2, "some": 1}
    pref = list(preferred)
    cores = list(core)
    for g in groups:
        best = max((rank.get((lookup(levels, x) or {}).get("level"), 0) for x in g), default=0)
        if not best:
            continue
        for x in g:
            if rank.get((lookup(levels, x) or {}).get("level"), 0) >= best:
                continue
            cores = [c for c in cores if norm(c) != norm(x)]
            if norm(x) not in {norm(p) for p in pref}:
                pref.append(next((t for t in technologies if norm(t) == norm(x)), x))
    return pref, cores


def assess(technologies, preferred, core, levels):
    """Returns (codes, cap, unrated). cap is True when a core language sits at some."""
    pref = {norm(t) for t in preferred}
    cores = {norm(t) for t in core}
    codes, cap, unrated = [], False, []
    for t in dict.fromkeys(technologies):
        e = lookup(levels, t)
        if not e:
            unrated.append(t)
            continue
        s = slug(e["name"])
        if norm(t) in cores:
            if e["level"] == "none" or (e["level"] == "some" and e["kind"] == "platform"):
                codes.append(f"excl:core:{s}")
            elif e["level"] == "some":
                codes.append(f"skills:core_some:{s}")
                cap = True
        elif norm(t) not in pref and e["level"] == "none":
            codes.append(f"skills:missing:{s}")
    return list(dict.fromkeys(codes)), cap, unrated


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["unrated"])
    ap.add_argument("--vault", required=True)
    a = ap.parse_args()
    levels = load(a.vault)
    c = Counter()
    for sub in ("inbox", "shortlist"):
        for p in (Path(a.vault) / "postings" / sub).glob("*.md"):
            m = re.search(r"^technologies:\s*(\[.*\])\s*$", p.read_text(), re.M)
            for t in (json.loads(m.group(1)) if m else []):
                if not lookup(levels, t):
                    c[t] += 1
    for t, n in c.most_common():
        print(f"{n:>4}  {t}")
    print(f"unrated {len(c)}", file=sys.stderr)


if __name__ == "__main__":
    main()
