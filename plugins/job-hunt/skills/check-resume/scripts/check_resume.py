#!/usr/bin/env python3
"""Check resume markdown files against the vault's approved wording.

Usage: check_resume.py --vault <vault> <resume.md> [more.md ...]

Every summary sentence, skill, job heading, date line, title and bullet must be word for
word in resume-em.md, resume-ic.md, the bullet bank or the summary bank. Bold markers are
stripped first. Only the header title is free text. Also checks one wording per fact ID and
summary slot, the pairing rules, house style, light bold, and the PDF page count when a PDF
sits beside the markdown. Reads files, prints a report, changes nothing.
Exit 0 on pass, 1 on any failure, 2 on a missing vault file.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import resume_lib as R  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vault", required=True)
    ap.add_argument("files", nargs="+")
    a = ap.parse_args(argv)
    try:
        p, rl = R.pool(a.vault), R.rules(a.vault)
    except R.VaultError as e:
        print(f"ERROR {e}")
        return 2
    bad = False
    for f in a.files:
        path = Path(f)
        if not path.exists():
            print(f"FAIL  {f}\n  file not found.")
            bad = True
            continue
        fails, warns = R.check(a.vault, path, p, rl)
        print(f"{'FAIL' if fails else 'PASS'}  {f}")
        for m in fails:
            print(f"  - {m}")
        for m in warns:
            print(f"  ! {m}")
        if not fails:
            print("  Every summary sentence, bullet and skill is approved wording.")
        bad = bad or bool(fails)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
