#!/usr/bin/env python3
"""Checks for cover letters and their reasoning files. Standard library only.

  cover_letter.py check  --vault V --app applications/YYYY-MM/<company>-<role>
  cover_letter.py table  --vault V --app applications/YYYY-MM/<company>-<role>
  cover_letter.py facts  --vault V --match WORD [--match WORD ...]
  cover_letter.py coedit --before MARKED.md --after NEW.md

check:  reads cover-letter.md, cover-letter-reasoning.md, posting.md and application.md in the
        application folder, plus the vault profile. Fails unless the opening is the approved frame
        sentence, an approved hook or none, and the role line; every bullet is a bullet bank wording
        copied exactly; and the lead-in and close are the fixed wording. Writes nothing.
        Exit 0 pass, 1 fail, 2 missing file.
table:  prints the table for the reply: each opening paragraph and bullet, and the posting's words it answers.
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
NUM = re.compile(r"\$?\d[\d,]*(?:\.\d+)?(?:\+|%|[kKM]\b)?")
MAX_WORDS, WARN_WORDS, MAX_OPENING = 350, 300, 110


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


LEAD_IN = "Here are a few examples of how my experience matches what you are looking for."
CLOSE = ("Thank you for your consideration. I would welcome an interview and hope to hear from you. "
         "You can reach me at {phone} or {email}.")
ROLE_LINE = re.compile(r"That is why I am applying for your (.+) role\.$")
HOOK_STATES = ("approved", "none", "pending")


def frame_sentence(wording):
    """'Senior engineering manager with ...' -> 'I am a senior engineering manager with ...'."""
    w = R.norm(wording).rstrip(".")
    w = w[:1].lower() + w[1:]
    return f"I am {'an' if w[:1] in 'aeiou' else 'a'} {w}."


def summary_frames(vault):
    """{frame sentence: slot} for every summary bank wording that is one sentence."""
    out = {}
    for sid, e in R.read_bank(vault, "summary-bank.md").items():
        for u in e["uses"]:
            if len(u["lines"]) == 1:
                out[frame_sentence(u["lines"][0])] = sid
    return out


def split_opening(op, frames):
    """Return (frame, hook, role_line, errors) for the opening paragraph."""
    op = R.norm(op)
    errs = []
    frame = next((f for f in sorted(frames, key=len, reverse=True) if op.startswith(f)), None)
    if not frame:
        errs.append("The opening must start with 'I am a' plus a summary bank wording copied exactly, "
                    "for example the s-opener for the track.")
    rest = op[len(frame):].strip() if frame else op
    m = re.search(r"(?:^|(?<=[.!?]) )That is why I am applying for your .+ role\.$", rest)
    if not m:
        errs.append("The opening must end with 'That is why I am applying for your <Role> role.'")
        return frame, "", "", errs
    return frame, rest[:m.start()].strip(), m.group(0).strip(), errs


def check_letter(vault, app):
    app = Path(vault) / app if not Path(app).is_absolute() else Path(app)
    letter = load(app / "cover-letter.md", "applications/.../cover-letter.md")
    reasoning = load(app / "cover-letter-reasoning.md", "applications/.../cover-letter-reasoning.md")
    posting = load(app / "posting.md", "applications/.../posting.md")
    appnote = load(app / "application.md", "applications/.../application.md")
    name, phone, email = applicant_facts(vault)
    bullet_ids = R.id_index(R.read_bank(vault, "bullet-bank.md"))
    frames = summary_frames(vault)
    fails, warns = [], []
    d = parse_letter(letter)
    fails += d["errors"]
    plain = R.norm(letter)
    d.update(frame=None, hook="", role_line="", bullet_facts=[])

    # Greeting and signature
    if d["greeting"] and re.search(r"to whom it may concern", d["greeting"], re.I):
        fails.append("Greeting: do not use 'To whom it may concern'.")
    if d["sig"]:
        sig_name = d["sig"].split("\n", 1)[1].strip()
        if sig_name != name:
            fails.append(f"Signature name '{sig_name}' is not the applicant's name in profile/applicant.md.")

    # Opening: approved frame sentence, optional approved hook, fixed role line.
    if d["opening"]:
        if len(d["opening"]) != 1:
            fails.append("The opening must be one paragraph.")
        d["frame"], d["hook"], d["role_line"], errs = split_opening(" ".join(d["opening"]), frames)
        fails += errs
        n = words(" ".join(d["opening"]))
        if n > MAX_OPENING:
            fails.append(f"Opening is {n} words. Keep it under about {MAX_OPENING}.")
        m = ROLE_LINE.search(d["role_line"])
        role = frontmatter(appnote)[0].get("role", "")
        if m and role and R.norm(m.group(1)).lower() != R.norm(role).lower():
            warns.append(f"The role line names '{m.group(1)}' but application.md says '{role}'.")

    # Lead-in and close are fixed wording.
    if d["lead"] is not None and R.norm(d["lead"]) != LEAD_IN:
        fails.append(f"The lead-in must be exactly: '{LEAD_IN}'")
    if d["close"]:
        want = CLOSE.format(phone=phone, email=email)
        if R.norm(d["close"]) != want:
            fails.append(f"The close must be exactly the standard close: '{want}' No location or other line.")

    # Bullets: bold label, then a bullet bank wording copied exactly, each fact once.
    if d["bullets"] and not 3 <= len(d["bullets"]) <= 5:
        fails.append(f"{len(d['bullets'])} bullets. Use three to five.")
    labels, seen = [], set()
    for b in d["bullets"]:
        m = re.match(r"\*\*([^*]+?):\*\* (.+)$", b)
        if not m:
            fails.append(f"Bullet lacks a bold label ending in a colon: {b[:50]}")
            d["bullet_facts"].append((None, None))
            continue
        labels.append(m.group(1))
        hit = bullet_ids.get(R.norm(m.group(2)))
        if not hit:
            near = R.closest(R.norm(m.group(2)), bullet_ids)
            fails.append(f"Bullet '{m.group(1)}' is not a bullet bank wording copied exactly."
                         + (f" Closest: '{near}'" if near else ""))
            d["bullet_facts"].append((m.group(1), None))
            continue
        fid = hit[0]
        if fid in seen:
            fails.append(f"Bullet '{m.group(1)}' uses fact {fid} a second time. Use each fact once.")
        seen.add(fid)
        d["bullet_facts"].append((m.group(1), fid))

    # Length
    body = d["opening"] + [d["lead"] or ""] + d["bullets"] + [d["close"] or ""]
    total = words("\n".join(body))
    if total > MAX_WORDS:
        fails.append(f"Body is {total} words. Over {MAX_WORDS}, pick shorter bank bullets or fewer of them.")
    elif total > WARN_WORDS:
        warns.append(f"Body is {total} words. About 250 is the aim. Pick shorter bank bullets.")

    # Style, mainly for the hook. Bank text is already approved.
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
        fails.append("The letter mentions pay. Salary goes in the wrap-up card, not the letter.")

    # Bullet labels should use the posting's terms.
    ptxt = posting.lower()
    for lab in labels:
        toks = [w for w in re.findall(r"[a-z][a-z+#.-]{2,}", lab.lower()) if w not in ("and", "the", "for")]
        if toks and not any(w[:5] in ptxt for w in toks):
            warns.append(f"Bullet label '{lab}' shares no word with the posting. Use the posting's own term.")

    rf, rw = check_reasoning(vault, reasoning, d, plain, frames, posting)
    return fails + rf, warns + rw, d


def split_row(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


HEADER = ["part", "letter text", "posting", "source", "why"]


def reasoning_rows(reasoning):
    fm, body = frontmatter(reasoning)
    rows = [split_row(l) for l in body.splitlines()
            if l.startswith("|") and not re.match(r"^\|[\s:|-]+\|?$", l)]
    return fm, rows


def check_reasoning(vault, reasoning, d, plain, frames, posting):
    """Rows, in order: Opening, Hook (only when approved), one 'Bullet: <label>' per bullet, Close.

    Posting holds the posting's exact words that the part gives evidence for. Close has '-'."""
    fails, warns = [], []
    fm, rows = reasoning_rows(reasoning)
    hook = fm.get("hook", "")
    if hook not in HOOK_STATES:
        fails.append("Reasoning file frontmatter needs 'hook: approved', 'none' or 'pending'.")
    if hook == "pending":
        fails.append("The hook is waiting for the applicant. Propose one, get their approval or 'no hook', "
                     "then set hook to approved or none.")
    if hook in ("none", "pending") and d["hook"]:
        fails.append(f"hook is {hook}, but the opening has text between the frame sentence and the role line.")
    if hook == "approved" and not d["hook"]:
        fails.append("hook is approved, but the opening has no hook between the frame sentence and the role line.")
    if not rows or [c.lower() for c in rows[0]] != HEADER:
        fails.append("Reasoning table header must be: | Part | Letter text | Posting | Source | Why |")
        return fails, warns
    rows = rows[1:]
    expect = ["Opening"] + (["Hook"] if hook == "approved" else []) \
        + [f"Bullet: {lab}" for lab, _ in d["bullet_facts"] if lab] + (["Close"] if d["close"] else [])
    got = [r[0] if r else "" for r in rows]
    if [g.lower() for g in got] != [e.lower() for e in expect]:
        fails.append("Reasoning rows must be, in order: " + ", ".join(expect) + ". Found: " + ", ".join(got))
        return fails, warns
    facts = {f"bullet: {lab}".lower(): fid for lab, fid in d["bullet_facts"] if lab}
    ptext = R.norm(frontmatter(posting)[1]).lower()
    for i, r in enumerate(rows, 1):
        if len(r) != 5:
            fails.append(f"Reasoning row {i} does not have five cells.")
            continue
        part, text, quote, source, why = r
        pl = part.lower()
        q = R.norm(quote.strip("\"`")).lower()
        if pl == "close":
            if q not in ("", "-"):
                fails.append(f"Reasoning row {i} (Close): the Posting cell is '-'. The close answers nothing in the posting.")
        elif len(q) < 12 or q not in ptext:
            fails.append(f"Reasoning row {i} ({part}): 'Posting' must quote at least 12 characters of the posting's "
                         "exact words that this part gives evidence for.")
        if not why:
            fails.append(f"Reasoning row {i} ({part}) has no reason. Say which posting requirement it answers.")
        t = R.norm(text.strip("\"`"))
        if len(t) < 12 or t not in plain:
            fails.append(f"Reasoning row {i} ({part}): 'Letter text' must quote a run of at least 12 characters from the letter.")
        kind, _, ref = source.partition(":")
        kind, ref = kind.strip().lower(), ref.strip()
        if pl == "opening":
            slot = frames.get(d["frame"] or "")
            if kind != "summary" or not slot or ref != slot:
                fails.append(f"Reasoning row {i} (Opening): source must be 'summary: {slot or '<slot>'}', "
                             "the summary bank slot of the frame sentence.")
        elif pl == "hook":
            if kind == "company":
                if not re.match(r"https?://\S+$", ref):
                    fails.append(f"Reasoning row {i} (Hook): a company fact needs its source URL ('company: https://...').")
            elif kind != "applicant":
                fails.append(f"Reasoning row {i} (Hook): source must be 'applicant' or 'company: <https URL>'.")
            if R.norm(text.strip("\"`")) != R.norm(d["hook"]):
                fails.append(f"Reasoning row {i} (Hook): 'Letter text' must be the whole approved hook as it stands in the letter.")
        elif pl.startswith("bullet:"):
            fid = facts.get(pl)
            if fid and (kind != "resume" or ref != fid):
                fails.append(f"Reasoning row {i} ({part}): source must be 'resume: {fid}', the bank fact the bullet copies.")
        elif pl == "close" and kind != "fixed":
            fails.append(f"Reasoning row {i} (Close): source must be 'fixed'.")
    # Numbers in the hook must be in the record unless the hook cites a company source.
    corpus = record_corpus(vault)
    company = any(r[0].lower() == "hook" and r[3].lower().startswith("company") for r in rows if len(r) == 5)
    for tok in sorted(set(NUM.findall(d["hook"]))):
        tok = tok.strip(".,")
        if tok and tok not in corpus and not company:
            fails.append(f"Number '{tok}' in the hook is not in the record and has no company source.")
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
        print("  Frame, hook, bank bullets, fixed lead-in and close, style and reasoning table are in order.")
    return 1 if fails else 0


def cmd_table(a):
    """Print the table shown to the applicant: each opening paragraph or bullet, and the posting words it answers."""
    app = Path(a.vault) / a.app
    try:
        letter = load(app / "cover-letter.md", "applications/.../cover-letter.md")
        fm, rows = reasoning_rows(load(app / "cover-letter-reasoning.md", "applications/.../cover-letter-reasoning.md"))
    except R.VaultError as e:
        print(f"ERROR {e}")
        return 2
    d = parse_letter(letter)
    q = {r[0].lower(): r[2] for r in rows[1:] if len(r) == 5}
    opening = " ".join(R.norm(p) for p in d["opening"])
    oq = "; ".join(x for x in (q.get("opening", ""), q.get("hook", "")) if x and x != "-")
    print("| Letter text | Posting |\n| --- | --- |")
    print(f"| {opening} | {oq} |")
    for b in d["bullets"]:
        m = re.match(r"\*\*([^*]+?):\*\*", b)
        lab = m.group(1).lower() if m else ""
        print(f"| {R.norm(b) if not m else b} | {q.get('bullet: ' + lab, '')} |")
    return 0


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
    t = sub.add_parser("table")
    t.add_argument("--vault", required=True)
    t.add_argument("--app", required=True, help="application folder, relative to the vault")
    f = sub.add_parser("facts")
    f.add_argument("--vault", required=True)
    f.add_argument("--match", action="append", required=True)
    e = sub.add_parser("coedit")
    e.add_argument("--before", required=True)
    e.add_argument("--after", required=True)
    a = ap.parse_args(argv)
    return {"check": cmd_check, "table": cmd_table, "facts": cmd_facts, "coedit": cmd_coedit}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
