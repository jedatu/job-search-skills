"""Company job boards for the sweep: the public directory in references/boards/, the boards the vault
has discovered (postings/boards.jsonl) and the applicant's exclusions (profile/portals.yaml).

Directory files: references/boards/<ats>.txt, one board per line: the slug, lowercase, then
optionally a tab and the company's name. Lines starting with # are comments. Built by refresh_boards.py from public lists; see references/portals.md.
Vault file: postings/boards.jsonl, append-only, one line per discovered board:
  {"ats": "ashby", "board": "pearlhealth", "source": "ats_search|hn|ledger", "found": "YYYY-MM-DD"}"""
import datetime as dt
import json
import os
import re
from pathlib import Path
from urllib.parse import unquote

ATS = ("greenhouse", "ashby", "lever")
DIR = Path(os.environ.get("JOBHUNT_BOARDS_DIR") or Path(__file__).resolve().parent.parent / "references" / "boards")
VAULT_FILE = Path("postings") / "boards.jsonl"
BOARD_RE = {
    "greenhouse": re.compile(r"https?://(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board\?for=)?([A-Za-z0-9_-]+)"),
    "lever": re.compile(r"https?://jobs(?:\.eu)?\.lever\.co/([A-Za-z0-9_.-]+)"),
    "ashby": re.compile(r"https?://jobs\.ashbyhq\.com/([A-Za-z0-9_.%-]+)"),
}
NOT_BOARDS = {"embed", "api", "v1", "jobs", "job_app", "search"}  # path words that are not company slugs


SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_.%-]*$")


def valid(slug):
    return bool(SLUG_RE.match(slug or "")) and slug not in NOT_BOARDS


def norm(slug):
    return (slug or "").strip().lower()


def compact(name):
    return re.sub(r"[^a-z0-9]+", "", (name or "").lower())


_NAMES = {}


def _read(ats):
    p = DIR / f"{ats}.txt"
    if not p.is_file():
        raise SystemExit(f"missing board directory: {p} (run refresh_boards.py)")
    out = {}
    for l in p.read_text().splitlines():
        if l.strip() and not l.startswith("#"):
            slug, _, name = l.partition("\t")
            out[slug.strip()] = name.strip()
    return out


def directory(ats):
    return list(_read(ats))


def name(ats, slug):
    """The company's name for a board: the directory's name, else the slug made readable
    ("trm-labs" -> "Trm Labs"). Never the bare slug."""
    key = (str(DIR), ats)
    if key not in _NAMES:
        try:
            _NAMES[key] = _read(ats)
        except SystemExit:
            _NAMES[key] = {}
    n = _NAMES[key].get(norm(slug))
    if n:
        return n
    s = re.sub(r"[-_.\s]+", " ", unquote(slug or "")).strip()
    return " ".join(w[:1].upper() + w[1:] for w in s.split()) or slug


def discovered(vault):
    """{ats: [slug]} from postings/boards.jsonl, in file order."""
    out = {a: [] for a in ATS}
    p = Path(vault) / VAULT_FILE
    if p.is_file():
        for line in p.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get("ats") in out and r.get("board"):
                    out[r["ats"]].append(norm(r["board"]))
    return out


def watched(portals_cfg, ats):
    return [norm(b) for b in ((portals_cfg.get("portals") or {}).get(ats) or {}).get("boards") or []]


def excluded(portals_cfg):
    """Compact names of excluded companies; a board is excluded when its slug or company name matches one."""
    sw = (portals_cfg.get("portals") or {}).get("sweep") or {}
    return {compact(n) for n in sw.get("exclude_companies") or []}


def is_excluded(slug, company, excl):
    return bool(excl) and (compact(slug) in excl or compact(company) in excl)


def sweep_list(vault, portals_cfg, ats):
    """Boards the sweep reads for one ATS: directory, discovered, and every board a ledger posting links
    (alerts, pasted postings, note leads), minus watched boards (their own portal reads them) and
    excluded companies. Sorted, no duplicates."""
    skip = set(watched(portals_cfg, ats))
    excl = excluded(portals_cfg)
    allb = set(map(norm, directory(ats))) | set(discovered(vault)[ats]) | from_urls(ledger_urls(vault))[ats]
    return sorted(b for b in allb if valid(b) and b not in skip and not is_excluded(b, "", excl))


def from_urls(urls):
    """{ats: set(slug)} for every ATS board URL in urls."""
    out = {a: set() for a in ATS}
    for u in urls:
        for ats, rx in BOARD_RE.items():
            m = rx.match((u or "").strip())
            if m and valid(norm(m.group(1))):
                out[ats].add(norm(m.group(1)))
    return out


def add(vault, portals_cfg, found, source, today=None):
    """Append boards not yet known (directory, discovered, watched) and not excluded. Returns {ats: [new]}."""
    excl = excluded(portals_cfg)
    disc = discovered(vault)
    led = from_urls(ledger_urls(vault))
    new, lines = {}, []
    day = (today or dt.date.today()).isoformat()
    for ats in ATS:
        known = set(map(norm, directory(ats))) | set(disc[ats]) | set(watched(portals_cfg, ats)) | led[ats]
        for b in sorted(found.get(ats) or ()):
            if b in known or is_excluded(b, "", excl):
                continue
            known.add(b)
            new.setdefault(ats, []).append(b)
            lines.append(json.dumps({"ats": ats, "board": b, "source": source, "found": day}) + "\n")
    if lines:
        p = Path(vault) / VAULT_FILE
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a") as f:
            f.writelines(lines)
    return new


def ledger_urls(vault):
    out = []
    for f in sorted((Path(vault) / "postings" / "ledger").glob("*.jsonl")):
        for line in f.read_text().splitlines():
            if line.strip():
                out.append(json.loads(line).get("url") or "")
    return out
