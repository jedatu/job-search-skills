#!/usr/bin/env python3
"""Offline tests against examples/vault. Run: python3 -I tests/run_tests.py (from the skill folder)."""
import json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
VAULT_SRC = SKILL.parents[3] / "examples" / "vault"
sys.path.insert(0, str(SKILL.parent / "ingest-postings" / "scripts"))
sys.path.insert(0, str(SKILL.parent / "mail-check" / "scripts"))
import ledger  # noqa: E402

KEY = "bbbbbbbbbbbbbbb1"
NOTE = f"""---
key: {KEY}
source: "greenhouse"
url: "https://boards.example.com/initech/1"
company: "Initech Systems"
title: "Staff Engineer, Platform"
location: "Remote"
salary: ""
found: 2026-12-10
status: shortlisted
score: 82
reasons: []
stretch: false
technologies: []
certifications: []
criteria_v: 1
---
Requisition R-77. Build the platform.
"""


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = self.tmp / "vault"
        shutil.copytree(VAULT_SRC, self.vault)
        ledger.append_lines(self.vault, "2026-12", [
            {"key": KEY, "url": "https://boards.example.com/initech/1", "company": "Initech Systems", "title": "Staff Engineer, Platform",
             "source": "greenhouse", "found": "2026-12-10", "score": 82, "reasons": [], "decision": None, "outcome": None, "criteria_v": 1},
            {"key": "aaaaaaaaaaaaaaa2", "url": "https://boards.example.com/x/2", "company": "Acme Robotics", "title": "Staff Engineer",
             "source": "greenhouse", "found": "2026-12-01", "score": 80, "reasons": [], "decision": "picked", "outcome": None, "criteria_v": 1}])
        self.note = self.vault / "postings" / "shortlist" / "2026-12-10-initech-systems-staff-engineer-platform-bbbbbbbb.md"
        self.note.parent.mkdir(parents=True)
        self.note.write_text(NOTE)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_ta(self, *args):
        return subprocess.run([sys.executable, str(SKILL / "scripts/track_application.py"), *args, "--vault", str(self.vault)],
                              capture_output=True, text=True)

    def app(self, name="initech-systems-staff-engineer-platform"):
        return (self.vault / "applications" / "2026-12" / name / "application.md").read_text()

    def row(self, key):
        return next(d for _, _, d in ledger.read_ledger(self.vault) if d["key"] == key)

    def make(self):
        r = self.run_ta("create", "--key", KEY[:8], "--date", "2026-12-15")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_create(self):
        self.make()
        t = self.app()
        self.assertIn('company: "Initech Systems"', t)
        self.assertIn("status: ready", t)
        self.assertTrue(t.rstrip().endswith("- 2026-12-15 ready"))
        d = self.vault / "applications/2026-12/initech-systems-staff-engineer-platform"
        self.assertIn("status: picked", (d / "posting.md").read_text())
        self.assertIn("Requisition R-77", (d / "posting.md").read_text())
        self.assertFalse(self.note.exists())
        self.assertEqual(self.row(KEY)["decision"], "picked")
        self.assertEqual(self.run_ta("check").returncode, 0)

    def test_create_refuses_existing_and_unknown(self):
        self.make()
        self.note.parent.joinpath("again.md").write_text(NOTE)
        r = self.run_ta("create", "--note", str(self.note.parent / "again.md"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("already exists", r.stderr)
        self.assertEqual(self.run_ta("create", "--key", "zzzz").returncode, 2)

    def test_create_requires_ledger_line(self):
        self.note.write_text(NOTE.replace(KEY, "cccccccccccccccc"))
        r = self.run_ta("create", "--key", "cccc")
        self.assertEqual(r.returncode, 2)
        self.assertIn("no ledger line", r.stderr)
        self.assertFalse((self.vault / "applications/2026-12/initech-systems-staff-engineer-platform").exists())

    def test_dry_run_writes_nothing(self):
        r = self.run_ta("create", "--key", KEY[:8], "--dry-run")
        self.assertEqual(r.returncode, 0)
        self.assertTrue(self.note.exists())
        self.assertIsNone(self.row(KEY)["decision"])

    def test_status_flow_and_ledger(self):
        self.make()
        r = self.run_ta("update", "--app", "initech-systems-staff-engineer-platform", "--status", "applied", "--date", "2026-12-16")
        self.assertEqual(r.returncode, 0, r.stderr)
        t = self.app()
        self.assertIn("status: applied", t)
        self.assertIn("applied: 2026-12-16", t)
        self.assertIn("status_date: 2026-12-16", t)
        self.assertIsNone(self.row(KEY)["outcome"])
        self.run_ta("update", "--app", "initech-systems-staff-engineer-platform", "--status", "interviewing", "--date", "2026-12-20",
                    "--next-step", "Panel interview", "--next-step-date", "2026-12-22")
        t = self.app()
        self.assertIn('next_step: "Panel interview"', t)
        self.assertIn("next_step_date: 2026-12-22", t)
        self.assertEqual(self.row(KEY)["outcome"], "interview")
        self.run_ta("update", "--app", "initech-systems-staff-engineer-platform", "--status", "rejected", "--date", "2026-12-28")
        self.assertEqual(self.row(KEY)["outcome"], "rejection")
        self.assertEqual(self.run_ta("check").returncode, 0)

    def test_discard_ready_packet(self):
        self.make()
        r = self.run_ta("discard", "--app", "initech-systems-staff-engineer-platform", "--date", "2026-12-16", "--reason", "not a fit")
        self.assertEqual(r.returncode, 0, r.stderr)
        t = self.app()
        self.assertIn("status: withdrawn", t)
        self.assertIn("status_date: 2026-12-16", t)
        self.assertIn("- 2026-12-16 discarded, not applying: not a fit", t)
        self.assertEqual(self.row(KEY)["decision"], "passed")
        self.assertEqual(self.run_ta("check").returncode, 0)
        r = self.run_ta("discard", "--app", "initech-systems-staff-engineer-platform")
        self.assertEqual(r.returncode, 2)

    def test_discard_refuses_sent_application(self):
        self.make()
        self.run_ta("update", "--app", "initech-systems-staff-engineer-platform", "--status", "applied", "--date", "2026-12-16")
        r = self.run_ta("discard", "--app", "initech-systems-staff-engineer-platform")
        self.assertEqual(r.returncode, 2)
        self.assertIn("only a ready packet", r.stderr)
        self.assertIn("status: applied", self.app())
        self.assertEqual(self.row(KEY)["decision"], "picked")

    def test_discard_dry_run_writes_nothing(self):
        self.make()
        before = self.app()
        r = self.run_ta("discard", "--app", "initech-systems-staff-engineer-platform", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.app(), before)
        self.assertEqual(self.row(KEY)["decision"], "picked")

    def test_status_never_moves_back_or_reopens(self):
        self.make()
        a = "initech-systems-staff-engineer-platform"
        self.run_ta("update", "--app", a, "--status", "interviewing", "--date", "2026-12-18")
        r = self.run_ta("update", "--app", a, "--status", "applied")
        self.assertEqual(r.returncode, 2)
        self.assertIn("only moves forward", r.stderr)
        self.run_ta("update", "--app", a, "--status", "withdrawn", "--date", "2026-12-19")
        r = self.run_ta("update", "--app", a, "--status", "offer")
        self.assertEqual(r.returncode, 2)
        self.assertIn("status: withdrawn", self.app())

    def test_same_status_is_noop_and_event_contact(self):
        self.make()
        a = "initech-systems-staff-engineer-platform"
        r = self.run_ta("update", "--app", a, "--status", "ready")
        self.assertIn("nothing to change", r.stdout)
        self.run_ta("update", "--app", a, "--event", "cover letter drafted, opening C", "--contact", "Pat Lee", "--date", "2026-12-16")
        self.run_ta("update", "--app", a, "--contact", "Pat Lee", "--contact", "Sam Roe", "--date", "2026-12-16")
        t = self.app()
        self.assertIn("- 2026-12-16 cover letter drafted, opening C", t)
        self.assertIn('contacts: ["Pat Lee", "Sam Roe"]', t)
        self.assertEqual(t.count("contact added: Pat Lee"), 1)

    def test_mail_check_note_still_valid_after_update(self):
        # Notes mail-check wrote must pass check and take updates.
        d = self.vault / "applications/2026-12/acme-robotics-staff-engineer"
        t = d / "application.md"
        t.write_text(t.read_text() + "- 2026-12-05 confirmation. Received. gmail:abc\n")
        self.assertEqual(self.run_ta("check").returncode, 0)
        r = self.run_ta("update", "--app", "acme-robotics-staff-engineer", "--status", "screening", "--date", "2026-12-08")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("gmail:abc", t.read_text())

    def test_list_filters_and_check_failures(self):
        r = self.run_ta("list", "--status", "applied")
        self.assertIn("acme-robotics-engineering-manager", r.stdout)
        self.assertNotIn("northwind", r.stdout)
        bad = self.vault / "applications/2026-12/globex-labs-platform-lead/application.md"
        bad.write_text(bad.read_text().replace("status: applied", "status: bogus"))
        r = self.run_ta("check")
        self.assertEqual(r.returncode, 2)
        self.assertIn("bad status", r.stderr)

    def test_month_folder_follows_date_and_names_stay_unique(self):
        r = self.run_ta("create", "--key", KEY[:8], "--date", "2027-01-03")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = self.vault / "applications/2027-01/initech-systems-staff-engineer-platform"
        self.assertTrue((d / "application.md").is_file())
        r = self.run_ta("update", "--app", "applications/2027-01/initech-systems-staff-engineer-platform", "--event", "x", "--date", "2027-01-04")
        self.assertEqual(r.returncode, 0, r.stderr)
        # the same name in a second month is ambiguous for a bare --app
        (self.vault / "applications/2026-12/initech-systems-staff-engineer-platform").mkdir()
        (self.vault / "applications/2026-12/initech-systems-staff-engineer-platform/application.md").write_text((d / "application.md").read_text())
        r = self.run_ta("update", "--app", "initech-systems-staff-engineer-platform", "--event", "y")
        self.assertEqual(r.returncode, 2)
        self.assertIn("more than one month folder", r.stderr)

    def test_check_flags_bad_month_folder(self):
        src = self.vault / "applications/2026-12/globex-labs-platform-lead"
        (self.vault / "applications/december").mkdir()
        src.rename(self.vault / "applications/december/globex-labs-platform-lead")
        r = self.run_ta("check")
        self.assertEqual(r.returncode, 2)
        self.assertIn("is not YYYY-MM", r.stderr)

    def test_missing_vault_profile(self):
        r = subprocess.run([sys.executable, str(SKILL / "scripts/track_application.py"), "list", "--vault", str(self.tmp)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("profile", r.stderr)


if __name__ == "__main__":
    unittest.main()
