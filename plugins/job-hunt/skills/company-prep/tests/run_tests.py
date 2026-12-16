#!/usr/bin/env python3
"""Offline tests against examples/vault. Run: python3 -I tests/run_tests.py (from the skill folder)."""
import shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
VAULT_SRC = SKILL.parents[3] / "examples" / "vault"
CMD = [sys.executable, str(SKILL / "scripts/company_prep.py")]
APP = "applications/2026-12/northwind-freight-staff-engineer"


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = self.tmp / "vault"
        shutil.copytree(VAULT_SRC, self.vault)
        self.app = self.vault / APP

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_cmd(self, sub="check"):
        r = subprocess.run([*CMD, sub, "--vault", str(self.vault), "--app", APP], capture_output=True, text=True)
        return r.returncode, r.stdout

    def fails(self, name, old, new, expect):
        p = self.app / name
        t = p.read_text()
        self.assertIn(old, t)
        p.write_text(t.replace(old, new, 1))
        rc, out = self.run_cmd()
        self.assertEqual(rc, 1, out)
        self.assertIn(expect, out)

    def test_example_passes(self):
        rc, out = self.run_cmd()
        self.assertEqual(rc, 0, out)

    def test_inputs(self):
        rc, out = self.run_cmd("inputs")
        self.assertEqual(rc, 0, out)
        self.assertIn("story-bank.md", out)

    def test_missing_file_exits_2(self):
        (self.app / "talking-points.md").unlink()
        rc, out = self.run_cmd()
        self.assertEqual(rc, 2)
        self.assertIn("talking-points.md", out)

    def test_source_required(self):
        self.fails("company-cheat-sheet.md", " Source: https://example.com/northwind/about", "", "must end with 'Source:")

    def test_blocked_host(self):
        self.fails("company-cheat-sheet.md", "https://example.com/northwind/team", "https://www.linkedin.com/in/someone", "not allowed")

    def test_news_needs_date(self):
        self.fails("company-cheat-sheet.md", "2026-11 Northwind", "Northwind", "needs a date")

    def test_missing_section(self):
        self.fails("company-cheat-sheet.md", "## People", "## Folks", "'## People'")

    def test_company_mismatch(self):
        self.fails("talking-points.md", "company: Northwind Freight", "company: Other Co", "differs from application.md")

    def test_open_section_not_ready(self):
        self.fails("talking-points.md", "narrative: Mentoring", "narrative: Payments ledger", "not marked Locked")

    def test_unknown_heading(self):
        self.fails("talking-points.md", "narrative: Mentoring", "narrative: Nowhere", "not found")

    def test_missing_story_file(self):
        self.fails("talking-points.md", "story: story-bank.md", "story: gone.md", "does not exist")

    def test_invented_metric(self):
        self.fails("talking-points.md", "by 25%", "by 40%", "'40%'")

    def test_too_few_questions(self):
        self.fails("talking-points.md", "- Where does cloud cost sit among the team's goals?\n", "", "Use three to six")

    def test_question_must_end_with_mark(self):
        self.fails("talking-points.md", "for this seat?", "for this seat.", "ending in '?'")

    def test_claims_to_avoid_required(self):
        self.fails("talking-points.md", "## Claims to avoid", "## Notes", "Claims to avoid")

    def test_style(self):
        self.fails("talking-points.md", "Do not say I wrote", "Do not say I leveraged (really) and wrote", "banned word")

    def test_applicant_banned_phrase(self):
        self.fails("talking-points.md", "Do not say I wrote", "Do not say I was laid off and wrote", "laid off")

    def test_walk_away_never_appears(self):
        import re
        m = re.search(r"walk_away:\s*([\d,]+)", (self.vault / "profile" / "criteria.yaml").read_text())
        if not m:
            self.skipTest("example criteria has no walk_away")
        self.fails("talking-points.md", "## Gaps", "## Gaps\n\n- " + m.group(1).replace(",", ""), "walk-away")


if __name__ == "__main__":
    unittest.main()
