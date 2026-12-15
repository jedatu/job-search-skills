#!/usr/bin/env python3
"""Fail if any git-tracked (or staged) file in this repo contains a denylist value.
Run: check-denylist.py [DENYLIST]  (default $JOBHUNT_DENYLIST or ~/.config/job-hunt/denylist.txt)
Prints file:line and the entry number only, never the value. A missing or empty denylist is an error."""
import os
import subprocess
import sys
from pathlib import Path

dl = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("JOBHUNT_DENYLIST") or Path.home() / ".config/job-hunt/denylist.txt")
if not dl.is_file():
    sys.exit(f"denylist missing: {dl} (build it with tools/build-denylist.py <vault>)")
entries = [l.strip().lower() for l in dl.read_text().splitlines() if l.strip()]
if not entries:
    sys.exit(f"denylist is empty: {dl}")
root = subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip()
files = subprocess.check_output(["git", "ls-files", "-co", "--exclude-standard"], cwd=root, text=True).split("\n")
hits = 0
for f in filter(None, files):
    p = Path(root) / f
    if not p.is_file():
        continue
    try:
        lines = p.read_text().splitlines()
    except UnicodeDecodeError:
        continue
    for n, line in enumerate(lines, 1):
        low = line.lower()
        for i, e in enumerate(entries, 1):
            if e in low:
                print(f"DENYLIST HIT {f}:{n} entry #{i}")
                hits += 1
print(f"denylist check: {len(entries)} entries, {len(files)-1} files, {hits} hits")
sys.exit(1 if hits else 0)
