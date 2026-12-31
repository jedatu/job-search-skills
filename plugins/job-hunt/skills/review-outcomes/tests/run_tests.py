#!/usr/bin/env python3
"""Offline tests against examples/vault. Run: python3 -I tests/run_tests.py (from the skill folder)."""
import json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
VAULT_SRC = SKILL.parents[3] / "examples" / "vault"
sys.path.insert(0, str(SKILL.parent / "ingest-postings" / "scripts"))
import ledger  # noqa: E402


def line(key, score, decision, reasons, outcome=None, source="greenhouse", title="Staff Engineer", v=1):
    return {"key": key, "url": f"https://x.example.com/{key}", "company": "Initech Systems", "title": title, "source": source,
            "found": "2026-12-10", "score": score, "reasons": reasons, "decision": decision, "outcome": outcome, "criteria_v": v}


REVIEW = """---
date: 2026-12-20
criteria_v_before: 1
criteria_v_after: {after}
---
## Proposals
### P1 Lower cutoff
Change: defaults shortlist_min 60 to 55
Evidence: 6 picks below 60
Risk: more noise
Decision: {dec}
{appr}
"""


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = self.tmp / "vault"
        shutil.copytree(VAULT_SRC, self.vault)
        (self.vault / "postings" / "ledger").mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_cmd(self, *args):
        return subprocess.run([sys.executable, str(SKILL / "scripts/review_outcomes.py"), *args], capture_output=True, text=True)

    def evidence(self):
        js = self.tmp / "e.json"
        r = self.run_cmd("evidence", "--vault", str(self.vault), "--json", str(js))
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(js.read_text())

    def test_empty_ledger(self):
        e = self.evidence()
        self.assertEqual(e["counts"]["ledger_lines"], 0)
        self.assertIsNone(e["calibration"]["share_of_picks_above_cutoff"])

    def test_missing_ledger_fails(self):
        shutil.rmtree(self.vault / "postings")
        r = self.run_cmd("evidence", "--vault", str(self.vault))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("missing vault folder", r.stderr)

    def test_calibration_and_outcomes(self):
        rows = [line("a", 80, "picked", ["skills:strong"], "interview"), line("b", 40, "picked", ["skills:missing:go"], "rejection"),
                line("c", 70, "passed", ["loc:relocation"]), line("d", 30, None, ["gate:non_us"]),
                line("f", 90, "passed", [], "closed"),  # closed, not declined: never a high pass
                line("e", None, "picked", [], "screen", source="old", title="Engineering Manager")]
        ledger.append_lines(self.vault, "2026-12", rows)
        e = self.evidence()
        c = e["calibration"]
        self.assertEqual((c["picks_scored"], c["picks_at_or_above_cutoff"]), (2, 1))
        self.assertEqual([x["key"] for x in c["low_picks"]], ["b"])
        self.assertEqual([x["key"] for x in c["high_passes"]], ["c"])
        self.assertEqual((c["high_scores"], c["high_scores_picked"]), (3, 1))
        self.assertEqual((e["counts"]["passed"], e["counts"]["closed"]), (1, 1))
        bands = {b["band"]: b for b in e["bands"]}
        self.assertEqual(bands["75-100"]["picked"], 1)
        self.assertEqual({g["code"]: g["postings"] for g in e["gates"]}, {"gate:non_us": 1})
        src = {g["name"]: g for g in e["outcomes"]["by_source"]}
        self.assertEqual(src["old"]["advanced"], 1)
        self.assertFalse(src["old"]["enough_data"])
        track = {g["name"]: g for g in e["outcomes"]["by_track"]}
        self.assertEqual(track["em"]["picked"], 1)
        unscored = {g["name"]: g for g in e["outcomes"]["by_band"]}["unscored"]
        self.assertEqual(unscored["postings"], 1)

    def test_no_writes(self):
        before = sorted(str(p.relative_to(self.vault)) for p in self.vault.rglob("*"))
        self.run_cmd("evidence", "--vault", str(self.vault))
        self.assertEqual(before, sorted(str(p.relative_to(self.vault)) for p in self.vault.rglob("*")))

    def test_bump(self):
        p = self.vault / "profile" / "criteria.yaml"
        r = self.run_cmd("bump", "--vault", str(self.vault), "--dry-run")
        self.assertIn("1 -> 2", r.stdout)
        self.assertIn("criteria_v: 1", p.read_text())
        self.run_cmd("bump", "--vault", str(self.vault))
        txt = p.read_text()
        self.assertIn("criteria_v: 2", txt)
        self.assertIn("# fictional", txt)  # comments kept

    def review(self, after, dec, appr=""):
        f = self.vault / "reviews" / "2026-12-20.md"
        f.parent.mkdir(exist_ok=True)
        f.write_text(REVIEW.format(after=after, dec=dec, appr=appr))
        return self.run_cmd("check", "--vault", str(self.vault), "--review", "reviews/2026-12-20.md")

    def test_check(self):
        self.assertEqual(self.review(1, "rejected").returncode, 0)
        self.assertEqual(self.review(1, "pending").returncode, 0)
        r = self.review(2, "approved", "Approved by Pat on 2026-12-20")
        self.assertNotEqual(r.returncode, 0)  # criteria.yaml still says 1
        self.assertIn("criteria.yaml criteria_v is 1", r.stderr)
        self.run_cmd("bump", "--vault", str(self.vault))
        self.assertEqual(self.review(2, "approved", "Approved by Pat on 2026-12-20").returncode, 0)
        r = self.review(2, "approved")
        self.assertIn("without an 'Approved by", r.stderr)
        r = self.review(2, "rejected")
        self.assertIn("must equal", r.stderr)


if __name__ == "__main__":
    unittest.main()
