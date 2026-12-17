#!/usr/bin/env python3
"""Offline tests against examples/vault. Run: python3 -I tests/run_tests.py (from the skill folder)."""
import json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
VAULT_SRC = SKILL.parents[3] / "examples" / "vault"
sys.path.insert(0, str(SKILL.parent / "ingest-postings" / "scripts"))
import ledger  # noqa: E402


def M(i, kind, company="Acme Robotics", role="Engineering Manager", date="2026-12-10", **k):
    return {"message_id": i, "kind": kind, "company": company, "role": role, "date": date, **k}


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = self.tmp / "vault"
        shutil.copytree(VAULT_SRC, self.vault)
        rows = [(1, "Acme Robotics", "Engineering Manager"), (2, "Acme Robotics", "Staff Engineer"), (3, "Globex Labs", "Platform Lead")]
        ledger.append_lines(self.vault, "2026-12", [
            {"key": f"aaaaaaaaaaaaaaa{n}", "url": f"https://boards.example.com/x/{n}", "company": c, "title": t, "source": "greenhouse",
             "found": "2026-12-01", "score": 80, "reasons": [], "decision": "picked", "outcome": None, "criteria_v": 1} for n, c, t in rows])

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_mc(self, msgs, *extra, cmd="apply"):
        f = self.tmp / "m.jsonl"
        f.write_text("\n".join(m if isinstance(m, str) else json.dumps(m) for m in msgs) + "\n")
        args = ["--input", str(f), "--date", "2026-12-15"] if cmd == "apply" else []
        return subprocess.run([sys.executable, str(SKILL / "scripts/mail_check.py"), cmd, "--vault", str(self.vault), *args, *extra],
                              capture_output=True, text=True)

    def app(self, name):
        return (self.vault / "applications" / "2026-12" / name / "application.md").read_text()

    def outcome(self, n):
        return ledger.read_ledger(self.vault) and next(d["outcome"] for _, _, d in ledger.read_ledger(self.vault) if d["key"] == f"aaaaaaaaaaaaaaa{n}")

    def test_window_without_and_with_report(self):
        r = self.run_mc([], cmd="window")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["query"], "label:JobHunt to:casey@example.com newer_than:4d")
        self.run_mc([M("m1", "noise")])
        r = self.run_mc([], cmd="window")
        self.assertEqual(json.loads(r.stdout)["query"], "label:JobHunt to:casey@example.com after:2026/12/14")

    def test_window_fails_without_query(self):
        p = self.vault / "profile/applicant.md"
        p.write_text("# Applicant\n")
        r = self.run_mc([], cmd="window")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Gmail query", r.stderr)

    def test_rejection_updates_note_ledger_and_report(self):
        r = self.run_mc([M("m1", "rejection", detail="Position filled.", link="https://mail.example/t1")])
        self.assertEqual(r.returncode, 0, r.stderr)
        t = self.app("acme-robotics-engineering-manager")
        self.assertIn("status: rejected", t)
        self.assertIn("status_date: 2026-12-10", t)
        self.assertIn("- 2026-12-10 rejection. Position filled. gmail:m1", t)
        self.assertEqual(self.outcome(1), "rejection")
        rep = (self.vault / "tracking/mail-checks/2026-12-15.md").read_text()
        self.assertIn("status applied to rejected", rep)
        self.assertNotIn("—", rep)

    def test_dashboard_line_only_on_status_change(self):
        stale = "dashboard: stale"
        self.assertNotIn(stale, self.run_mc([M("m1", "rejection")], "--dry-run").stdout)
        self.assertNotIn(stale, self.run_mc([M("n1", "noise"), M("p1", "incomplete")]).stdout)
        self.assertIn(stale, self.run_mc([M("m1", "rejection")]).stdout)
        self.assertNotIn(stale, self.run_mc([M("m1", "rejection")]).stdout)
        r = self.run_mc([M("i1", "interview", company="Globex Labs", role="Platform Lead"), M("a2", "rejection", company="Nowhere Inc", role="X")])
        self.assertEqual(r.returncode, 2)
        self.assertIn(stale, r.stdout)

    def test_rerun_is_idempotent(self):
        self.run_mc([M("m1", "rejection")])
        before = self.app("acme-robotics-engineering-manager")
        r = self.run_mc([M("m1", "rejection")])
        self.assertIn("already 1", r.stdout)
        self.assertEqual(before, self.app("acme-robotics-engineering-manager"))

    def test_confirmation_marks_sent(self):
        r = self.run_mc([M("c1", "confirmation", role="Staff Engineer", date="2026-12-06")])
        self.assertEqual(r.returncode, 0, r.stderr)
        t = self.app("acme-robotics-staff-engineer")
        self.assertIn("status: applied", t)
        self.assertIn("applied: 2026-12-06", t)
        self.assertIsNone(self.outcome(2))

    def test_status_never_moves_back(self):
        self.run_mc([M("i1", "interview", company="Globex Labs", role="Platform Lead", next_step="Call", next_step_date="2026-12-16")])
        t = self.app("globex-labs-platform-lead")
        self.assertIn("status: interviewing", t)
        self.assertIn("next_step: Call", t)
        self.assertEqual(self.outcome(3), "interview")
        r = self.run_mc([M("s1", "screen", company="Globex Labs", role="Platform Lead"), M("k1", "confirmation", company="Globex Labs", role="Platform Lead")])
        self.assertIn("already 2", r.stdout)
        self.assertIn("status: interviewing", self.app("globex-labs-platform-lead"))
        self.assertEqual(self.outcome(3), "interview")

    def test_ambiguous_and_unmatched_change_nothing_and_exit_2(self):
        before = self.app("acme-robotics-engineering-manager")
        r = self.run_mc([M("a1", "rejection", role="Engineer"), M("a2", "rejection", company="Nowhere Inc", role="X")])
        self.assertEqual(r.returncode, 2)
        self.assertIn("ambiguous 1", r.stdout)
        self.assertIn("unmatched 1", r.stdout)
        self.assertEqual(before, self.app("acme-robotics-engineering-manager"))
        self.assertIn("Say which application", (self.vault / "tracking/mail-checks/2026-12-15.md").read_text())

    def test_requisition_breaks_a_tie(self):
        r = self.run_mc([M("a1", "rejection", role="Engineer", req="R-1002")])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("status: rejected", self.app("acme-robotics-staff-engineer"))

    def test_invalid_line_reported(self):
        r = self.run_mc(['{"message_id":"x","kind":"bogus","date":"2026-12-10"}', "not json", M("n1", "noise", noise_kind="receipt")])
        self.assertEqual(r.returncode, 2)
        self.assertIn("kind must be one of", r.stderr)
        self.assertIn("bad JSON", r.stderr)
        self.assertIn("1 skipped: 1 receipt", (self.vault / "tracking/mail-checks/2026-12-15.md").read_text())

    def test_dry_run_writes_nothing(self):
        before = self.app("acme-robotics-engineering-manager")
        r = self.run_mc([M("m1", "rejection")], "--dry-run")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(before, self.app("acme-robotics-engineering-manager"))
        self.assertFalse((self.vault / "tracking").exists())
        self.assertIsNone(self.outcome(1))

    def test_second_run_same_day_appends(self):
        self.run_mc([M("m1", "noise")], "--time", "08:00")
        self.run_mc([M("m2", "noise")], "--time", "17:00")
        rep = (self.vault / "tracking/mail-checks/2026-12-15.md").read_text()
        self.assertEqual(rep.count("# Job hunt mail check"), 2)

    def test_incomplete_needs_action_no_status_change(self):
        self.run_mc([M("p1", "incomplete", detail="Finish the form.")])
        self.assertIn("status: applied", self.app("acme-robotics-engineering-manager"))
        self.assertIn("Finish the form.", (self.vault / "tracking/mail-checks/2026-12-15.md").read_text().split("## Changes")[0])


if __name__ == "__main__":
    unittest.main()
