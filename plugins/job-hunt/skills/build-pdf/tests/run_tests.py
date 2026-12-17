#!/usr/bin/env python3
"""Offline tests against examples/vault. Run: python3 -I tests/run_tests.py (from the skill folder). Needs reportlab."""
import re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
VAULT_SRC = SKILL.parents[3] / "examples" / "vault"
TAILOR = SKILL.parent / "tailor-resume" / "scripts" / "tailor_resume.py"
CMD = [sys.executable, str(SKILL / "scripts/build_pdf.py")]


def pages(pdf):
    return len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", Path(pdf).read_bytes()))


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = self.tmp / "vault"
        shutil.copytree(VAULT_SRC, self.vault)
        self.app = self.vault / "applications" / "2026-12" / "acme-robotics-engineering-manager"
        subprocess.run([sys.executable, str(TAILOR), "build", "--vault", str(self.vault), "--plan", "/dev/stdin",
                        "--out", str(self.app / "resume.md")], input='{"base":"em"}', text=True, capture_output=True, check=True)
        (self.app / "cover-letter.md").write_text("Dear Team,\n\nOpening **line** here.\n\n- One.\n- Two.\n\nThanks,\nCasey Example\n")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_cmd(self, *args):
        return subprocess.run([*CMD, *args, "--vault", str(self.vault)], capture_output=True, text=True)

    def test_short_resume_fails_two_page_rule_beside_markdown(self):
        r = self.run_cmd("resume", str(self.app))
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertTrue((self.app / "resume.pdf").exists())
        self.assertIn("not two", r.stdout)

    def test_two_page_resume_passes_check_resume(self):
        md = self.app / "resume.md"
        t = md.read_text()
        # Grow the file past one page, render elsewhere so check-resume does not read it.
        big = t.replace("\n- Directed", "\n" + "".join("- Filler line number %d to take space on the page.\n" % i for i in range(60)) + "- Directed")
        long_md = self.tmp / "long.md"
        long_md.write_text(big)
        out = self.tmp / "long-render.pdf"
        r = self.run_cmd("resume", str(long_md), "--output", str(out))
        self.assertEqual(pages(out), 2, r.stdout)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_page_count_matches_check_resume(self):
        # check-resume counts pages from the PDF beside the markdown.
        self.run_cmd("resume", str(self.app))
        chk = SKILL.parent / "check-resume" / "scripts" / "check_resume.py"
        r = subprocess.run([sys.executable, str(chk), "--vault", str(self.vault), str(self.app / "resume.md")], capture_output=True, text=True)
        self.assertIn("PDF is 1 pages, not two", r.stdout)

    def test_letter_one_page_and_library_copy(self):
        lib = self.tmp / "lib"
        r = self.run_cmd("letter", str(self.app), "--date", "December 15, 2026", "--library", str(lib))
        self.assertEqual(r.returncode, 0, r.stdout)
        names = [p.name for p in lib.iterdir()]
        self.assertEqual(len(names), 1)
        self.assertRegex(names[0], r"^Casey-Example-Acme-Robotics-cover-letter-\d{4}-\d\d-\d\d-\d{4}\.pdf$")
        self.assertEqual(pages(self.app / names[0]), 1)
        self.assertFalse((self.app / "cover-letter.pdf").exists(), "a passing PDF is renamed, not copied")

    def test_upload_copy_replaces_older_one(self):
        old = self.app / "Casey-Example-Acme-Robotics-cover-letter-2026-01-01-0900.pdf"
        old.write_bytes(b"old")
        keep = self.app / "Casey-Example-Acme-Robotics-resume-2026-01-01-0900.pdf"
        keep.write_bytes(b"resume")
        self.run_cmd("letter", str(self.app), "--date", "December 15, 2026")
        copies = sorted(p.name for p in self.app.glob("Casey-Example-Acme-Robotics-cover-letter-*.pdf"))
        self.assertEqual(len(copies), 1)
        self.assertNotEqual(copies[0], old.name)
        self.assertTrue(keep.exists())

    def test_failing_pdf_keeps_plain_name(self):
        self.run_cmd("resume", str(self.app))  # the example resume is one page, so it fails
        self.assertTrue((self.app / "resume.pdf").exists())
        self.assertEqual(list(self.app.glob("Casey-Example-*-resume-*.pdf")), [])
    def test_letter_too_long_fails(self):
        (self.app / "cover-letter.md").write_text("Dear Team,\n\n" + "\n\n".join(["Sentence of filler words for length. " * 12] * 14) + "\n\nThanks,\nCasey\n")
        r = self.run_cmd("letter", str(self.app))
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("past one page", r.stdout)

    def test_pdf_is_uncompressed_and_has_no_links_in_resume(self):
        self.run_cmd("resume", str(self.app))
        data = (self.app / "resume.pdf").read_bytes()
        self.assertNotIn(b"/FlateDecode", data)
        self.assertNotIn(b"/Subtype /Link", data)

    def test_missing_files_exit_2(self):
        r = self.run_cmd("resume", str(self.tmp / "nope"))
        self.assertEqual(r.returncode, 2)
        shutil.rmtree(self.vault / "profile")
        r = self.run_cmd("letter", str(self.app))
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main(verbosity=1)
