"""Who is really hiring, and which postings are the same job.

is_recruiter(company, text): True for a recruiter or job-reposting board that hides the employer.
  A board in references/boards/recruiters.txt, or text that says it is posted for a client or partner.
  The posting is kept; rank-postings marks it company:recruiter.
collapse(postings, prior): one entry per job.
  - Near-identical roles from one company (posting text word overlap >= SAME_JOB) become one posting;
    the others' titles and links are listed under "Also posted as" at the end of its text.
  - A recruiter repost of a job the sweep already has from the employer is dropped: same title, and
    text overlap >= REPOST against that employer's posting.
  - A relist of a job the vault already holds is dropped: same company, title, location and salary
    as an inbox or shortlist note, a new link, and text overlap >= RELIST. Boards that take a job
    down and post it again under a new link, often lightly reworded, would otherwise add it twice.
  prior: postings already in the vault (inbox and shortlist notes) to compare against; they are never
  changed or returned. Returns (kept, {"collapsed": n, "reposts": n, "relists": n}).
Standard library only."""
import re
from pathlib import Path
from urllib.parse import unquote

LIST = Path(__file__).resolve().parent.parent / "references" / "boards" / "recruiters.txt"
SAME_JOB = 0.9   # word overlap of two postings from one company that are the same job with another title
REPOST = 0.35    # overlap of a recruiter's rewrite with the employer's own posting of the same title
RELIST = 0.5     # overlap of a relisted job with the vault's note of the same company, title, place and pay
CLIENT_RE = re.compile(
    r"\b((recruiting|hiring) on behalf of|on behalf of (a|an|our) (partner|client)( company)?|our (partner|client) is (looking|seeking|hiring)"
    r"|(partner|client) company, who manages all applications|confidential client)\b", re.I)


def _compact(s):
    return re.sub(r"[^a-z0-9]+", "", unquote(s or "").lower())


_LISTED = None


def listed():
    global _LISTED
    if _LISTED is None:
        _LISTED = set()
        if LIST.is_file():
            for l in LIST.read_text().splitlines():
                if l.strip() and not l.startswith("#"):
                    _LISTED.add(_compact(l.split("#")[0]))
    return _LISTED


def is_recruiter(company, text="", board=""):
    if _compact(company) in listed() or (board and _compact(board) in listed()):
        return True
    return bool(CLIENT_RE.search((text or "")[:1500]))


def words(t):
    return set(re.findall(r"[a-z0-9]+", (t or "").lower()))


def overlap(a, b):
    return len(a & b) / max(1, len(a | b))


def norm_title(t):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", (t or "").lower())).strip()


def _same_listing(p, q):
    """Same company, title, location and salary, different link."""
    return (q.get("url") != p.get("url") and _compact(q.get("company")) == _compact(p.get("company"))
            and norm_title(q.get("title")) == norm_title(p.get("title"))
            and _compact(q.get("location")) == _compact(p.get("location"))
            and _compact(q.get("salary")) == _compact(p.get("salary")))


def collapse(postings, prior=()):
    stats = {"collapsed": 0, "reposts": 0, "relists": 0}
    ws = [words(p.get("text")) for p in postings]
    pw = [(p, words(p.get("text"))) for p in prior]
    rec = [is_recruiter(p.get("company"), p.get("text")) for p in postings]
    # recruiter reposts of an employer's own posting, in this batch or the vault
    employer = [(p, w) for p, w, r in zip(postings, ws, rec) if not r] + \
               [(p, w) for p, w in pw if not is_recruiter(p.get("company"), p.get("text"))]
    by_title = {}
    for p, w in employer:
        by_title.setdefault(norm_title(p.get("title")), []).append(w)
    keep = []
    for i, p in enumerate(postings):
        if rec[i] and any(overlap(ws[i], w) >= REPOST for w in by_title.get(norm_title(p.get("title")), [])):
            stats["reposts"] += 1
            continue
        keep.append(i)
    # near-identical roles from one company
    out, groups = [], []
    for i in keep:
        p, comp = postings[i], _compact(postings[i].get("company"))
        if any(_compact(q.get("company")) == comp and q.get("url") != p.get("url") and overlap(ws[i], w) >= SAME_JOB
               for q, w in pw):
            stats["collapsed"] += 1  # the vault already has this job under another title
            continue
        if any(_same_listing(p, q) and overlap(ws[i], w) >= RELIST for q, w in pw):
            stats["relists"] += 1  # the vault already has this job under an older link
            continue
        g = next((g for g in groups if g["company"] == comp and overlap(ws[i], g["words"]) >= SAME_JOB), None)
        if g:
            g["also"].append(p)
            stats["collapsed"] += 1
        else:
            groups.append({"company": comp, "words": ws[i], "first": p, "also": []})
    for g in groups:
        p = g["first"]
        if g["also"]:
            extra = "\n".join(f"- {q.get('title')}: {q.get('url')}" for q in g["also"])
            p = {**p, "text": (p.get("text") or "").rstrip() + "\n\nAlso posted as:\n" + extra}
        out.append(p)
    return out, stats
