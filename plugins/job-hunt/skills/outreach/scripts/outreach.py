#!/usr/bin/env python3
"""Checks for the cold-contact file of an application. Standard library only.

  outreach.py check --vault V --app applications/<company>-<role>

Reads contact.md, posting.md and application.md in the application folder plus the vault profile.
Writes nothing. Exit 0 pass, 1 fail, 2 missing file. Nothing here sends anything.
"""
import argparse
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE / "check-resume" / "scripts"))
sys.path.insert(0, str(HERE / "cover-letter" / "scripts"))
import resume_lib as R  # noqa: E402
import cover_letter as C  # noqa: E402

ROLES = ("hiring-manager", "recruiter", "team-member", "referral")
CHANNELS = ("email", "linkedin", "other")
STATUSES = ("drafted", "sent", "replied", "no-reply")
FILLER = ["passionate about", "great fit", "leverage my skills", "hit the ground running",
          "excited to apply", "to whom it may concern", "pick your brain", "quick call", "circle back"]
MAX_SENT, MAX_WORDS, LINKEDIN_MAX = 3, 70, 300
URL = re.compile(r"https?://\S+$")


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


def check_contact(vault, app):
    app = Path(app) if Path(app).is_absolute() else Path(vault) / app
    contact = C.load(app / "contact.md", "applications/.../contact.md")
    posting = C.load(app / "posting.md", "applications/.../posting.md")
    appnote = C.load(app / "application.md", "applications/.../application.md")
    name, phone, email = C.applicant_facts(vault)
    fails, warns = [], []
    fm, body = C.frontmatter(contact)
    afm, _ = C.frontmatter(appnote)

    for k in ("name", "title", "company", "role", "channel", "source_url", "found", "status"):
        if not fm.get(k):
            fails.append(f"contact.md frontmatter needs '{k}'.")
    if fm.get("role") and fm["role"] not in ROLES:
        fails.append(f"role must be one of {', '.join(ROLES)}.")
    if fm.get("channel") and fm["channel"] not in CHANNELS:
        fails.append(f"channel must be one of {', '.join(CHANNELS)}.")
    if fm.get("status") and fm["status"] not in STATUSES:
        fails.append(f"status must be one of {', '.join(STATUSES)}.")
    if fm.get("found") and not re.match(r"^\d{4}-\d{2}-\d{2}$", fm["found"]):
        fails.append("found must be YYYY-MM-DD.")
    if fm.get("source_url") and not URL.match(fm["source_url"]):
        fails.append("source_url must be one https URL for a public page that shows the person holds the role.")
    if fm.get("company") and afm.get("company") and fm["company"].lower() != afm["company"].lower():
        fails.append(f"contact company '{fm['company']}' differs from application.md company '{afm['company']}'.")
    if fm.get("channel") in ("email", "linkedin") and not fm.get("reach"):
        warns.append("No 'reach' (email address or profile URL). The applicant must find it before sending.")
    if fm.get("channel") == "email" and fm.get("reach") and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", fm["reach"]):
        fails.append("reach must be an email address when channel is email.")
    if fm.get("status") == "sent":
        warns.append("status is sent. Only the applicant sets that, after sending by hand.")

    sec = sections(body)
    note = sec.get("note", "")
    why = sec.get("why this person", "")
    if not note:
        fails.append("contact.md needs a '## Note' section holding the message.")
    if not why:
        fails.append("contact.md needs a '## Why this person' section: how the person was found and why they fit.")
    lines = [l.strip() for l in note.splitlines() if l.strip()]
    if note:
        if not re.match(r"^(Hi|Hello) [^,]+,$", lines[0]):
            fails.append("The note must start with a greeting line 'Hi <first name>,'.")
        text = " ".join(lines[1:])
        n_s = len(re.findall(r"[.!?](?:\s|$)", text))
        if not 2 <= n_s <= MAX_SENT:
            fails.append(f"The note has {n_s} sentences. Use two or three.")
        nw = C.words(text)
        if nw > MAX_WORDS:
            fails.append(f"The note is {nw} words. Keep it under {MAX_WORDS}.")
        if not re.search(r"\bI\b", text):
            fails.append("The note is written in the first person ('I').")
        if not text.rstrip().endswith("?") and not re.search(r"\b(would you|could you|are you open)\b", text, re.I):
            fails.append("The note must end with one small, specific ask (a question).")
        if len(re.findall(r"\?", text)) > 1:
            fails.append("The note asks more than one question.")
        role = afm.get("role", "")
        if role and role.lower() not in text.lower():
            fails.append(f"The note must name the role '{role}' from application.md.")
        if fm.get("company") and fm["company"].lower() not in text.lower():
            warns.append("The note does not name the company.")
        if re.search(r"attach|enclosed|my resume|cover letter|https?://", text, re.I):
            fails.append("The note must not attach or link anything. Offer materials only after a reply.")
        if re.search(r"salary|compensation|\$\s?\d", text, re.I):
            fails.append("The note must not mention pay.")
        if fm.get("channel") == "linkedin" and len(note) > LINKEDIN_MAX:
            fails.append(f"A LinkedIn note is limited to {LINKEDIN_MAX} characters. This one is {len(note)}.")
        elif fm.get("channel") == "linkedin" and len(note) > 200:
            warns.append(f"The note is {len(note)} characters. Free LinkedIn accounts allow 200 on a connection request.")
        if "—" in note or "–" in note:
            fails.append("Dashes: no em or en dashes in the note.")
        if re.search(r"\([^)]*\)", note):
            fails.append("Parentheses: no parentheticals in the note.")
        if ":" in re.sub(r"https?://\S+", "", note):
            fails.append("No colons in the note.")
        low = R.norm(note).lower()
        for w in [*FILLER, *[b.lower() for b in R.BANNED_WORDS]]:
            if re.search(rf"\b{re.escape(w)}\b", low):
                fails.append(f"Banned word or phrase: '{w}'.")
        extra, has_section = C.letter_rules(vault)
        rl = R.rules(vault)
        for ph in extra + rl["banned"]:
            if ph.lower() in low:
                fails.append(f"Applicant-banned phrase: '{ph}'.")
        for emp in rl["off"]:
            if emp.lower() in low:
                fails.append(f"Employer kept off applications: '{emp}'.")
        if not has_section:
            warns.append("profile/applicant.md has no '## Letter checks' section. Applicant phrases were checked from '## Resume checks' only.")
        if rl["year"]:
            for y in re.findall(r"\b(19\d\d|20\d\d)\b", note):
                if int(y) < rl["year"]:
                    fails.append(f"Year {y} is before the earliest year allowed ({rl['year']}).")
        sig = lines[-1] if lines else ""
        if sig == name:
            warns.append("The note ends with the applicant's name. A short note needs no signature line.")
        corpus = C.record_corpus(vault)
        for tok in sorted(set(C.NUM.findall(note))):
            t = tok.strip(".,")
            if t and t not in corpus and t not in posting:
                fails.append(f"Number '{t}' is not in the record or the posting. Never add a metric.")
    wa = C.walk_away(vault)
    if wa and wa in re.sub(r"[,$]", "", contact):
        fails.append("The private walk-away figure appears in contact.md.")
    if why:
        if not URL.search(why) and not URL.match(fm.get("source_url", "")):
            warns.append("'Why this person' cites no URL.")
        if len(why) < 40:
            warns.append("'Why this person' is thin. Say how they were found and what they own.")

    # The same person must not be a contact on another application unless the company matches.
    apps = Path(vault) / "applications"
    if fm.get("name") and apps.is_dir():
        for other in sorted(apps.iterdir()):
            oc = other / "contact.md"
            if other == app or not oc.is_file():
                continue
            ofm, _ = C.frontmatter(oc.read_text(encoding="utf-8"))
            if ofm.get("name", "").lower() == fm["name"].lower() and ofm.get("status") in ("drafted", "sent", "replied"):
                warns.append(f"{fm['name']} is already the contact in {other.name}. One note per person; reuse that thread.")
    if afm.get("contacts") is not None and fm.get("name") and fm["name"] not in appnote:
        warns.append("application.md does not list this contact yet. Run track-application update with --contact.")
    return fails, warns


def cmd_check(a):
    try:
        fails, warns = check_contact(a.vault, a.app)
    except R.VaultError as e:
        print(f"ERROR {e}")
        return 2
    print(f"{'FAIL' if fails else 'PASS'}  {a.app}")
    for m in fails:
        print(f"  - {m}")
    for m in warns:
        print(f"  ! {m}")
    if not fails:
        print("  Frontmatter, note shape, style, record numbers and sourcing are in order. Nothing was sent.")
    return 1 if fails else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--vault", required=True)
    c.add_argument("--app", required=True, help="application folder, relative to the vault")
    a = ap.parse_args(argv)
    return cmd_check(a)


if __name__ == "__main__":
    sys.exit(main())
