#!/usr/bin/env python3
"""Checks for cover letters and their reasoning files. Standard library only.

  cover_letter.py check  --vault V --app applications/YYYY-MM/<company>-<role>
  cover_letter.py facts  --vault V --match WORD [--match WORD ...]
  cover_letter.py coedit --before MARKED.md --after NEW.md

check:  reads cover-letter.md, cover-letter-reasoning.md, posting.md and application.md in the
        application folder, plus the vault profile. Writes nothing. Exit 0 pass, 1 fail, 2 missing file.
facts:  lists narrative sections and bank wordings that match a word, with Locked or Open marks.
coedit: MARKED.md holds the letter with [span]{instruction} markup. NEW.md is the result. Fails
        unless NEW.md equals MARKED.md outside the spans and no markup is left.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "check-resume" / "scripts"))
import resume_lib as R  # noqa: E402

FILLER = [
    "passionate about", "great fit", "leverage my skills", "hit the ground running",
    "drive results", "synergies", "excited to apply", "to whom it may concern",
]
BAD_OPENERS = [
    (r"in response to your (posting|job|listing)", "opens with 'In response to your posting'"),
    (r"applying to be your", "says 'applying to be your' (use 'applying for your')"),
    (r"look forward to hearing from you", "uses the passive close 'look forward to hearing from you'"),
]
SOURCE_KINDS = ("resume", "narrative", "posting", "company", "applicant", "fixed")
NUM = re.compile(r"\$?\d[\d,]*(?:\.\d+)?(?:\+|%|[kKM]\b)?")
MAX_WORDS, WARN_WORDS, MAX_OPENING, MAX_BULLET, WARN_BULLET = 350, 300, 110, 45, 30


def words(t):
    return len(re.findall(r"[A-Za-z0-9$%'’+.,-]+", t.replace("**", "")))


def load(path, what):
    p = Path(path)
    if not p.is_file():
        raise R.VaultError(f"missing file: {what} ({p})")
    return p.read_text(encoding="utf-8")


def frontmatter(text):
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if not m:
        return {}, text
    fm = {}
    for line in m.group(1).splitlines():
        k, _, v = line.partition(":")
        fm[k.strip()] = v.split("#")[0].strip().strip('"')
    return fm, m.group(2)


def applicant_facts(vault):
    t = R.read(vault, "applicant.md")
    name = re.search(r"^- Name:\s*(.+?)(?:\.\s|\.?$)", t, re.M)
    phone = re.search(r"^- Phone:\s*([^,\n]+)", t, re.M)
    email = re.search(r"^- Email for applications:\s*(\S+)", t, re.M)
    miss = [k for k, v in (("Name", name), ("Phone", phone), ("Email for applications", email)) if not v]
    if miss:
        raise R.VaultError("profile/applicant.md lacks: " + ", ".join(miss))
    return name.group(1).strip(), phone.group(1).strip(), email.group(1).strip()


def letter_rules(vault):
    """Optional '## Letter checks' section in applicant.md: `- Banned phrases: a, b`."""
    t = R.read(vault, "applicant.md")
    m = re.search(r"^## Letter checks\s*\n(.*?)(?=^## |\Z)", t, re.S | re.M)
    out = []
    if m:
        for line in m.group(1).splitlines():
            k, _, v = line.lstrip("- ").partition(":")
            if k.strip().lower() == "banned phrases":
                out += [x.strip() for x in v.split(",") if x.strip()]
    return out, bool(m)


def walk_away(vault):
    try:
        t = R.read(vault, "criteria.yaml")
    except R.VaultError:
        return None
    m = re.search(r"^\s*walk_away:\s*([\d,]+)", t, re.M)
    return m.group(1).replace(",", "") if m else None


def record_corpus(vault):
    parts = []
    for f in ("applicant.md", "career-narrative.md", "resume-em.md", "resume-ic.md",
              "bullet-bank.md", "summary-bank.md", "application-answers.md"):
        try:
            parts.append(R.read(vault, f))
        except R.VaultError:
            pass
    return R.norm("\n".join(parts))


def narrative_headings(vault):
    try:
        t = R.read(vault, "career-narrative.md")
    except R.VaultError:
        return set()
    return {R.norm(m.group(1)).lower() for m in re.finditer(r"^#{1,4}\s+(.+)$", t, re.M)}


def parse_letter(text):
    """Split into greeting, opening paragraphs, lead-in, bullets, close, signature."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    d = {"greeting": None, "opening": [], "lead": None, "bullets": [], "close": None, "sig": None, "errors": []}
    if not paras or not re.match(r"^Dear .+,$", paras[0]):
        d["errors"].append("The letter must start with a greeting line 'Dear ...,'.")
        return d
    d["greeting"] = paras.pop(0)
    if paras and re.match(r"^Kind regards,\n.+$", paras[-1]):
        d["sig"] = paras.pop()
    else:
        d["errors"].append("The letter must end with 'Kind regards,' and the applicant's name on the next line.")
    bi = [i for i, p in enumerate(paras) if p.startswith("- ")]
    if not bi:
        d["errors"].append("No bullets found.")
        return d
    first, last = bi[0], bi[-1]
    if bi != list(range(first, last + 1)):
        d["errors"].append("Bullets must be one block with no other paragraphs between them.")
    block = "\n".join(paras[first:last + 1])
    d["bullets"] = re.findall(r"^- (.+)$", block, re.M)
    if first == 0:
        d["errors"].append("An opening and a lead-in sentence must come before the bullets.")
        return d
    d["lead"] = paras[first - 1]
    d["opening"] = paras[:first - 1]
    rest = paras[last + 1:]
    d["close"] = "\n\n".join(rest)
    if not d["opening"]:
        d["errors"].append("No opening paragraph before the lead-in sentence.")
    if not rest:
        d["errors"].append("No closing paragraph after the bullets.")
    return d


def check_letter(vault, app):
    app = Path(vault) / app if not Path(app).is_absolute() else Path(app)
    letter = load(app / "cover-letter.md", "applications/.../cover-letter.md")
    reasoning = load(app / "cover-letter-reasoning.md", "applications/.../cover-letter-reasoning.md")
    posting = load(app / "posting.md", "applications/.../posting.md")
    appnote = load(app / "application.md", "applications/.../application.md")
    name, phone, email = applicant_facts(vault)
    fails, warns = [], []
    d = parse_letter(letter)
    fails += d["errors"]
    plain = R.norm(letter)

    # Structure
    if d["greeting"] and re.search(r"to whom it may concern", d["greeting"], re.I):
        fails.append("Greeting: do not use 'To whom it may concern'.")
    if d["sig"]:
        sig_name = d["sig"].split("\n", 1)[1].strip()
        if sig_name != name:
            fails.append(f"Signature name '{sig_name}' is not the applicant's name in profile/applicant.md.")
    if d["bullets"] and not 3 <= len(d["bullets"]) <= 5:
        fails.append(f"{len(d['bullets'])} bullets. Use three to five.")
    labels = []
    for b in d["bullets"]:
        m = re.match(r"\*\*([^*]+?):\*\* (.+)$", b)
        if not m:
            fails.append(f"Bullet lacks a bold label ending in a colon: {b[:50]}")
            continue
        labels.append(m.group(1))
        n = words(m.group(2))
        if n > MAX_BULLET:
            fails.append(f"Bullet '{m.group(1)}' is {n} words. Cut to about 25.")
        elif n > WARN_BULLET:
            warns.append(f"Bullet '{m.group(1)}' is {n} words. About 25 is the aim. One story bullet may run to 40.")
    if d["lead"]:
        if not d["lead"].endswith("."):
            fails.append("The lead-in sentence must end in a period, not a colon.")
        if len(re.findall(r"[.!?](?:\s|$)", d["lead"])) != 1:
            fails.append("The lead-in must be one sentence.")
    if d["opening"]:
        op = " ".join(d["opening"])
        n = words(op)
        if n > MAX_OPENING:
            fails.append(f"Opening is {n} words. Keep it under about {MAX_OPENING}.")
        ns = len(re.findall(r"[.!?](?:\s|$)", op))
        if not 3 <= ns <= 5:
            warns.append(f"Opening has {ns} sentences. The guide asks for three to five.")
        if not re.search(r"applying for your .+ role", op):
            fails.append("The opening must name the role: 'That is why I am applying for your <Role> role.'")
        if re.search(r"\bI have [^.]{0,60},[^.]{0,60}, and [^.]{0,60}, and I want to bring that", op):
            fails.append("The opening lists three strengths ('I have X, Y, and Z, and I want to bring that').")
    if d["close"]:
        if "interview" not in d["close"].lower():
            fails.append("The close must ask for an interview.")
        if not re.search(r"thank", d["close"], re.I):
            fails.append("The close must thank the reader.")
        for lab, val in (("phone number", phone), ("email", email)):
            if val not in d["close"]:
                fails.append(f"The close must give the applicant's {lab} from profile/applicant.md.")
        if not d["close"].rstrip(".").endswith(email):
            fails.append("The letter must end on the contact details (the email is the last thing in the close).")

    # Length
    body = [d["greeting"] or ""] + d["opening"] + [d["lead"] or ""] + d["bullets"] + [d["close"] or ""]
    total = words("\n".join(body)) - words(d["greeting"] or "")
    if total > MAX_WORDS:
        fails.append(f"Body is {total} words. Over {MAX_WORDS}, cut content.")
    elif total > WARN_WORDS:
        warns.append(f"Body is {total} words. About 250 is the aim.")
    elif total < 150:
        warns.append(f"Body is only {total} words. About 250 is the aim.")

    # Style
    if "—" in letter or "–" in letter:
        fails.append("Dashes: no em or en dashes in a letter.")
    if re.search(r"\([^)]*\)", re.sub(r"\(\d{3}\) \d{3}-\d{4}", "", letter)):
        fails.append("Parentheses: no parentheticals.")
    prose = re.sub(r"\*\*[^*]+?:\*\*", "", letter)
    for line in prose.splitlines():
        if ":" in re.sub(r"https?://\S+", "", line):
            fails.append(f"Colon in prose, allowed only after a bold bullet label: '{line.strip()[:60]}'")
    low = plain.lower()
    for w in [*FILLER, *[b.lower() for b in R.BANNED_WORDS]]:
        if re.search(rf"\b{re.escape(w)}\b", low):
            fails.append(f"Banned word or phrase: '{w}'.")
    for pat, msg in BAD_OPENERS:
        if re.search(pat, low):
            fails.append(f"Letter {msg}.")
    extra, has_section = letter_rules(vault)
    rl = R.rules(vault)
    for ph in extra + rl["banned"]:
        if ph.lower() in low:
            fails.append(f"Applicant-banned phrase: '{ph}'.")
    for emp in rl["off"]:
        if emp.lower() in low:
            fails.append(f"Employer kept off applications: '{emp}'.")
    if not has_section:
        warns.append("profile/applicant.md has no '## Letter checks' section. Applicant-specific letter phrases were not checked.")
    if rl["year"]:
        for y in re.findall(r"\b(19\d\d|20\d\d)\b", letter):
            if int(y) < rl["year"]:
                fails.append(f"Year {y} is before the earliest year allowed ({rl['year']}).")
    wa = walk_away(vault)
    if wa and (wa in re.sub(r"[,$]", "", letter) or wa in re.sub(r"[,$]", "", reasoning)):
        fails.append("The private walk-away figure appears in the letter or reasoning file.")
    if re.search(r"\$\s?\d{2,3}(,\d{3}|k\b)|salary|compensation", letter, re.I):
        warns.append("The letter mentions pay. Salary goes in the wrap-up card, not the letter.")

    # Truth: every number must be in the record.
    corpus = record_corpus(vault)
    opening_text = " ".join(d["opening"])
    for tok in sorted(set(NUM.findall(letter))):
        t = tok.strip(".,")
        if len(re.sub(r"\D", "", t)) < 1 or t in corpus:
            continue
        if t in opening_text:
            warns.append(f"Number '{t}' in the opening is not in the record. Allowed only for a sourced company fact.")
        else:
            fails.append(f"Number '{t}' is not in the record (narrative, bases, banks). Never add a metric.")

    # Bullet labels should use the posting's terms.
    ptxt = posting.lower()
    for lab in labels:
        toks = [w for w in re.findall(r"[a-z][a-z+#.-]{2,}", lab.lower()) if w not in ("and", "the", "for")]
        if toks and not any(w[:5] in ptxt for w in toks):
            warns.append(f"Bullet label '{lab}' shares no word with the posting. Use the posting's own term.")

    rf, rw = check_reasoning(vault, app, reasoning, d, plain, appnote)
    return fails + rf, warns + rw, d


def split_row(line):
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    return cells


def check_reasoning(vault, app, reasoning, d, plain, appnote):
    fails, warns = [], []
    fm, body = frontmatter(reasoning)
    opening = fm.get("opening", "")
    if opening not in ("A", "B", "C"):
        fails.append("Reasoning file frontmatter needs 'opening: A', 'B' or 'C'.")
    cf = fm.get("company_fact", "")
    if cf not in ("yes", "no"):
        fails.append("Reasoning file frontmatter needs 'company_fact: yes' or 'no'.")
    if opening == "A" and cf != "yes":
        fails.append("Opening A starts from a company fact, so company_fact must be yes.")
    rows = []
    for line in body.splitlines():
        if line.startswith("|") and not re.match(r"^\|[\s:|-]+\|?$", line):
            rows.append(split_row(line))
    if not rows or [c.lower() for c in rows[0]] != ["part", "letter text", "source", "why"]:
        fails.append("Reasoning table header must be: | Part | Letter text | Source | Why |")
        return fails, warns
    rows = rows[1:]
    expect = len(d["opening"]) + len(d["bullets"]) + (1 if d["close"] else 0)
    if len(rows) != expect:
        fails.append(f"Reasoning table has {len(rows)} rows. Expected {expect}: one per opening paragraph, bullet and the close.")
    heads = narrative_headings(vault)
    has_company_source = False
    for i, r in enumerate(rows, 1):
        if len(r) != 4:
            fails.append(f"Reasoning row {i} does not have four cells.")
            continue
        part, text, source, why = r
        if not why:
            fails.append(f"Reasoning row {i} ({part}) has no reason.")
        t = R.norm(text.strip("\"`"))
        if len(t) < 12 or t not in plain:
            fails.append(f"Reasoning row {i} ({part}): 'Letter text' must quote a run of at least 12 characters from the letter.")
        kind, _, ref = source.partition(":")
        kind, ref = kind.strip().lower(), ref.strip()
        if kind not in SOURCE_KINDS:
            fails.append(f"Reasoning row {i} ({part}): source must start with one of {', '.join(SOURCE_KINDS)}.")
            continue
        if kind == "narrative" and R.norm(ref).lower() not in heads:
            fails.append(f"Reasoning row {i}: narrative heading '{ref}' not found in profile/career-narrative.md.")
        if kind in ("resume", "narrative") and not ref:
            fails.append(f"Reasoning row {i}: '{kind}:' needs a fact ID or heading after the colon.")
        if kind == "company":
            has_company_source = True
            if not re.match(r"https?://\S+$", ref):
                fails.append(f"Reasoning row {i}: a company fact needs its source URL ('company: https://...').")
            if not part.lower().startswith("opening"):
                fails.append(f"Reasoning row {i}: company facts belong in the opening only.")
    if cf == "yes" and not has_company_source:
        fails.append("company_fact is yes but no row has a 'company: <url>' source.")
    if cf == "no" and has_company_source:
        fails.append("A row cites a company source but company_fact is no.")
    # Opening rotation for the same company.
    afm, _ = frontmatter(appnote)
    company = afm.get("company", "")
    apps = Path(vault) / "applications"
    if company and apps.is_dir() and opening in ("A", "B", "C"):
        for other in sorted(p.parent for p in apps.glob("*/*/application.md")):
            if other == app or not (other / "application.md").is_file() or not (other / "cover-letter-reasoning.md").is_file():
                continue
            ofm, _ = frontmatter((other / "application.md").read_text(encoding="utf-8"))
            if ofm.get("company", "").lower() == company.lower():
                rfm, _ = frontmatter((other / "cover-letter-reasoning.md").read_text(encoding="utf-8"))
                if rfm.get("opening") == opening:
                    fails.append(f"{other.name} at the same company already used opening {opening}. Use a different one.")
    return fails, warns


def cmd_check(a):
    try:
        fails, warns, _ = check_letter(a.vault, a.app)
    except R.VaultError as e:
        print(f"ERROR {e}")
        return 2
    print(f"{'FAIL' if fails else 'PASS'}  {a.app}")
    for m in fails:
        print(f"  - {m}")
    for m in warns:
        print(f"  ! {m}")
    if not fails:
        print("  Structure, length, style, record numbers and reasoning table are in order.")
    return 1 if fails else 0


def cmd_facts(a):
    try:
        narr = R.read(a.vault, "career-narrative.md")
    except R.VaultError as e:
        print(f"ERROR {e}")
        return 2
    keys = [m.lower() for m in a.match]
    secs = re.split(r"^(?=#{2,3} )", narr, flags=re.M)
    hits = 0
    for s in secs:
        head = s.splitlines()[0] if s.strip() else ""
        if head.startswith("#") and any(k in s.lower() for k in keys):
            marks = sorted(set(re.findall(r"\*\*(Locked|Open)\b", s)))
            print(f"narrative: {head.lstrip('# ')}  [{', '.join(marks) or 'unmarked'}]")
            hits += 1
    for f in ("bullet-bank.md", "summary-bank.md"):
        try:
            t = R.read(a.vault, f)
        except R.VaultError:
            continue
        cur = ""
        for line in t.splitlines():
            if line.startswith("###"):
                cur = line.lstrip("# ").strip()
            elif line.lstrip().startswith(">") and any(k in line.lower() for k in keys):
                print(f"{f[:-3]}: {cur}: {line.lstrip('> ').strip()[:140]}")
                hits += 1
    print(f"{hits} matches. A Locked section holds what a letter may say. Read it before using a claim. Open is not ready.")
    return 0


def cmd_coedit(a):
    try:
        marked = load(a.before, "marked letter")
        after = load(a.after, "edited letter")
    except R.VaultError as e:
        print(f"ERROR {e}")
        return 2
    pat = re.compile(r"\[([^\[\]]+)\]\{([^{}]+)\}")
    segs = pat.split(marked)
    fixed = segs[0::3]
    n = (len(segs) - 1) // 3
    if n == 0:
        print("FAIL  no [span]{instruction} markup in the marked file.")
        return 1
    rx = "^" + "(.*?)".join(re.escape(s) for s in fixed) + "$"
    fails = []
    if not re.match(rx, after, re.S):
        fails.append("Text outside the marked spans changed, or a marked span's neighbors moved.")
    if pat.search(after):
        fails.append("Coedit markup is still in the edited letter.")
    print(f"{'FAIL' if fails else 'PASS'}  {n} marked span(s)")
    for m in fails:
        print(f"  - {m}")
    return 1 if fails else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--vault", required=True)
    c.add_argument("--app", required=True, help="application folder, relative to the vault")
    f = sub.add_parser("facts")
    f.add_argument("--vault", required=True)
    f.add_argument("--match", action="append", required=True)
    e = sub.add_parser("coedit")
    e.add_argument("--before", required=True)
    e.add_argument("--after", required=True)
    a = ap.parse_args(argv)
    return {"check": cmd_check, "facts": cmd_facts, "coedit": cmd_coedit}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
