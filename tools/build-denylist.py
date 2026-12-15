#!/usr/bin/env python3
"""Build the local denylist from a vault's profile/. Run: build-denylist.py VAULT [OUT]
OUT defaults to $JOBHUNT_DENYLIST or ~/.config/job-hunt/denylist.txt. The file is never committed.
Takes: values of '- Label: value' lines in the Identity and contact and Job mail sections of
profile/applicant.md, plus every email address and phone number found anywhere in profile/."""
import os
import re
import sys
from pathlib import Path

if len(sys.argv) < 2:
    sys.exit(__doc__)
vault = Path(sys.argv[1])
out = Path(sys.argv[2] if len(sys.argv) > 2 else os.environ.get("JOBHUNT_DENYLIST") or Path.home() / ".config/job-hunt/denylist.txt")
app = vault / "profile" / "applicant.md"
if not app.is_file():
    sys.exit(f"missing vault file: {app}")
vals, sect = set(), ""
for line in app.read_text().splitlines():
    if line.startswith("## "):
        sect = line[3:].strip().lower()
    m = re.match(r"- [^:]+:\s*(.+)", line)
    if m and sect in ("identity and contact", "job mail"):
        vals.add(m.group(1).strip())
for f in (vault / "profile").rglob("*"):
    if f.is_file() and f.suffix in (".md", ".yaml", ".yml"):
        t = f.read_text(errors="ignore")
        vals.update(re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", t))
        vals.update(re.findall(r"\(?\b\d{3}\)?[ .-]\d{3}[ .-]\d{4}\b", t))
vals = {v for v in vals if len(v) >= 5 and v.lower() not in ("none", "n/a")}
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text("\n".join(sorted(vals)) + "\n")
out.chmod(0o600)
print(f"{len(vals)} denylist entries written to {out}")
