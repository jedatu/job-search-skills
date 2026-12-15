#!/usr/bin/env python3
"""ATS site search helper.
  ats_search.py translate --vault V          print the site: queries as JSON
  ats_search.py harvest --vault V --urls F   F: text file of result URLs, one per line;
                                              print boards not yet in portals.yaml"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import lib  # noqa: E402
from portals import ats_search  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("cmd", choices=["translate", "harvest"])
ap.add_argument("--vault", required=True)
ap.add_argument("--urls")
a = ap.parse_args()
if a.cmd == "translate":
    print(json.dumps(ats_search.translate(lib.load_yaml(a.vault, "profile/searches.yaml")), indent=1))
else:
    if not a.urls:
        sys.exit("harvest needs --urls")
    new = ats_search.harvest(Path(a.urls).read_text().split(), lib.load_yaml(a.vault, "profile/portals.yaml"))
    print(json.dumps(new, indent=1) if new else "{}")
    n = sum(map(len, new.values()))
    print(f"{n} new boards proposed; add them to profile/portals.yaml only with the applicant's approval", file=sys.stderr)
