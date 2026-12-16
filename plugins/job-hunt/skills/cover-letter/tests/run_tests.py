#!/usr/bin/env python3
"""Offline tests against examples/vault. Run: python3 -I tests/run_tests.py (from the skill folder)."""
import shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
VAULT_SRC = SKILL.parents[3] / "examples" / "vault"
CMD = [sys.executable, str(SKILL / "scripts/cover_letter.py")]
APP = "applications/2026-12/northwind-freight-staff-engineer"


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = self.tmp / "vault"
        shutil.copytree(VAULT_SRC, self.vault)
        self.app = self.vault / APP

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def check(self, app=APP):
        r = subprocess.run([*CMD, "check", "--vault", str(self.vault), "--app", app], capture_output=True, text=True)
        return r.returncode, r.stdout

    def edit(self, name, old, new):
        p = self.app / name
        t = p.read_text()
        self.assertIn(old, t)
        p.write_text(t.replace(old, new, 1))

    def fails(self, name, old, new, expect):
        self.edit(name, old, new)
        rc, out = self.check()
        self.assertEqual(rc, 1, out)
        self.assertIn(expect, out)

    def test_example_passes(self):
        rc, out = self.check()
        self.assertEqual(rc, 0, out)

    def test_missing_file_exits_2(self):
        (self.app / "cover-letter-reasoning.md").unlink()
        rc, out = self.check()
        self.assertEqual(rc, 2)
        self.assertIn("cover-letter-reasoning.md", out)

    def test_invented_metric(self):
        self.fails("cover-letter.md", "by 25%", "by 40%", "'40%' is not in the record")

    def test_em_dash_and_parenthetical(self):
        self.fails("cover-letter.md", "I still write code in it.", "I still write code in it (daily).", "Parentheses")
        self.edit("cover-letter.md", " (daily)", "")
        self.fails("cover-letter.md", "Observability:** Added", "Observability:** — Added", "Dashes")

    def test_banned_word_and_applicant_phrase(self):
        self.fails("cover-letter.md", "I treat the design", "I leverage the design", "'leverage'")
        self.edit("cover-letter.md", "I leverage the design", "I treat the design")
        self.fails("cover-letter.md", "I can work remotely", "I was laid off and can work remotely", "laid off")

    def test_walk_away_never_appears(self):
        self.fails("cover-letter-reasoning.md", "Why |", "Why 120000 |", "walk-away")

    def test_bullet_count_and_lead_in(self):
        self.fails("cover-letter.md", "what you are looking for.", "what you are looking for:", "lead-in")

    def test_opening_rules(self):
        self.fails("cover-letter.md", "applying for your Staff Engineer role", "applying to be your Staff Engineer", "applying to be your")

    def test_close_needs_contact_and_ends_on_it(self):
        self.fails("cover-letter.md", "casey@example.com.", "casey@example.com or by mail.", "end on the contact details")

    def test_signature_name(self):
        self.fails("cover-letter.md", "Kind regards,\nCasey Example", "Kind regards,\nKay Sample", "Signature name")

    def test_too_long(self):
        self.fails("cover-letter.md", "I can work remotely", "I can work remotely. " + "Words fill space here. " * 90 + "Also", "Over 350")

    def test_reasoning_rules(self):
        self.fails("cover-letter-reasoning.md", "opening: C", "opening: D", "opening: A")
        self.edit("cover-letter-reasoning.md", "opening: D", "opening: C")
        self.fails("cover-letter-reasoning.md", "narrative: Location", "narrative: Nowhere", "not found")
        self.edit("cover-letter-reasoning.md", "narrative: Nowhere", "narrative: Location")
        self.fails("cover-letter-reasoning.md", "Cut cloud spend by 25%", "Cut cloud spend by half", "Letter text")

    def test_company_fact_needs_url_and_opening_only(self):
        self.edit("cover-letter-reasoning.md", "company_fact: no", "company_fact: yes")
        self.edit("cover-letter-reasoning.md", "| resume: acme-cost |", "| company: nope |")
        rc, out = self.check()
        self.assertEqual(rc, 1)
        self.assertIn("source URL", out)
        self.assertIn("opening only", out)

    def test_opening_rotation_same_company(self):
        other = self.vault / "applications" / "2026-12" / "northwind-freight-principal-engineer"
        shutil.copytree(self.app, other)
        t = (other / "application.md").read_text().replace("role: Staff Engineer", "role: Principal Engineer")
        (other / "application.md").write_text(t)
        rc, out = self.check()
        self.assertEqual(rc, 1)
        self.assertIn("already used opening C", out)

    def coedit(self, marked, after):
        m, a = self.tmp / "m.md", self.tmp / "a.md"
        m.write_text(marked)
        a.write_text(after)
        r = subprocess.run([*CMD, "coedit", "--before", str(m), "--after", str(a)], capture_output=True, text=True)
        return r.returncode, r.stdout

    def test_coedit_only_marked_span_changes(self):
        marked = "Dear team,\n\nI like [the retry loop]{shorter} work.\n\nThanks [for reading]{warmer}.\n"
        self.assertEqual(self.coedit(marked, "Dear team,\n\nI like retry work.\n\nThanks for your time.\n")[0], 0)
        rc, out = self.coedit(marked, "Dear team,\n\nI like retry work!\n\nThanks for your time.\n")
        self.assertEqual(rc, 1, out)
        rc, out = self.coedit(marked, "Dear team,\n\nI like [retry]{x} work.\n\nThanks for your time.\n")
        self.assertEqual(rc, 1, out)

    def test_facts_lists_marks(self):
        r = subprocess.run([*CMD, "facts", "--vault", str(self.vault), "--match", "payments"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("Payments ledger  [Open]", r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=1)
