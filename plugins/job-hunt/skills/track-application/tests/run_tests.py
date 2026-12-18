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

    def make(self, draft=False):
        r = self.run_ta("create", "--key", KEY[:8], "--date", "2026-12-15")
        self.assertEqual(r.returncode, 0, r.stderr)
        if not draft:  # most tests start from a packet that already passed the gate
            p = self.vault / "applications/2026-12/initech-systems-staff-engineer-platform/application.md"
            p.write_text(p.read_text().replace("status: draft", "status: ready").replace("- 2026-12-15 draft", "- 2026-12-15 ready"))

    def test_create(self):
        self.make(draft=True)
        t = self.app()
        self.assertIn('company: "Initech Systems"', t)
        self.assertIn("status: draft", t)
        self.assertTrue(t.rstrip().endswith("- 2026-12-15 draft"))
        d = self.vault / "applications/2026-12/initech-systems-staff-engineer-platform"
        self.assertIn("status: picked", (d / "posting.md").read_text())
        self.assertIn("Requisition R-77", (d / "posting.md").read_text())
        self.assertFalse(self.note.exists())
        self.assertEqual(self.row(KEY)["decision"], "picked")
        self.assertEqual(self.run_ta("check").returncode, 0)

    def test_dashboard_line_only_on_status_change(self):
        stale = "dashboard: stale"
        r = self.run_ta("create", "--key", KEY[:8], "--date", "2026-12-15", "--dry-run")
        self.assertNotIn(stale, r.stdout)
        r = self.run_ta("create", "--key", KEY[:8], "--date", "2026-12-15")
        self.assertIn(stale, r.stdout)
        app = "2026-12/initech-systems-staff-engineer-platform"
        r = self.run_ta("update", "--app", app, "--event", "cover letter drafted")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(stale, r.stdout)
        r = self.run_ta("update", "--app", app, "--status", "draft", "--next-step", "Finish letter")
        self.assertNotIn(stale, r.stdout)
        r = self.run_ta("update", "--app", app, "--status", "withdrawn", "--dry-run")
        self.assertNotIn(stale, r.stdout)
        r = self.run_ta("discard", "--app", app)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(stale, r.stdout)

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
        self.assertIn("only a draft or ready packet", r.stderr)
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

    A = "initech-systems-staff-engineer-platform"

    def test_draft_cannot_be_set_ready_or_sent_by_update(self):
        self.make(draft=True)
        for st in ("ready", "applied"):
            r = self.run_ta("update", "--app", self.A, "--status", st)
            self.assertEqual(r.returncode, 2, st)
        self.assertIn("status: draft", self.app())

    def test_ready_gate_fails_without_files_then_passes(self):
        self.make(draft=True)
        d = self.vault / "applications/2026-12" / self.A
        r = self.run_ta("ready", "--app", self.A)
        self.assertEqual(r.returncode, 2)
        self.assertIn("stays draft", r.stderr)
        self.assertIn("resume.md is missing", r.stderr)
        self.assertIn("status: draft", self.app())
        # a resume that is not approved wording fails check-resume
        (d / "resume.md").write_text("# Nobody\n\n## Skills\n\nInvented Skill\n")
        (d / "resume.pdf").write_bytes(b"/Type /Page\n/Type /Page\n")
        r = self.run_ta("ready", "--app", self.A)
        self.assertEqual(r.returncode, 2)
        self.assertIn("check-resume failed", r.stderr)
        self.assertIn("status: draft", self.app())

    def test_ready_passes_with_checks_green(self):
        # Stub the two checkers so the test covers the gate's own logic: files, PDFs, page counts.
        self.make(draft=True)
        d = self.vault / "applications/2026-12" / self.A
        (d / "resume.md").write_text("x")
        (d / "cover-letter.md").write_text("x")
        (d / "resume.pdf").write_bytes(b"/Type /Page\n/Type /Page\n")
        (d / "cover-letter.pdf").write_bytes(b"/Type /Page\n")
        sys.path.insert(0, str(SKILL / "scripts"))
        import track_application as ta
        real = ta.subprocess.run
        ta.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a, 0, "PASS", "")
        try:
            self.assertEqual(ta.gate(self.vault, d), [])
            (d / "cover-letter.pdf").write_bytes(b"/Type /Page\n/Type /Page\n")
            self.assertIn("cover-letter.pdf is 2 pages, not one", ta.gate(self.vault, d)[0])
            # Renamed upload copies are what the gate reads once the plain ones are gone.
            (d / "resume.pdf").rename(d / "Casey-Example-Initech-resume-2026-12-17-1745.pdf")
            (d / "cover-letter.pdf").unlink()
            (d / "Casey-Example-Initech-cover-letter-2026-12-17-1745.pdf").write_bytes(b"/Type /Page\n")
            self.assertEqual(ta.gate(self.vault, d), [])
        finally:
            ta.subprocess.run = real

    def test_wrapup_block_and_salary_rule(self):
        self.make()
        (self.vault / "profile/criteria.yaml").write_text("salary:\n  basis: base\n  target_ask: 225000\n  threshold: 200000\n  percent_of_range: 85\n  walk_away: 111111\n")
        post = self.vault / "applications/2026-12" / self.A / "posting.md"
        base = post.read_text()
        (post.parent / "resume.md").write_text("x")
        cases = [('salary: "$175,000 - $245,000"', 235000, "85%"),  # 175000+0.85*70000=234500
                 ('salary: "$150,000 - $190,000"', 190000, None),
                 ('salary: "$180K-$210K"', 206000, None),
                 ('salary: ""', 225000, None)]
        for field, number, _ in cases:
            post.write_text(base.replace('salary: ""', field) if field != 'salary: ""' else base)
            r = self.run_ta("wrapup", "--app", self.A)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn(f"Bare number: {number}", r.stdout, field)
            self.assertIn(f"${number:,} base, flexible on total compensation and benefits.", r.stdout)
            self.assertIn("https://www.linkedin.com/", r.stdout)
            self.assertNotIn("111111", r.stdout)
            self.assertIn("Resume: PDF missing | [MD](applications/2026-12/", r.stdout)
        self.assertIn("Cover letter: none", self.run_ta("wrapup", "--app", self.A).stdout)
        post.write_text(base + "\nUS Base Salary Pay Range$175,000\u2014$245,000 USD\n")  # salary blank, band in the text
        out = self.run_ta("wrapup", "--app", self.A).stdout
        self.assertIn("Bare number: 235000", out)
        self.assertIn("Read from the posting text; the salary field is blank.", out)

    def test_wrapup_library_attaches_file_cards(self):
        self.make()
        d = self.vault / "applications/2026-12" / self.A
        for f in ("resume.md", "resume.pdf", "cover-letter.md"):
            (d / f).write_text(f)
        up = d / "Casey-Example-Initech-resume-2026-12-17-1745.pdf"
        up.write_text("upload")
        lib = self.tmp / "library" / self.A
        out = self.run_ta("wrapup", "--app", self.A, "--library", str(lib)).stdout
        self.assertNotIn("Resume:", out)
        self.assertIn(f"Folder: {self.vault.resolve()}/applications/2026-12/{self.A}/", out)
        out = self.run_ta("wrapup", "--app", self.A, "--library", str(lib), "--folder-root", "~/Documents/vault/").stdout
        self.assertTrue(out.startswith(f"Folder: ~/Documents/vault/applications/2026-12/{self.A}/\n"), out)
        self.assertIn("Cover letter: PDF missing", out)
        self.assertNotIn("](", out)
        cards = out.split("Attach as file cards:\n")[1].split()
        self.assertEqual(cards, [str(lib / up.name), str(lib / "Casey-Example-Initech-resume-2026-12-17-1745.md"), str(lib / "cover-letter.md")])
        self.assertEqual((lib / up.name).read_text(), "upload")

    def test_wrapup_json_for_the_app(self):
        self.make()
        (self.vault / "profile/criteria.yaml").write_text("salary:\n  basis: base\n  target_ask: 225000\n  threshold: 200000\n  percent_of_range: 85\n  walk_away: 111111\n")
        d = self.vault / "applications/2026-12" / self.A
        (d / "resume.md").write_text("x")
        up = d / "Casey-Example-Initech-resume-2026-12-17-1745.pdf"
        up.write_text("upload")
        r = self.run_ta("wrapup", "--app", self.A, "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        j = json.loads(r.stdout)
        self.assertEqual(j["folder"], str(d.resolve()))
        self.assertEqual(j["resume"], {"md": str((d / "resume.md").resolve()), "pdf": str(up.resolve())})
        self.assertEqual(j["cover_letter"], {"md": None, "pdf": None})
        self.assertEqual(j["number"], 225000)
        self.assertIn("linkedin.com", j["linkedin"])
        self.assertNotIn("111111", r.stdout)
        self.assertFalse(list(self.tmp.glob("library*")))

    def test_missing_vault_profile(self):
        r = subprocess.run([sys.executable, str(SKILL / "scripts/track_application.py"), "list", "--vault", str(self.tmp)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("profile", r.stderr)


if __name__ == "__main__":
    unittest.main()
