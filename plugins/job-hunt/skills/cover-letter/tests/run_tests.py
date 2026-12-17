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

    def test_bullet_must_be_bank_wording(self):
        self.fails("cover-letter.md", "by 25% by moving", "by 40% by moving", "not a bullet bank wording copied exactly")

    def test_bullet_lost_qualifier_fails(self):
        self.fails("cover-letter.md", "Added tracing to the telemetry pipeline and removed a retry loop that slowed it.",
                   "Added tracing to the telemetry pipeline.", "Closest: 'Added tracing")

    def test_fact_used_twice(self):
        self.edit("cover-letter.md", "**Mentoring:** Mentored four engineers toward owning services end to end.",
                  "**Mentoring:** Cut cloud spend by 25% by moving batch jobs to spot capacity.")
        self.edit("cover-letter-reasoning.md", "resume: globex-mentoring", "resume: acme-cost")
        rc, out = self.check()
        self.assertEqual(rc, 1, out)
        self.assertIn("uses fact acme-cost a second time", out)

    def test_bullet_row_names_its_fact(self):
        self.fails("cover-letter-reasoning.md", "resume: acme-cost", "resume: acme-team", "must be 'resume: acme-cost'")

    def test_close_is_fixed(self):
        self.fails("cover-letter.md", "Thank you for your consideration.",
                   "I can relocate for this role. Thank you for your consideration.", "standard close")

    def test_lead_in_is_fixed(self):
        self.fails("cover-letter.md", "what you are looking for.", "what you need.", "lead-in must be exactly")

    def test_frame_must_be_summary_wording(self):
        self.fails("cover-letter.md", "I am a software engineer and architect with 15+ years",
                   "I am a staff engineer with 15+ years", "summary bank wording copied exactly")

    def test_opening_needs_role_line(self):
        self.fails("cover-letter.md", "That is why I am applying for your Staff Engineer role.",
                   "I want to be your Staff Engineer.", "That is why I am applying")

    def test_hook_pending_blocks(self):
        self.edit("cover-letter.md", "Telemetry pipelines fail at the retry loop nobody watches, so I treat the design records and the tracing as one job. ", "")
        self.fails("cover-letter-reasoning.md", "hook: approved", "hook: pending", "waiting for the applicant")

    def test_no_hook_passes(self):
        self.edit("cover-letter.md", "Telemetry pipelines fail at the retry loop nobody watches, so I treat the design records and the tracing as one job. ", "")
        t = (self.app / "cover-letter-reasoning.md").read_text().replace("hook: approved", "hook: none")
        t = "\n".join(l for l in t.splitlines() if not l.startswith("| Hook")) + "\n"
        (self.app / "cover-letter-reasoning.md").write_text(t)
        rc, out = self.check()
        self.assertEqual(rc, 0, out)

    def test_hook_none_with_text_fails(self):
        self.fails("cover-letter-reasoning.md", "hook: approved", "hook: none", "hook is none")

    def test_hook_row_must_match_letter(self):
        self.fails("cover-letter-reasoning.md", "so I treat the design records and the tracing as one job. |",
                   "so I treat the design records as one job. |", "whole approved hook")

    def test_hook_invented_number(self):
        self.edit("cover-letter.md", "Telemetry pipelines fail", "Most of 40 telemetry pipelines fail")
        self.fails("cover-letter-reasoning.md", "| Telemetry pipelines fail", "| Most of 40 telemetry pipelines fail", "'40' in the hook")

    def test_em_dash_and_parenthetical(self):
        for f in ("cover-letter.md", "cover-letter-reasoning.md"):
            self.edit(f, "as one job.", "as one job (daily).")
        rc, out = self.check()
        self.assertIn("Parentheses", out)

    def test_banned_word_and_applicant_phrase(self):
        for f in ("cover-letter.md", "cover-letter-reasoning.md"):
            self.edit(f, "so I treat", "so I leverage")
        rc, out = self.check()
        self.assertIn("'leverage'", out)

    def test_walk_away_never_appears(self):
        self.fails("cover-letter-reasoning.md", "Why |", "Why 120000 |", "walk-away")

    def test_signature_name(self):
        self.fails("cover-letter.md", "Kind regards,\nCasey Example", "Kind regards,\nKay Sample", "Signature name")

    def test_reasoning_rules(self):
        self.fails("cover-letter-reasoning.md", "hook: approved", "hook: maybe", "'hook: approved', 'none' or 'pending'")
        self.edit("cover-letter-reasoning.md", "hook: maybe", "hook: approved")
        self.fails("cover-letter-reasoning.md", "| Bullet: Mentoring |", "| Bullet: Coaching |", "Reasoning rows must be")
        self.edit("cover-letter-reasoning.md", "| Bullet: Coaching |", "| Bullet: Mentoring |")
        self.fails("cover-letter-reasoning.md", "| summary: s-opener |", "| applicant |", "summary: s-opener")

    def test_posting_quote_must_be_in_posting(self):
        self.fails("cover-letter-reasoning.md", "| controls cloud cost |", "| keeps cloud spend low |", "'Posting' must quote")

    def test_close_posting_cell_is_dash(self):
        self.fails("cover-letter-reasoning.md", "| - | fixed", "| controls cloud cost | fixed", "Posting cell is '-'")

    def test_table_shows_letter_text_and_posting_only(self):
        r = subprocess.run([*CMD, "table", "--vault", str(self.vault), "--app", APP], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        lines = r.stdout.splitlines()
        self.assertEqual(lines[0], "| Letter text | Posting |")
        self.assertEqual(len(lines), 2 + 1 + 4)
        self.assertIn("I am a software engineer", lines[2])
        self.assertIn("The Staff Engineer sets architecture; architecture for the telemetry pipeline", lines[2])
        self.assertIn("| **Cloud cost:** Cut cloud spend by 25% by moving batch jobs to spot capacity. | controls cloud cost |", r.stdout)
        self.assertNotIn("resume:", r.stdout)

    def test_company_hook_needs_url(self):
        self.fails("cover-letter-reasoning.md", "| applicant | Casey", "| company: nope | Casey", "source URL")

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
