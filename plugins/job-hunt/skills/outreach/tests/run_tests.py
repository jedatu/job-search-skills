#!/usr/bin/env python3
"""Offline tests against examples/vault. Run: python3 -I tests/run_tests.py (from the skill folder)."""
import shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
VAULT_SRC = SKILL.parents[3] / "examples" / "vault"
CMD = [sys.executable, str(SKILL / "scripts/outreach.py")]
APP = "applications/2026-12/northwind-freight-staff-engineer"


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = self.tmp / "vault"
        shutil.copytree(VAULT_SRC, self.vault)
        self.app = self.vault / APP

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def check(self):
        r = subprocess.run([*CMD, "check", "--vault", str(self.vault), "--app", APP], capture_output=True, text=True)
        return r.returncode, r.stdout

    def fails(self, old, new, expect, name="contact.md"):
        p = self.app / name
        t = p.read_text()
        self.assertIn(old, t)
        p.write_text(t.replace(old, new, 1))
        rc, out = self.check()
        self.assertEqual(rc, 1, out)
        self.assertIn(expect, out)

    def test_example_passes(self):
        rc, out = self.check()
        self.assertEqual(rc, 0, out)

    def test_missing_contact_exits_2(self):
        (self.app / "contact.md").unlink()
        rc, out = self.check()
        self.assertEqual(rc, 2)
        self.assertIn("contact.md", out)

    def test_invented_metric(self):
        self.fails("by 25%", "by 40%", "'40%' is not in the record")

    def test_attachment_and_pay(self):
        self.fails("What would the first", "My resume is attached. What would the first", "attach")

    def test_must_name_role(self):
        self.fails("Staff Engineer role", "open role", "must name the role")

    def test_too_long_sentences_and_questions(self):
        self.fails("first six months look like?", "first six months look like? Could you tell me more?", "more than one question")

    def test_linkedin_limit(self):
        self.fails("I applied", "I applied last week after reading the posting twice and talking it over with several people who know the team and the stack and the product and the customers and the roadmap and the hiring plan, and I applied", "300 characters")

    def test_banned_and_applicant_phrases(self):
        self.fails("I set the", "I leverage the", "'leverage'")
        self.fails("I applied", "I applied after being laid off,", "laid off")

    def test_dash_and_parens(self):
        self.fails("for a telemetry", "for a (quick) telemetry", "Parentheses")

    def test_walk_away_never_in_contact(self):
        crit = self.vault / "profile" / "criteria.yaml"
        import re
        m = re.search(r"walk_away:\s*([\d,]+)", crit.read_text())
        if not m:
            self.skipTest("example criteria has no walk_away")
        self.fails("Why this person", "Why this person " + m.group(1).replace(",", ""), "walk-away")

    def test_bad_frontmatter(self):
        self.fails("role: hiring-manager", "role: boss", "role must be one of")
        self.fails("status: drafted", "status: pending", "status must be one of")

    def test_company_mismatch(self):
        self.fails("company: Northwind Freight\nrole", "company: Other Co\nrole", "differs from application.md")

    def test_same_person_other_application_warns(self):
        other = self.vault / "applications" / "2026-12" / "acme-robotics-staff-engineer"
        shutil.copy(self.app / "contact.md", other / "contact.md")
        rc, out = self.check()
        self.assertEqual(rc, 0, out)
        self.assertIn("already the contact", out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
