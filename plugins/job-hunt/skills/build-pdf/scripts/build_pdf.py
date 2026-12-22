#!/usr/bin/env python3
"""Render a tailored resume and cover letter from markdown to PDF.

Requires: reportlab (pip install reportlab). Otherwise standard library.

  build_pdf.py resume --vault V APP_DIR_OR_resume.md [--output P] [--library DIR]
  build_pdf.py letter --vault V APP_DIR_OR_cover-letter.md [--output P] [--date "Month D, YYYY"] [--library DIR]
  build_pdf.py all    --vault V APP_DIR [--library DIR]

Output is rendered beside the markdown as resume.pdf or cover-letter.pdf. When the checks pass it is renamed
to <Name>-<Company>-<kind>-YYYY-MM-DD-HHMM.pdf, the file to upload. A failing PDF keeps the plain name.
PDFs are never committed. --library copies each PDF to a folder, named for upload.
Exit 0 ok, 1 a check failed, 2 missing file or dependency.
"""
import argparse, datetime, re, shutil, subprocess, sys
from pathlib import Path

try:
    from reportlab.lib.colors import HexColor
    from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_RIGHT
    from reportlab.lib.pagesizes import letter as LETTER
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
except ImportError:
    print("build-pdf needs reportlab. Run: pip install reportlab")
    sys.exit(2)

HERE = Path(__file__).resolve().parent
CHECK = HERE.parents[1] / "check-resume" / "scripts" / "check_resume.py"
INK, MUTED, DARK, MEDIUM = HexColor("#1a1a1a"), HexColor("#555555"), HexColor("#333333"), HexColor("#666666")

# Arial on macOS or Windows. Liberation Sans (metric-compatible with Arial) on Linux. Else built-in Helvetica.
FONT_SETS = [
    ("Arial", ["/System/Library/Fonts/Supplemental", "C:/Windows/Fonts"], ["Arial.ttf", "Arial Bold.ttf", "Arial Italic.ttf", "Arial Bold Italic.ttf"], ["arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"]),
    ("Liberation", ["/usr/share/fonts/truetype/liberation", "/usr/share/fonts/liberation"], ["LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf", "LiberationSans-Italic.ttf", "LiberationSans-BoldItalic.ttf"], None),
]
REGULAR, BOLD, ITALIC, FONT_NAME = "Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica"


def _register():
    global REGULAR, BOLD, ITALIC, FONT_NAME
    for fam, dirs, names, alt in FONT_SETS:
        for d in dirs:
            for ns in (names, alt):
                if ns and all((Path(d) / n).exists() for n in ns):
                    faces = [f"{fam}", f"{fam}-Bold", f"{fam}-Italic", f"{fam}-BoldItalic"]
                    for face, n in zip(faces, ns):
                        pdfmetrics.registerFont(TTFont(face, str(Path(d) / n)))
                    pdfmetrics.registerFontFamily(fam, normal=faces[0], bold=faces[1], italic=faces[2], boldItalic=faces[3])
                    REGULAR, BOLD, ITALIC, FONT_NAME = faces[0], faces[1], faces[2], fam
                    return


_register()

MONTH = r"(?:[A-Z][a-z]{2} |\d{2}/)?"
END = rf"(?:{MONTH}\d{{4}}|Present|Current)"
DATE_RANGE = rf"{MONTH}\d{{4}}\s+[–-]\s+{END}"
MONTHS = {"Jan": "January", "Feb": "February", "Mar": "March", "Apr": "April", "May": "May", "Jun": "June",
          "Jul": "July", "Aug": "August", "Sep": "September", "Oct": "October", "Nov": "November", "Dec": "December"}
SIDE = 0.5 * inch
PAD = 6
TEXT_WIDTH = LETTER[0] - 2 * SIDE - 2 * PAD
SECTION_GAP, UNDER_SECTION_GAP = 9, 4
SKILL_LABEL = re.compile(r"^([A-Z][\w /&-]{1,30}):\s+(.*)$")  # same pattern as check-resume
GAPS = {("bullet", "company"): 7, ("body", "company"): 8, ("company", "brands"): 1, ("company", "role"): 2,
        ("brands", "role"): 2, ("role", "role"): 1, ("role", "bullet"): 2, ("bullet", "bullet"): 1.5,
        ("bullet", "body"): 3, ("body", "body"): 4, ("skill", "skill"): 1.5}


def gap(prev, kind):
    if kind == "section":
        return SECTION_GAP
    if prev == "section":
        return UNDER_SECTION_GAP
    return GAPS.get((prev, kind), 2)


def spaced(f, pts):
    f.getSpaceBefore = lambda: pts
    f.getSpaceAfter = lambda: 0
    return f


def xml(t):
    for a, b in (("’", "'"), ("‘", "'"), ("“", '"'), ("”", '"'), ("—", "-")):
        t = t.replace(a, b)
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def rich(t):
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", xml(t))


def company_markup(c):
    head, sep, tail = c.partition(", ")
    if not sep or tail.lower().startswith(("inc", "llc", "ltd")):
        return f"<b>{xml(c.upper())}</b>"
    return f"<b>{xml(head.upper())}</b>, {xml(tail)}"


def long_dates(d):
    names = list(MONTHS.values())
    d = re.sub(r"\b(\d{2})/(\d{4})\b", lambda m: f"{names[int(m.group(1)) - 1]} {m.group(2)}", d)
    d = re.sub(r"\s+–\s+", " - ", d)
    return re.sub(r"\b([A-Z][a-z]{2})\b", lambda m: MONTHS.get(m.group(1), m.group(1)), d)


def span(ranges):
    starts, ends = [], []
    for r in ranges:
        s, e = re.split(r"\s+[–-]\s+", r)
        starts.append(s); ends.append(e)
    def key(d):
        if d in ("Present", "Current"):
            return (9999, 0)
        return (int(d[-4:]), list(MONTHS).index(d[:3]) if d[:3] in MONTHS else 0)
    return f"{min(starts, key=key)} - {max(ends, key=key)}"


def split_role(raw):
    t = re.sub(r"\*+", "", raw).strip()
    m = re.match(rf"^(.*?)({DATE_RANGE})$", t)
    return (m.group(1).strip(), m.group(2).strip()) if m else (t, "")


def styles():
    def ps(name, font=REGULAR, size=9.5, lead=11.8, **kw):
        kw.setdefault("textColor", INK)
        return ParagraphStyle(name, fontName=font, fontSize=size, leading=lead, **kw)
    return {
        "name": ps("name", BOLD, 17, 21, alignment=TA_CENTER), "contact": ps("contact", alignment=TA_CENTER),
        "section": ps("section", BOLD, 10.5, 13, alignment=TA_CENTER), "body": ps("body", alignment=TA_JUSTIFY),
        "dates": ps("dates", BOLD, alignment=TA_RIGHT), "brands": ps("brands", ITALIC, 9, 11.5, textColor=MUTED),
        "role": ps("role"), "skill": ps("skill"), "bullet": ps("bullet", lead=11.4, leftIndent=16, bulletIndent=5, bulletFontName=REGULAR),
    }


def dated_row(left, dates, st):
    w = pdfmetrics.stringWidth(dates, st.fontName, st.fontSize) + 4
    row = Table([[left, Paragraph(xml(dates), st)]], colWidths=[TEXT_WIDTH - w, w])
    row.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM")] + [(k, (0, 0), (-1, -1), 0) for k in
                 ("LEFTPADDING", "RIGHTPADDING", "TOPPADDING", "BOTTOMPADDING")]))
    return row


def role_line(st, raw):
    title, dates = split_role(raw)
    t = f"<b>{xml(title)}</b>"
    if dates:
        t += f", {xml(long_dates(dates))}"
    return Paragraph(t, st["role"])


def header_of(lines):
    """(name, target title, contact parts, index after header)."""
    i, n = 0, len(lines)
    while i < n and not lines[i].strip(): i += 1
    if i >= n or not lines[i].startswith("# "):
        raise ValueError("resume has no '# Name' line")
    name = lines[i][2:].strip(); i += 1
    while i < n and not lines[i].strip(): i += 1
    target = ""
    if i < n and not lines[i].startswith("#"):
        target = lines[i].strip(); i += 1
    while i < n and not lines[i].strip(): i += 1
    parts = []
    if i < n and not lines[i].startswith("#"):
        parts = [p.strip() for p in lines[i].split("|")]; i += 1
    return name, target, parts, i


def render_resume(src, out):
    lines = src.read_text().splitlines()
    st = styles()
    name, target, parts, i = header_of(lines)
    story = [Paragraph(xml(name.upper()), st["name"])]
    # Contact prints as plain text on two centered lines. Link annotations are left off on purpose:
    # Workday dumped them into the middle of a job description.
    for chunk in (parts[:2], parts[2:]):
        if chunk:
            story.append(spaced(Paragraph("  |  ".join(xml(p) for p in chunk), st["contact"]), 1))
    prev = "header"

    def add(f, kind):
        nonlocal prev
        story.append(spaced(f, gap(prev, kind))); prev = kind

    add(Paragraph(xml((target or "Resume").upper()), st["section"]), "section")
    n = len(lines)
    section = ""
    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1; continue
        if line.startswith("## "):
            h = line[3:].strip()
            section = h.lower()
            if h.lower() != "summary":
                add(Paragraph(xml(h.upper()), st["section"]), "section")
            i += 1; continue
        if line.startswith("### "):
            company, _, loc = (p.strip() for p in line[4:].partition("|"))
            i += 1
            while i < n and not lines[i].strip(): i += 1
            dates = ""
            if i < n and re.fullmatch(DATE_RANGE, lines[i].strip()):
                dates = lines[i].strip(); i += 1
            while i < n and not lines[i].strip(): i += 1
            brands = []
            while i < n and lines[i].strip() and not lines[i].startswith(("#", "- ", "**")):
                brands.append(lines[i].strip()); i += 1
            roles = []
            while i < n:
                if not lines[i].strip():
                    i += 1; continue
                if lines[i].startswith("**"):
                    roles.append(lines[i]); i += 1; continue
                break
            rd = [split_role(r)[1] for r in roles if split_role(r)[1]]
            if not dates and len(rd) > 1:
                dates = span(rd)
            block = [spaced(dated_row(Paragraph(company_markup(company) + (f" | {xml(loc)}" if loc else ""), st["role"]),
                                      long_dates(dates), st["dates"]), gap(prev, "company"))]
            kind = "company"
            for b in brands:
                block.append(spaced(Paragraph(rich(b), st["brands"]), gap(kind, "brands"))); kind = "brands"
            for r in roles:
                block.append(spaced(role_line(st, r), gap(kind, "role"))); kind = "role"
            if i < n and lines[i].startswith("- "):
                block.append(spaced(Paragraph(rich(lines[i][2:].strip()), st["bullet"], bulletText="•"), gap(kind, "bullet")))
                kind = "bullet"; i += 1
            story.append(KeepTogether(block)); prev = kind
            continue
        if line.startswith("**") and "** | " not in line:
            add(role_line(st, line), "role"); i += 1; continue
        if line.startswith("- "):
            add(Paragraph(rich(line[2:].strip()), st["bullet"], bulletText="•"), "bullet"); i += 1; continue
        label = SKILL_LABEL.match(line.strip()) if section == "skills" else None
        if label:
            add(Paragraph(f"<b>{xml(label.group(1))}:</b> {rich(label.group(2))}", st["skill"]), "skill"); i += 1; continue
        add(Paragraph(rich(line.strip()), st["body"]), "body"); i += 1
    doc = SimpleDocTemplate(str(out), pagesize=LETTER, leftMargin=SIDE, rightMargin=SIDE,
                            topMargin=0.45 * inch, bottomMargin=0.45 * inch,
                            # Uncompressed: Workday's upload endpoint returned 403 to a compressed resume.
                            pageCompression=0, title=f"{name}, {target}".strip(", "), author=name)
    doc.build(story)
    return doc.page


def letter_blocks(text):
    blocks, cur = [], []
    for line in text.splitlines() + [""]:
        s = line.strip()
        if s.startswith("- "):
            if cur: blocks.append(("body", cur)); cur = []
            blocks.append(("bullet", [s[2:]]))
        elif s:
            cur.append(s)
        elif cur:
            blocks.append(("body", cur)); cur = []
    return blocks


def contact_from_resume(resume_md):
    lines = resume_md.read_text().splitlines()
    name, _, parts, _ = header_of(lines)
    email = next((p for p in parts if re.fullmatch(r"[^@\s]+@[^@\s]+\.\w+", p)), None)
    phone = next((p for p in parts if re.fullmatch(r"\(\d{3}\) \d{3}-\d{4}", p)), None)
    li = next((p for p in parts if "linkedin.com/" in p), None)
    url = "https://www." + re.sub(r"^(https?://)?(www\.)?", "", li) if li else None  # some boards need "www."
    return name, email, phone, url


def strip_front(text):
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end != -1:
            text = text[end + 4:]
    return "\n".join(l for l in text.splitlines() if not l.startswith("#"))


def render_letter(src, out, contact_src, date_text):
    name, email, phone, url = contact_from_resume(contact_src)
    f = lambda n, **k: ParagraphStyle(n, **{"fontName": REGULAR, "textColor": INK, **k})
    NAME = f("n", fontSize=22, leading=26, alignment=TA_CENTER, textColor=DARK)
    CONTACT = f("c", fontSize=10, leading=13, alignment=TA_CENTER, textColor=MEDIUM)
    DATE = f("d", fontSize=10.5, leading=13.5, alignment=TA_RIGHT)
    BODY = f("b", fontSize=10.5, leading=13.5, spaceAfter=9)
    BUL = ParagraphStyle("bu", parent=BODY, leftIndent=16, bulletIndent=4, spaceAfter=4, bulletFontName=REGULAR)
    bits = []
    if email: bits.append(f'<link href="mailto:{xml(email)}">{xml(email)}</link>')
    if phone: bits.append(xml(phone))
    if url: bits.append(f'<link href="{xml(url)}">LinkedIn</link>')
    blocks = letter_blocks(strip_front(src.read_text()))
    story = [Paragraph(xml(name), NAME), Paragraph(" | ".join(bits), CONTACT), Spacer(1, 24),
             Paragraph(xml(date_text), DATE), Spacer(1, 10)]
    for k, (kind, ls) in enumerate(blocks):
        if kind == "bullet":
            story.append(Paragraph(rich(ls[0]), BUL, bulletText="•"))
            if k + 1 == len(blocks) or blocks[k + 1][0] != "bullet":
                story.append(Spacer(1, BODY.spaceAfter - BUL.spaceAfter))
        else:
            story.append(Paragraph("<br/>".join(rich(l) for l in ls), BODY))
    m = 0.9 * inch - PAD
    doc = SimpleDocTemplate(str(out), pagesize=LETTER, leftMargin=m, rightMargin=m, topMargin=m, bottomMargin=m,
                            initialFontName=REGULAR, pageCompression=0, title=f"{name}, Cover Letter", author=name)
    doc.build(story)
    middle = blocks[1:-1] if len(blocks) > 2 else blocks
    words = sum(len(re.sub(r"\*\*", "", l).split()) for _, ls in middle for l in ls)
    return doc.page, words, name


def slug(s):
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-")


def company_of(folder):
    """Company from the packet's application.md, else the folder name."""
    note = Path(folder) / "application.md"
    if note.exists():
        m = re.search(r"^company:\s*\"?([^\"\n]+?)\"?\s*$", note.read_text(), re.M)
        if m:
            return m.group(1)
    return Path(folder).name


def upload_name(name, company, kind, when):
    """Short upload name: <Name>-<Company>-<resume|cover-letter>-YYYY-MM-DD-HHMM.pdf."""
    return f"{slug(name)}-{slug(company)}-{kind}-{when:%Y-%m-%d-%H%M}.pdf"


def upload_copy(pdf, name, kind, lib=None):
    """Rename the checked PDF to its upload name, replacing older copies of this kind, and copy it to lib."""
    folder = Path(pdf).parent
    stem = f"{slug(name)}-{slug(company_of(folder))}-{kind}-"
    for old in folder.glob(stem + "*.pdf"):
        if re.fullmatch(re.escape(stem) + r"\d{4}-\d\d-\d\d-\d{4}\.pdf", old.name):
            old.unlink()
    dest = folder / upload_name(name, company_of(folder), kind, datetime.datetime.now())
    Path(pdf).replace(dest)
    print(f"renamed after checks: {dest}")
    if lib:
        lib = Path(lib); lib.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(dest, lib / dest.name)
        print(f"library: {lib / dest.name}")


def resolve(arg, fname):
    p = Path(arg)
    p = p / fname if p.is_dir() else p
    if not p.exists():
        print(f"missing: {p}"); sys.exit(2)
    return p.resolve()


def do_resume(a):
    src = resolve(a.target, "resume.md")
    out = Path(a.output).resolve() if a.output else src.with_suffix(".pdf")
    pages = render_resume(src, out)
    print(f"{out}: {pages} page(s), font {FONT_NAME}")
    rc = 0
    if pages != 2:
        print(f"FAIL: resume is {pages} pages, not two. Drop the weakest bullets in tailor-resume. Do not shrink the type."); rc = 1
    if CHECK.exists() and out == src.with_suffix(".pdf"):
        r = subprocess.run([sys.executable, str(CHECK), "--vault", a.vault, str(src)], capture_output=True, text=True)
        print(r.stdout.strip())
        rc = rc or (1 if r.returncode else 0)
    if rc == 0 and out == src.with_suffix(".pdf"):
        upload_copy(out, header_of(src.read_text().splitlines())[0], "resume", a.library)
    return rc


def do_letter(a):
    src = resolve(a.target, "cover-letter.md")
    resume = src.parent / "resume.md"
    if not resume.exists():
        resume = Path(a.vault) / "profile" / "resume-em.md"
    if not resume.exists():
        print(f"missing: resume.md beside the letter, and {resume}"); sys.exit(2)
    out = Path(a.output).resolve() if a.output else src.with_suffix(".pdf")
    t = datetime.date.today()
    pages, words, name = render_letter(src, out, resume, a.date or f"{t:%B} {t.day}, {t.year}")
    print(f"{out}: {pages} page(s), {words} body words, font {FONT_NAME}")
    rc = 0
    if pages > 1:
        print("FAIL: letter runs past one page. Cut content. Do not shrink the type."); rc = 1
    if words >= 350:
        print("WARNING: the guide caps body words under 350.")
    if rc == 0 and out == src.with_suffix(".pdf"):
        upload_copy(out, name, "cover-letter", a.library)
    return rc


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["resume", "letter", "all"])
    ap.add_argument("target", help="application folder, or the markdown file")
    ap.add_argument("--vault", required=True)
    ap.add_argument("--output"); ap.add_argument("--date"); ap.add_argument("--library")
    a = ap.parse_args()
    if not (Path(a.vault) / "profile").is_dir():
        print(f"missing: {a.vault}/profile"); return 2
    if a.cmd == "resume": return do_resume(a)
    if a.cmd == "letter": return do_letter(a)
    if not Path(a.target).is_dir():
        print("all needs an application folder"); return 2
    a.output = None
    return max(do_resume(a), do_letter(a))


if __name__ == "__main__":
    sys.exit(main())
