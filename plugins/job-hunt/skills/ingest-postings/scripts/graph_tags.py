#!/usr/bin/env python3
"""Graph tags for the Obsidian graph view. Shared by ingest-postings, rank-postings and track-application.

Every posting note and application note carries a `tags:` list in its frontmatter:
  company/<slug>   from `company:`
  vertical/<slug>  from that company's entry in profile/verticals.yaml (optional)
  skill/<slug>     from `technologies:`
Tags are derived data. Rewriting them is idempotent and never touches other tags (anything outside those three
prefixes stays). There are no wikilinks, so nothing can go stale.

Usage:
  graph_tags.py backfill --vault <vault> [--dry-run]   retag every posting and application note
  graph_tags.py check --vault <vault>                  list notes whose tags are out of date, and companies with no vertical
Exit 0 ok; 1 hard failure; 3 check found stale tags."""
import argparse
import json
import re
import sys
from pathlib import Path

PREFIXES = ("company/", "vertical/", "skill/")
SKILL_ALIASES = {"c#": "csharp", "c++": "cpp", "f#": "fsharp", ".net": "dotnet", "ci/cd": "ci-cd"}
FM = re.compile(r"\A---\n(.*?)\n---\n", re.S)


def slug_tag(s):
    s = (s or "").strip().lower()
    s = SKILL_ALIASES.get(s, s)
    s = s.replace("#", "sharp").replace("+", "p").replace(".", "")
    s = re.sub(r"[^a-z0-9_]+", "-", s).strip("-")
    return s if re.search(r"[a-z_]", s) else ""  # Obsidian needs a non-numeric character


def norm_company(s):
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r",?\s*(inc|llc|corp|co|ltd)\.?$", "", (s or "").lower().strip())).strip()


def load_verticals(vault):
    """{normalized company: vertical tag slug} from profile/verticals.yaml, `verticals: {<company>: <vertical>}`.
    Empty when the file is absent."""
    path = Path(vault) / "profile" / "verticals.yaml"
    if not path.exists():
        return {}
    try:
        import yaml
    except ImportError:
        sys.exit("graph tags need PyYAML to read profile/verticals.yaml: pip install pyyaml")
    out = {}
    for name, v in ((yaml.safe_load(path.read_text()) or {}).get("verticals") or {}).items():
        v = slug_tag(str(v))
        if not v:
            sys.exit(f"profile/verticals.yaml: {name}: vertical must contain letters")
        out[norm_company(name)] = v
    return out


def _field(block, key):
    m = re.search(rf"^{key}:[ \t]*(.*)$", block, re.M)
    if not m:
        return None
    val = m.group(1).strip()
    if val[:1] in '"[':
        try:
            return json.loads(val)
        except json.JSONDecodeError:
            return None
    return val


def _existing_tags(block):
    if re.search(r"^tags:[ \t]*$", block, re.M):
        sys.exit("a note has a block-style `tags:` list; use the flow form tags: [a, b] so scripts can edit it")
    val = _field(block, "tags")
    if val is None and re.search(r"^tags:", block, re.M):
        raw = re.search(r"^tags:[ \t]*\[(.*)\]\s*$", block, re.M)
        val = [x.strip().strip("\"'") for x in raw.group(1).split(",") if x.strip()] if raw else []
    return [t.lstrip("#") for t in (val or [])]


def derive(company, technologies, verticals):
    tags = []
    c = slug_tag(company)
    if c:
        tags.append("company/" + c)
    v = verticals.get(norm_company(company))
    if v:
        tags.append("vertical/" + v)
    skills = sorted({s for s in (slug_tag(t) for t in technologies or []) if s})
    return tags + ["skill/" + s for s in skills]


def retag(text, verticals, sibling_text=None):
    """Return text with the managed tags rewritten. sibling_text is the packet's posting.md, used by
    application.md, which carries no technologies of its own."""
    m = FM.match(text)
    if not m:
        sys.exit("note has no frontmatter, refusing to tag it")
    block = m.group(1)
    company = _field(block, "company") or ""
    techs = _field(block, "technologies")
    if techs is None and sibling_text:
        sm = FM.match(sibling_text)
        techs = (_field(sm.group(1), "technologies") if sm else None) or []
    keep = [t for t in _existing_tags(block) if not t.startswith(PREFIXES)]
    line = "tags: " + json.dumps(keep + derive(company, techs or [], verticals), ensure_ascii=False)
    if re.search(r"^tags:", block, re.M):
        block = re.sub(r"^tags:.*$", lambda _: line, block, count=1, flags=re.M)
    else:
        block = block + "\n" + line
    return "---\n" + block + "\n---\n" + text[m.end():]


def note_files(vault):
    v = Path(vault)
    files = sorted(v.glob("postings/inbox/*.md")) + sorted(v.glob("postings/shortlist/*.md"))
    files += sorted(v.glob("applications/*/*/application.md")) + sorted(v.glob("applications/*/*/posting.md"))
    return files


def sibling(path):
    if path.name == "application.md" and (path.parent / "posting.md").exists():
        return (path.parent / "posting.md").read_text()
    return None


def run(vault, write):
    verticals = load_verticals(vault)
    stale, no_vertical = [], set()
    for p in note_files(vault):
        old = p.read_text()
        new = retag(old, verticals, sibling(p))
        co = _field(FM.match(old).group(1), "company") or ""
        if norm_company(co) not in verticals:
            no_vertical.add(co)
        if new != old:
            stale.append(p)
            if write:
                p.write_text(new)
    return stale, sorted(no_vertical)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("backfill", "check"))
    ap.add_argument("--vault", required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if not (Path(a.vault) / "profile").is_dir():
        sys.exit(f"{a.vault} is not a vault: no profile/ folder")
    stale, nov = run(a.vault, write=a.cmd == "backfill" and not a.dry_run)
    verb = "would retag" if a.cmd == "check" or a.dry_run else "retagged"
    print(f"{verb} {len(stale)} notes of {len(note_files(a.vault))}")
    if nov:
        print(f"{len(nov)} companies have no vertical in profile/verticals.yaml: {', '.join(nov)}")
    if a.cmd == "check" and stale:
        for p in stale[:20]:
            print(f"  stale: {p}")
        sys.exit(3)


if __name__ == "__main__":
    main()
