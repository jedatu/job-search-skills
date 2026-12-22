#!/usr/bin/env python3
"""Offline tests against examples/vault. Run: python3 -I tests/run_tests.py (from the skill folder)."""
import shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
VAULT_SRC = SKILL.parents[3] / "examples" / "vault"


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = self.tmp / "vault"
        shutil.copytree(VAULT_SRC, self.vault)
        self.em = (self.vault / "profile" / "resume-em.md").read_text()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_check(self, text, name="r.md"):
        f = self.tmp / name
        f.write_text(text)
        r = subprocess.run([sys.executable, str(SKILL / "scripts/check_resume.py"), "--vault", str(self.vault), str(f)], capture_output=True, text=True)
        return r.returncode, r.stdout

    def test_bases_pass(self):
        for b in ("resume-em.md", "resume-ic.md"):
            rc, out = self.run_check((self.vault / "profile" / b).read_text())
            self.assertEqual(rc, 0, out)

    def test_bold_is_stripped(self):
        rc, out = self.run_check(self.em.replace("by 25%", "by **25%**"))
        self.assertEqual(rc, 0, out)

    def test_two_bold_spans_fail(self):
        rc, out = self.run_check(self.em.replace("Cut cloud spend by 25%", "**Cut** cloud spend by **25%**"))
        self.assertEqual(rc, 1)
        self.assertIn("more than one bold span", out)

    def test_changed_word_fails_with_diff(self):
        rc, out = self.run_check(self.em.replace("Built the settlement export", "Built the settlement exports"))
        self.assertEqual(rc, 1)
        self.assertIn("not approved wording", out)
        self.assertIn("[-", out)

    def test_two_wordings_of_one_fact_fail(self):
        t = self.em.replace("- Mentored four engineers toward owning services end to end.",
                            "- Owned sprint planning for both pods.\n- Owned sprint planning for both pods and reported delivery status to senior leaders.")
        rc, out = self.run_check(t)
        self.assertEqual(rc, 1)
        self.assertIn("acme-delivery", out)

    def test_pairing_rule(self):
        t = self.em.replace("Leads by making ownership clear.", "Leads by making ownership clear. Cut cloud spend with a change to how batch work runs.")
        rc, out = self.run_check(t)
        self.assertEqual(rc, 1)
        self.assertIn("may not print on the same resume", out)

    def test_retired_wording_fails(self):
        rc, out = self.run_check(self.em.replace("Led 6 engineers across two pods.", "Led six engineers."))
        self.assertEqual(rc, 1)

    def test_style_rules(self):
        for bad, msg in (("Leads by making ownership clear.", "Leads by making ownership clear — always."),):
            rc, out = self.run_check(self.em.replace(*(bad, bad[:-1] + " — always.")))
            self.assertEqual(rc, 1)
        rc, out = self.run_check(self.em.replace("Python, Go,", "Python (Go),"))
        self.assertEqual(rc, 1)
        self.assertIn("parenthetical", out)

    def test_off_resume_employer_and_year(self):
        rc, out = self.run_check(self.em.replace("Jun 2014 – Dec 2021", "Jun 2004 – Dec 2021"))
        self.assertEqual(rc, 1)
        rc, out = self.run_check(self.em.replace("Globex Labs | Springfield, ST", "Initech Holdings | Springfield, ST"))
        self.assertEqual(rc, 1)
        self.assertIn("off every resume", out)

    def test_unknown_skill_fails_allowed_skill_passes(self):
        rc, out = self.run_check(self.em.replace("CI/CD and observability.", "CI/CD and Rust."))
        self.assertEqual(rc, 1)
        rc, out = self.run_check(self.em.replace("CI/CD and observability.", "CI/CD and Terraform."))
        self.assertEqual(rc, 0, out)

    def test_skills_labels(self):
        rc, out = self.run_check(self.em.replace("Delivery: CI/CD", "Tooling: CI/CD"))
        self.assertEqual(rc, 1)
        self.assertIn("skills label 'Tooling' is not on a base", out)
        rc, out = self.run_check(self.em.replace("Delivery: CI/CD", "Engineering: CI/CD"))
        self.assertEqual(rc, 0, out)
        rc, out = self.run_check(self.em.replace("Delivery: CI/CD and observability.", "Delivery: CI/CD and Rust."))
        self.assertEqual(rc, 1)

    def test_unlabeled_skills_paragraph_still_passes(self):
        old = "Leadership: Engineering management, architecture, and mentoring.\nLanguages and data: Python, Go, PostgreSQL, Kafka, and AWS.\nDelivery: CI/CD and observability."
        self.assertIn(old, self.em)
        para = "Engineering management, architecture, and mentoring. Python, Go, PostgreSQL, Kafka, and AWS. CI/CD and observability."
        rc, out = self.run_check(self.em.replace(old, para))
        self.assertEqual(rc, 0, out)

    def test_pdf_pages(self):
        pdf = self.tmp / "r.pdf"
        pdf.write_bytes(b"%PDF-1.4\n/Type /Page\n/Type /Page\n/Type /Pages\n")
        rc, out = self.run_check(self.em)
        self.assertEqual(rc, 0, out)
        pdf.write_bytes(b"%PDF-1.4\n/Type /Page\n/Type /Page\n/Type /Page\n")
        rc, out = self.run_check(self.em)
        self.assertEqual(rc, 1)
        self.assertIn("3 pages", out)

    def test_reads_renamed_upload_pdf(self):
        pdf = self.tmp / "Casey-Example-Acme-resume-2026-12-17-1745.pdf"
        pdf.write_bytes(b"%PDF-1.4\n/Type /Page\n/Type /Page\n/Type /Page\n")
        rc, out = self.run_check(self.em, name="resume.md")
        self.assertEqual(rc, 1)
        self.assertIn("3 pages", out)

    def test_missing_vault_file_exits_2(self):
        (self.vault / "profile" / "bullet-bank.md").unlink()
        rc, out = self.run_check(self.em)
        self.assertEqual(rc, 2)
        self.assertIn("profile/bullet-bank.md", out)

    def test_no_resume_checks_section_warns(self):
        p = self.vault / "profile" / "applicant.md"
        p.write_text(p.read_text().split("## Resume checks")[0])
        rc, out = self.run_check(self.em)
        self.assertEqual(rc, 0, out)
        self.assertIn("Resume checks", out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
