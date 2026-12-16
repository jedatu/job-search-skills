#!/usr/bin/env python3
"""Offline tests for graph_tags.py against a copy of examples/vault. Run: python3 -I tests/test_graph_tags.py"""
import json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "scripts"))
VAULT_SRC = SKILL.parents[3] / "examples" / "vault"
import graph_tags as g  # noqa: E402

NOTE = '---\nkey: abc\ncompany: "Acme Robotics, Inc."\ntechnologies: ["C#", "Node.js", "Python", "python", "2024"]\ntags: ["keep-me", "skill/old"]\n---\nBody\n'


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = self.tmp / "vault"
        shutil.copytree(VAULT_SRC, self.vault)
        (self.vault / "profile" / "verticals.yaml").write_text("verticals:\n  Acme Robotics: Industrial Automation\n")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(SKILL / "scripts/graph_tags.py"), *args, "--vault", str(self.vault)], capture_output=True, text=True)

    def test_slugs(self):
        self.assertEqual([g.slug_tag(x) for x in ("C#", "C++", ".NET", "Node.js", "CI/CD", "Ruby on Rails", "2024")],
                         ["csharp", "cpp", "dotnet", "nodejs", "ci-cd", "ruby-on-rails", ""])

    def test_retag_keeps_foreign_tags_and_is_idempotent(self):
        v = {"acme robotics": "industrial-automation"}
        out = g.retag(NOTE, v)
        tags = json.loads([l for l in out.splitlines() if l.startswith("tags:")][0][6:])
        self.assertEqual(tags, ["keep-me", "company/acme-robotics-inc", "vertical/industrial-automation",
                                "skill/csharp", "skill/nodejs", "skill/python"])
        self.assertEqual(g.retag(out, v), out)
        self.assertTrue(out.endswith("---\nBody\n"))

    def test_load_verticals_normalizes_names(self):
        self.assertEqual(g.load_verticals(self.vault), {"acme robotics": "industrial-automation"})

    def test_application_uses_posting_technologies(self):
        app = '---\ncompany: "Acme Robotics"\nstatus: ready\n---\n- 2026-12-16 ready\n'
        out = g.retag(app, {}, NOTE)
        self.assertIn('"skill/python"', out)

    def test_block_style_tags_fail_loudly(self):
        with self.assertRaises(SystemExit):
            g.retag("---\ncompany: \"A\"\ntags:\n  - x\n---\n", {})

    def test_backfill_and_check(self):
        apps = list((self.vault / "applications").glob("*/*/application.md"))
        self.assertTrue(apps, "examples/vault needs an application")
        r = self.run_cli("check")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        r = self.run_cli("backfill")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("retagged", r.stdout)
        self.assertEqual(self.run_cli("check").returncode, 0)
        self.assertIn("tags: [", apps[0].read_text())


if __name__ == "__main__":
    unittest.main()
