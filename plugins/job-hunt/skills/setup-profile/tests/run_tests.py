#!/usr/bin/env python3
"""Offline tests. Run: python3 -I tests/run_tests.py (from the skill folder)."""
import shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
VAULT_SRC = SKILL.parents[3] / "examples" / "vault"
SCRIPT = str(SKILL / "scripts" / "setup_profile.py")


def run(*args):
    r = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = self.tmp / "vault"
        shutil.copytree(VAULT_SRC, self.vault)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def edit(self, rel, old, new):
        p = self.vault / rel
        t = p.read_text()
        self.assertIn(old, t)
        p.write_text(t.replace(old, new))

    def test_example_vault_passes(self):
        rc, out = run("check", "--vault", str(self.vault))
        self.assertEqual(rc, 0, out)
        self.assertIn("0 problems", out)

    def test_missing_vault(self):
        rc, out = run("check", "--vault", str(self.tmp / "nope"))
        self.assertEqual(rc, 2)

    def test_init_scaffolds_and_never_overwrites(self):
        v = self.tmp / "new"
        rc, out = run("init", "--vault", str(v))
        self.assertEqual(rc, 0, out)
        for f in ("profile/applicant.md", "profile/criteria.yaml", "CLAUDE.md", ".gitignore", "postings/inbox/.gitkeep"):
            self.assertTrue((v / f).exists(), f)
        (v / "profile" / "applicant.md").write_text("mine\n")
        rc, out = run("init", "--vault", str(v))
        self.assertIn("0 files", out)
        self.assertEqual((v / "profile" / "applicant.md").read_text(), "mine\n")

    def test_init_dry_run_writes_nothing(self):
        v = self.tmp / "dry"
        rc, out = run("init", "--vault", str(v), "--dry-run")
        self.assertEqual(rc, 0)
        self.assertFalse((v / "profile").exists())

    def test_fresh_scaffold_fails_check_on_todo(self):
        v = self.tmp / "new"
        run("init", "--vault", str(v))
        rc, out = run("check", "--vault", str(v))
        self.assertEqual(rc, 1)
        self.assertIn("still say TODO", out)
        self.assertIn("salary.target_ask", out)

    def test_threshold_above_target(self):
        self.edit("profile/criteria.yaml", "threshold: 170000", "threshold: 210000")
        rc, out = run("check", "--vault", str(self.vault))
        self.assertEqual(rc, 1)
        self.assertIn("threshold is above", out)

    def test_bad_portal_and_company_type(self):
        self.edit("profile/portals.yaml", "provider: jsearch", "provider: nope")
        self.edit("profile/portals.yaml", "aggregator:\n    enabled: false", "aggregator:\n    enabled: true")
        (self.vault / "profile" / "companies.yaml").write_text("companies:\n  Foo: {type: maybe}\n")
        rc, out = run("check", "--vault", str(self.vault))
        self.assertEqual(rc, 1)
        self.assertIn("aggregator.provider", out)
        self.assertIn("Foo: type must be", out)

    def test_track_without_titles(self):
        self.edit("profile/searches.yaml", "titles_keep: [Engineering Manager, Director of Engineering]", "titles_keep: []")
        rc, out = run("check", "--vault", str(self.vault))
        self.assertEqual(rc, 1)
        self.assertIn("track em has no titles_keep", out)

    def test_unmarked_narrative_section(self):
        with open(self.vault / "profile" / "career-narrative.md", "a") as f:
            f.write("\n### Extra\n\nNo marker here.\n")
        rc, out = run("check", "--vault", str(self.vault))
        self.assertEqual(rc, 1)
        self.assertIn("'Extra' is not marked", out)

    def test_resume_check_failure_surfaces(self):
        self.edit("profile/resume-em.md", "Cut cloud spend by 25%", "Cut cloud spend by 25% and I saved more")
        rc, out = run("check", "--vault", str(self.vault))
        self.assertEqual(rc, 1)
        self.assertIn("check-resume failed", out)

    def test_walk_away_warns_and_hides_value(self):
        (self.vault / "reviews").mkdir()
        (self.vault / "reviews" / "r.md").write_text("Floor is 120,000 base.\n")
        rc, out = run("check", "--vault", str(self.vault))
        self.assertEqual(rc, 0, out)
        self.assertIn("reviews/r.md", out)
        self.assertNotIn("120", out)
        rc, out = run("check", "--vault", str(self.vault), "--strict")
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
