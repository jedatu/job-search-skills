#!/usr/bin/env python3
"""Offline tests against examples/vault. Run: python3 -I tests/run_tests.py (from the skill folder)."""
import json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
VAULT_SRC = SKILL.parents[3] / "examples" / "vault"
CMD = [sys.executable, str(SKILL / "scripts/tailor_resume.py")]


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = self.tmp / "vault"
        shutil.copytree(VAULT_SRC, self.vault)
        self.out = self.tmp / "out" / "resume.md"

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def build(self, plan):
        pf = self.tmp / "plan.json"
        pf.write_text(json.dumps(plan))
        r = subprocess.run([*CMD, "build", "--vault", str(self.vault), "--plan", str(pf), "--out", str(self.out)], capture_output=True, text=True)
        return r.returncode, r.stdout

    def test_empty_plan_reproduces_base(self):
        for base in ("em", "ic"):
            rc, out = self.build({"base": base})
            self.assertEqual(rc, 0, out)
            src = (self.vault / "profile" / f"resume-{base}.md").read_text()
            self.assertEqual([l for l in self.out.read_text().splitlines() if l], [l for l in src.splitlines() if l])

    def test_swap_reorder_title_bold(self):
        rc, out = self.build({
            "base": "em", "title": "Staff Software Engineer",
            "summary": [["s-opener:2", "s-hands-on"], ["s-role", "s-team"], ["s-globex"]],
            "jobs": [{"match": "Engineering Manager", "bullets": ["acme-architecture", "acme-cost", "acme-observability", "acme-delivery:2"]}],
            "bold": {"acme-cost": "25%", "acme-architecture": "architecture"}})
        self.assertEqual(rc, 0, out)
        t = self.out.read_text()
        self.assertIn("Staff Software Engineer", t)
        self.assertIn("Cut cloud spend by **25%** by", t)
        self.assertIn("Set the **architecture** for", t)
        self.assertLess(t.index("Set the"), t.index("Cut cloud"))
        self.assertNotIn("Directed 6 engineers", t)
        self.assertIn("Mentored four engineers", t)  # untouched job keeps base bullets

    def test_set_of_two_prints_both(self):
        rc, out = self.build({"base": "em", "jobs": [{"match": "Lead Software Engineer", "bullets": ["globex-set", "globex-export"]}]})
        self.assertEqual(rc, 0, out)
        t = self.out.read_text()
        self.assertIn("- Wrote the ledger schema.\n- Wrote the reconciliation tests.", t)

    def test_unknown_id_and_use(self):
        for plan in ({"base": "em", "summary": [["nope"]]},
                     {"base": "em", "jobs": [{"match": "Lead", "bullets": ["globex-export:3"]}]},
                     {"base": "xx"}):
            rc, out = self.build(plan)
            self.assertEqual(rc, 2, out)
            self.assertIn("ERROR", out)
        self.assertFalse(self.out.exists())

    def test_ambiguous_job_match_and_bold_errors(self):
        rc, out = self.build({"base": "em", "jobs": [{"match": "Engineer", "bullets": ["globex-export"]}]})
        self.assertEqual(rc, 2, out)
        rc, out = self.build({"base": "em", "bold": {"globex-export": "nonexistent"}})
        self.assertEqual(rc, 2, out)
        rc, out = self.build({"base": "em", "bold": {"acme-observability": "tracing"}})
        self.assertEqual(rc, 2, out)  # fact is not on the resume
        self.assertIn("matches no bullet", out)

    def test_pairing_rule_fails_the_build(self):
        rc, out = self.build({"base": "em", "summary": [["s-opener", "s-ownership", "s-addon-cost"], ["s-role"], ["s-globex"]]})
        self.assertEqual(rc, 1, out)
        self.assertIn("may not print", out)

    def test_two_wordings_of_one_fact_fail_the_build(self):
        rc, out = self.build({"base": "em", "jobs": [{"match": "Lead", "bullets": ["globex-ledger", "acme-delivery:1", "acme-delivery:2"]}]})
        self.assertEqual(rc, 1, out)
        self.assertIn("acme-delivery", out)

    def test_skills_groups(self):
        rc, out = self.build({"base": "em", "skills": [["Architecture", "mentoring"], ["Python", "Go", "Kafka"], ["Terraform"]]})
        self.assertEqual(rc, 0, out)
        self.assertIn("Architecture and mentoring. Python, Go, and Kafka. Terraform.", self.out.read_text())
        rc, out = self.build({"base": "em", "skills": [["Rust"]]})
        self.assertEqual(rc, 1, out)

    def test_labeled_skills_groups(self):
        plan = {"base": "em", "skills": [{"label": "Leadership", "terms": ["architecture", "mentoring"]},
                                         {"label": "Languages and data", "terms": ["Python", "Go", "Kafka"]}]}
        rc, out = self.build(plan)
        self.assertEqual(rc, 0, out)
        text = self.out.read_text()
        self.assertIn("Leadership: Architecture and mentoring.\nLanguages and data: Python, Go, and Kafka.\n", text)
        plan["skills"][0]["label"] = "Tooling"
        rc, out = self.build(plan)
        self.assertEqual(rc, 1, out)
        self.assertIn("not on a base", out)

    def test_inventory_and_bank(self):
        r = subprocess.run([*CMD, "inventory", "--vault", str(self.vault), "--base", "em"], capture_output=True, text=True)
        inv = json.loads(r.stdout)
        refs = [b["ref"] for j in inv["jobs"] for b in j["bullets"]]
        self.assertIn("acme-cost:1", refs)
        self.assertEqual(len(inv["jobs"]), 2)
        r = subprocess.run([*CMD, "bank", "--vault", str(self.vault), "--match", "sprint"], capture_output=True, text=True)
        bank = json.loads(r.stdout)
        self.assertEqual(list(bank), ["acme-delivery"])
        self.assertEqual(len(bank["acme-delivery"]["uses"]), 2)


if __name__ == "__main__":
    unittest.main(verbosity=1)
