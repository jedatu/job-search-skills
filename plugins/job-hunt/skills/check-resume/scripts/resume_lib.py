"""Shared resume parsing and checks. Standard library only.

Every function takes the vault path. Nothing about an applicant is built in.
"""
import difflib
import re
from pathlib import Path

BASES = {"em": "resume-em.md", "ic": "resume-ic.md"}

# Generic style rules. Applicant-specific ones come from profile/applicant.md (see rules()).
BANNED_WORDS = [
    "leverage", "leveraged", "leveraging", "spearheaded", "passionate",
    "synergy", "synergies", "renowned", "utilize", "utilized", "delve",
    "seamless", "seamlessly", "cutting-edge", "results-driven",
    "proven track record", "fast-paced", "best-in-class", "world-class",
    "robust", "dynamic", "visionary",
]
PRONOUNS = re.compile(r"\b(I|I've|I'm|I'd|me|my|mine|we|we've|our|ours|us)\b")
DATE_LINE = re.compile(r"^[A-Z][a-z]{2} \d{4} – ([A-Z][a-z]{2} \d{4}|Present)$")
BOLD = re.compile(r"\*\*(.+?)\*\*")


class VaultError(Exception):
    pass


def norm(text):
    """Strip bold markers, fold curly quotes and runs of spaces."""
    text = text.replace("**", "")
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", text).strip()


def sentences(paragraph):
    return [s for s in re.split(r"(?<=[.!?])\s+", norm(paragraph)) if s]


SKILL_LABEL = re.compile(r"^([A-Z][\w /&-]{1,30}):\s+(.*)$")


def split_label(line):
    """'Cloud: AWS, Kafka.' -> ('Cloud', 'AWS, Kafka.'). A line with no label gives (None, line)."""
    m = SKILL_LABEL.match(norm(line))
    return (m.group(1), m.group(2)) if m else (None, line)


def skill_terms(line):
    terms = []
    line = split_label(line)[1]
    for sent in re.split(r"\.\s+", norm(line).rstrip(".")):
        if "," not in sent and " and " in sent:
            sent = sent.replace(" and ", ", ")
        sent = sent.rstrip(".")
        for part in sent.split(","):
            part = re.sub(r"^and\s+", "", part.strip())
            if part:
                terms.append(part)
    return terms


def read(vault, rel):
    p = Path(vault) / "profile" / rel
    if not p.is_file():
        raise VaultError(f"missing vault file: profile/{rel}")
    return p.read_text(encoding="utf-8")


def rules(vault):
    """Applicant-specific checks from an optional '## Resume checks' section of applicant.md.

    Lines: `- Off-resume employers: a, b`, `- Earliest year on a resume: 2004`,
    `- Banned phrases: x, y`. Missing section means those checks are skipped.
    """
    out = {"off": [], "year": None, "banned": []}
    text = read(vault, "applicant.md")
    m = re.search(r"^## Resume checks\s*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    if not m:
        return out
    for line in m.group(1).splitlines():
        k, _, v = line.lstrip("- ").partition(":")
        k, v = k.strip().lower(), v.strip()
        if k == "off-resume employers":
            out["off"] = [x.strip() for x in v.split(",") if x.strip()]
        elif k == "earliest year on a resume":
            out["year"] = int(v)
        elif k == "banned phrases":
            out["banned"] = [x.strip() for x in v.split(",") if x.strip()]
    return out


def parse(text):
    """Split resume markdown into parts: lists of (line number, line)."""
    parts = {k: [] for k in ("header", "summary", "skills", "jobs", "dates", "titles", "bullets", "education", "other")}
    section = "header"
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        if not line.strip():
            continue
        item = (number, line)
        if line.startswith("## "):
            section = line[3:].strip().lower()
            continue
        if section in ("header", "summary", "skills", "education"):
            parts[section].append(item)
        elif section == "experience":
            if line.startswith("### "):
                parts["jobs"].append(item)
            elif line.startswith("- "):
                parts["bullets"].append(item)
            elif re.fullmatch(r"\*\*[^*]+\*\*", line.strip()):
                parts["titles"].append(item)
            elif DATE_LINE.match(line.strip()):
                parts["dates"].append(item)
            else:
                parts["other"].append(item)
        else:
            parts["other"].append(item)
    return parts


def jobs(text):
    """Job blocks of a resume: list of dicts with heading, dates, title, bullets (raw text)."""
    out, cur, in_exp = [], None, False
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.startswith("## "):
            in_exp = line[3:].strip().lower() == "experience"
            continue
        if not in_exp or not line.strip():
            continue
        if line.startswith("### "):
            cur = {"heading": line, "dates": "", "title": "", "bullets": []}
            out.append(cur)
        elif cur is None:
            continue
        elif line.startswith("- "):
            cur["bullets"].append(line[2:])
        elif DATE_LINE.match(line.strip()):
            cur["dates"] = line.strip()
        elif re.fullmatch(r"\*\*[^*]+\*\*", line.strip()):
            cur["title"] = line.strip()
    return out


def read_bank(vault, name):
    """Parse a bank. Returns {id: {"uses": [{"label": str, "lines": [str]}], "avoid": set, "requires": (slot, wording)|None}}.

    Retired wordings are skipped. A use's quoted lines are one set that prints together.
    """
    bank, sid, use = {}, None, None
    for line in read(vault, name).splitlines():
        if line.startswith("## "):
            sid, use = None, None
            if line[3:].strip().lower().startswith("retired"):
                break
            continue
        if line.startswith("### "):
            sid, use = line[4:].strip(), None
            bank[sid] = {"uses": [], "avoid": set(), "requires": None}
        elif sid and line.startswith("Do not pair with:"):
            bank[sid]["avoid"].update(re.findall(r"[a-z][a-z0-9-]+", line.split(":", 1)[1].split(".")[0]))
        elif sid and line.startswith("Requires this "):
            m = re.search(r'"(.+)"', line)
            if m:
                bank[sid]["requires"] = (line.split()[2], norm(m.group(1)))
        elif sid and line.startswith("- "):
            use = {"label": line[2:].strip(), "lines": []}
            bank[sid]["uses"].append(use)
        elif sid and use is not None and line.startswith("  > "):
            use["lines"].append(line[4:].strip())
    for sid, e in bank.items():
        for o in e["avoid"]:
            if o in bank:
                bank[o]["avoid"].add(sid)
    return bank


def skills_allowed(vault):
    """Skill terms the bullet bank allows beyond the bases, and the never list."""
    allowed, never, section = set(), set(), ""
    for line in read(vault, "bullet-bank.md").splitlines():
        if line.startswith("## "):
            section = line[3:].strip().lower()
        elif section.startswith("skills allowed"):
            if line.startswith("Never on a skills line:"):
                never.update(t.lower() for t in skill_terms(line.split(":", 1)[1]))
            elif line.strip() and not line.startswith("#"):
                allowed.update(t.lower() for t in skill_terms(line.split(" added ")[0]) if len(t) < 40)
    return allowed, never


def id_index(bank):
    """wording -> (id, use index) for every quoted line."""
    idx = {}
    for sid, e in bank.items():
        for i, u in enumerate(e["uses"]):
            for ln in u["lines"]:
                idx[norm(ln)] = (sid, i)
    return idx


def pool(vault):
    bb, sb = read_bank(vault, "bullet-bank.md"), read_bank(vault, "summary-bank.md")
    p = {k: set() for k in ("bullets", "summary", "skills", "labels", "jobs", "dates", "titles", "education")}
    contact = name = None
    for base, fn in BASES.items():
        if not (Path(vault) / "profile" / fn).is_file():
            if base == "em":
                raise VaultError(f"missing vault file: profile/{fn}")
            continue
        pt = parse(read(vault, fn))
        p["bullets"].update(norm(l[2:]) for _, l in pt["bullets"])
        for _, line in pt["summary"]:
            p["summary"].update(sentences(line))
        for _, line in pt["skills"]:
            p["skills"].update(t.lower() for t in skill_terms(line))
            if split_label(line)[0]:
                p["labels"].add(split_label(line)[0].lower())
        for k in ("jobs", "dates", "titles", "education"):
            p[k].update(norm(l) for _, l in pt[k])
        if base == "em":
            name, contact = norm(pt["header"][0][1]), norm(pt["header"][2][1])
    for e in bb.values():
        for u in e["uses"]:
            p["bullets"].update(norm(x) for x in u["lines"])
    for e in sb.values():
        for u in e["uses"]:
            p["summary"].update(norm(x) for x in u["lines"])
    allowed, never = skills_allowed(vault)
    p["skills"] |= allowed
    p.update(never=never, contact=contact, name=name, bullet_bank=bb, summary_bank=sb,
             bullet_ids=id_index(bb), summary_ids=id_index(sb))
    return p


def closest(text, candidates):
    m = difflib.get_close_matches(text, list(candidates), n=1, cutoff=0.5)
    return m[0] if m else None


def word_diff(old, new):
    a, b = old.split(), new.split()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if op == "equal":
            c = a[i1:i2]
            out.append(" ".join(c) if len(c) <= 6 else f"{' '.join(c[:3])} … {' '.join(c[-3:])}")
        else:
            if i2 > i1:
                out.append("[-" + " ".join(a[i1:i2]) + "-]")
            if j2 > j1:
                out.append("{+" + " ".join(b[j1:j2]) + "+}")
    return " ".join(out)


def packet_pdf(folder, kind):
    """The packet's PDF of a kind ('resume' or 'cover-letter'): the newest upload copy
    <Name>-<Company>-<kind>-YYYY-MM-DD-HHMM.pdf, else the plain <kind>.pdf."""
    folder = Path(folder)
    ups = sorted(q for q in folder.glob(f"*-{kind}-*.pdf")
                 if re.search(rf"-{kind}-\d{{4}}-\d\d-\d\d-\d{{4}}\.pdf$", q.name))
    return ups[-1] if ups else folder / f"{kind}.pdf"


def pdf_pages(pdf):
    return len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", Path(pdf).read_bytes()))


def _id_rules(items, kind, ids, bank, fails):
    found = {}
    for number, text in items:
        if text in ids:
            sid, use = ids[text]
            found.setdefault(sid, []).append((number, use, text))
    for sid, hits in found.items():
        if len({u for _, u, _ in hits}) > 1:
            fails.append(f"lines {', '.join(str(n) for n, _, _ in hits)}: {kind} {sid} is printed in more than one wording. Keep one.")
    for sid in found:
        for other in sorted(bank[sid]["avoid"]):
            if other in found and sid < other:
                fails.append(f"line {found[sid][0][0]} and line {found[other][0][0]}: {sid} and {other} may not print on the same resume.")
        req = bank[sid]["requires"]
        if req:
            slot, wording = req
            for number, _, text in found.get(slot, []):
                if text != wording:
                    fails.append(f"line {number}: next to {sid}, {slot} must read \"{wording}\"")


def check(vault, path, p=None, rl=None, pdf=None):
    """Return (fails, warns) for one resume markdown."""
    p = p or pool(vault)
    rl = rl or rules(vault)
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    parts = parse(text)
    fails, warns = [], []

    def unapproved(kind, number, t, cands):
        near = closest(t, cands)
        msg = f"line {number}: {kind} is not approved wording.\n      {t}"
        if near:
            msg += f"\n      closest approved, with the difference marked:\n      {word_diff(near, t)}"
        fails.append(msg)

    h = parts["header"]
    if len(h) < 3:
        fails.append("header is missing the name, title, or contact line.")
    else:
        if norm(h[0][1]) != p["name"]:
            fails.append(f"line {h[0][0]}: first line should be '{p['name']}'.")
        if norm(h[2][1]) != p["contact"]:
            fails.append(f"line {h[2][0]}: contact line differs from the EM base.")
        for n, _ in h[3:]:
            fails.append(f"line {n}: extra line in the header.")

    for n, line in parts["summary"]:
        if "**" in line:
            fails.append(f"line {n}: bold in the summary.")
        for s in sentences(line):
            if s not in p["summary"]:
                unapproved("summary sentence", n, s, p["summary"])
    for n, line in parts["skills"]:
        if "**" in line:
            fails.append(f"line {n}: bold in the skills.")
        label = split_label(line)[0]
        if label and label.lower() not in p["labels"]:
            fails.append(f"line {n}: skills label '{label}' is not on a base. Labels come only from the bases.")
        for t in skill_terms(line):
            if t.lower() in p["never"]:
                fails.append(f"line {n}: '{t}' is on the never list for skills.")
            elif t.lower() not in p["skills"]:
                fails.append(f"line {n}: skill '{t}' is not on a base or in the bank.")
    for key, kind in (("jobs", "job heading"), ("dates", "date line"), ("titles", "title line"), ("education", "education line")):
        for n, line in parts[key]:
            if norm(line) not in p[key]:
                unapproved(kind, n, norm(line), p[key])
    seen = {}
    for n, line in parts["bullets"]:
        t = norm(line[2:])
        if t not in p["bullets"]:
            unapproved("bullet", n, t, p["bullets"])
        if t in seen:
            fails.append(f"line {n}: bullet repeats line {seen[t]}.")
        seen[t] = n
        if len(BOLD.findall(line)) > 1:
            fails.append(f"line {n}: more than one bold span in a bullet. Light bold is one keyword or metric.")
        if line.count("**") % 2:
            fails.append(f"line {n}: unbalanced bold markers.")
    for n, line in parts["other"]:
        fails.append(f"line {n}: unexpected line. {line[:80]}")

    _id_rules([(n, norm(l[2:])) for n, l in parts["bullets"]], "fact", p["bullet_ids"], p["bullet_bank"], fails)
    summ = [(n, s) for n, l in parts["summary"] for s in sentences(l)]
    _id_rules(summ, "summary slot", p["summary_ids"], p["summary_bank"], fails)
    ss = {}
    for n, t in summ:
        if t in ss:
            fails.append(f"line {n}: summary sentence repeats line {ss[t]}.")
        ss[t] = n

    contact_n = h[2][0] if len(h) >= 3 else -1
    banned = BANNED_WORDS + [b.lower() for b in rl["banned"]]
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or n == contact_n:
            continue
        if "—" in line:
            fails.append(f"line {n}: em-dash.")
        if "–" in line and not DATE_LINE.match(line):
            fails.append(f"line {n}: en-dash outside a date line.")
        if "(" in line or ")" in line:
            fails.append(f"line {n}: parenthetical.")
        m = PRONOUNS.search(line)
        if m:
            fails.append(f"line {n}: first-person pronoun '{m.group(0)}'.")
        low = line.lower()
        for w in banned:
            if re.search(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", low):
                fails.append(f"line {n}: banned word '{w}'.")
        for e in rl["off"]:
            if e.lower() in low:
                fails.append(f"line {n}: '{e}' is off every resume.")
        if rl["year"]:
            for y in re.findall(r"\b(19\d\d|20\d\d)\b", line):
                if int(y) < rl["year"]:
                    fails.append(f"line {n}: year {y} is before the {rl['year']} cutoff.")
    if not rl["off"] and not rl["year"]:
        warns.append("applicant.md has no '## Resume checks' section, so the off-resume employer and earliest-year checks did not run.")

    pdf = Path(pdf) if pdf else (path.with_suffix(".pdf") if path.with_suffix(".pdf").exists()
                                 else packet_pdf(path.parent, path.stem))
    if pdf.exists():
        pages = pdf_pages(pdf)
        if pages != 2:
            fails.append(f"PDF is {pages} pages, not two.")
        if pdf.stat().st_mtime < path.stat().st_mtime:
            warns.append("PDF is older than the markdown. Render it again.")
    else:
        warns.append("no PDF beside the markdown yet. Build it, then check again.")
    return fails, warns
