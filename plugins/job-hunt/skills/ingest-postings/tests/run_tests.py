#!/usr/bin/env python3
"""Offline tests against examples/vault. Run: python3 -I tests/run_tests.py (from the skill folder)."""
import json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "scripts"))
VAULT_SRC = SKILL.parents[3] / "examples" / "vault"
import ledger, ingest_postings  # noqa: E402

P = lambda **k: {"source": "greenhouse", "url": "https://boards.example.com/acme/jobs/1", "company": "Acme Robotics",
                 "title": "Engineering Manager", "text": "Lead a team.", **k}


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = self.tmp / "vault"
        shutil.copytree(VAULT_SRC, self.vault)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def ingest(self, rows, *extra):
        f = self.tmp / "in.jsonl"
        f.write_text("\n".join(r if isinstance(r, str) else json.dumps(r) for r in rows) + "\n")
        return subprocess.run([sys.executable, str(SKILL / "scripts/ingest_postings.py"), "--vault", str(self.vault),
                               "--input", str(f), "--today", "2026-12-15", *extra], capture_output=True, text=True)

    def ledger_rows(self):
        return [json.loads(l) for f in sorted((self.vault / "postings/ledger").glob("*.jsonl")) for l in f.read_text().splitlines()]

    def test_new_posting_writes_note_and_ledger(self):
        r = self.ingest([P(location="Remote, US", technologies=["Python"], posted="2026-11-09T14:25:30-05:00")])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("new 1, duplicate 0, invalid 0", r.stdout)
        notes = list((self.vault / "postings/inbox").glob("*.md"))
        self.assertEqual(len(notes), 1)
        txt = notes[0].read_text()
        self.assertTrue(txt.startswith("---\nkey: "))
        self.assertIn('company: "Acme Robotics"', txt)
        self.assertIn("status: new", txt)
        self.assertIn("found: 2026-12-15\nposted: 2026-11-09\n", txt)
        self.assertIn('technologies: ["Python"]', txt)
        self.assertIn('tags: ["company/acme-robotics", "skill/python"]', txt)
        self.assertTrue(txt.endswith("Lead a team.\n"))
        row = self.ledger_rows()[0]
        self.assertEqual(list(row), list(ledger.FIELDS))
        self.assertEqual((row["found"], row["score"], row["decision"]), ("2026-12-15", None, None))
        self.assertTrue((self.vault / "postings/ledger/2026-12.jsonl").is_file())

    def test_posted_date_forms(self):
        self.assertEqual(ingest_postings.posted_date("2026-12-07T18:00:30.322+00:00"), "2026-12-07")
        self.assertEqual(ingest_postings.posted_date(1765065600000), "2025-12-07")
        self.assertEqual(ingest_postings.posted_date("sometime"), "")
        self.assertEqual(ingest_postings.posted_date(None), "")

    def test_backfill_posted_fills_blank_dates_only(self):
        import backfill_posted
        inbox = self.vault / "postings/inbox"; inbox.mkdir(parents=True, exist_ok=True)
        (self.vault / "postings/shortlist").mkdir(parents=True, exist_ok=True)
        def note(name, url, posted=None):
            extra = "" if posted is None else f"posted: {posted}\n"
            (inbox / name).write_text(f'---\nkey: k\nurl: "{url}"\nfound: 2026-12-15\n{extra}status: new\n---\nbody\n')
        note("a.md", "https://job-boards.greenhouse.io/acme/jobs/111")
        note("b.md", "https://jobs.ashbyhq.com/initech/9d04a633-2328-41f9-82c0-d71cb3a0ec00", posted="")
        note("c.md", "https://job-boards.greenhouse.io/acme/jobs/222")
        note("d.md", "https://example.com/careers/1")
        note("e.md", "https://job-boards.greenhouse.io/acme/jobs/333", posted="2026-01-01")
        calls = []
        def fake(url):
            calls.append(url)
            if url.endswith("/jobs/111"):
                return {"first_published": "2026-07-20T13:51:39-04:00", "updated_at": "2026-12-09T18:31:52-05:00"}
            if "ashbyhq" in url:
                return {"jobs": [{"id": "9d04a633-2328-41f9-82c0-d71cb3a0ec00", "publishedAt": "2026-12-07T18:00:30.322+00:00"}]}
            return None  # closed
        rc = backfill_posted.main(["--vault", str(self.vault)], boards=backfill_posted.Boards(fetch=fake))
        self.assertEqual(rc, 0)
        self.assertIn("found: 2026-12-15\nposted: 2026-07-20\nstatus", (inbox / "a.md").read_text())
        self.assertIn("posted: 2026-12-07\n", (inbox / "b.md").read_text())
        self.assertIn("found: 2026-12-15\nposted: \nstatus", (inbox / "c.md").read_text())
        self.assertIn("posted: \n", (inbox / "d.md").read_text())
        self.assertIn("posted: 2026-01-01\n", (inbox / "e.md").read_text())
        self.assertFalse(any("333" in c for c in calls))
        self.assertTrue((inbox / "a.md").read_text().endswith("---\nbody\n"))

    def test_rerun_is_duplicate_and_writes_nothing(self):
        self.ingest([P()])
        r = self.ingest([P()])
        self.assertIn("new 0, duplicate 1", r.stdout)
        self.assertEqual(len(self.ledger_rows()), 1)
        self.assertEqual(len(list((self.vault / "postings/inbox").glob("*.md"))), 1)

    def test_dedupe_within_batch_and_tracking_params(self):
        r = self.ingest([P(), P(url="https://www.boards.example.com/acme/jobs/1/?utm_source=x#apply")])
        self.assertIn("new 1, duplicate 1", r.stdout)

    def test_same_url_retitled_is_duplicate_but_gh_jid_distinguishes(self):
        self.ingest([P()])
        self.assertIn("duplicate 1", self.ingest([P(title="Engineering Manager II")]).stdout)
        a = P(url="https://x.example.com/careers?gh_jid=1", title="A")
        b = P(url="https://x.example.com/careers?gh_jid=2", title="B")
        self.assertIn("new 2", self.ingest([a, b]).stdout)

    def test_invalid_lines_reported_valid_still_ingested(self):
        bad = {k: v for k, v in P().items() if k != "text"}
        r = self.ingest([bad, "not json", P(url="ftp://x"), P(url="https://ok.example.com/j/2", title="Staff Engineer"),
                         P(url="https://ok.example.com/j/3", technologies="Python")])
        self.assertEqual(r.returncode, 2)
        self.assertIn("new 1, duplicate 0, invalid 4", r.stdout)
        self.assertIn("missing or empty text", r.stderr)
        self.assertEqual(len(self.ledger_rows()), 1)

    def test_pasted_posting_without_url_keys_on_text(self):
        a = P(source="paste", text="Lead the data team.")
        a.pop("url")
        r = self.ingest([a])
        self.assertIn("new 1, duplicate 0, invalid 0", r.stdout)
        self.assertEqual(self.ledger_rows()[0]["url"], "")
        self.assertIn("new 0, duplicate 1", self.ingest([a]).stdout)
        b = dict(a, text="A different posting.")
        self.assertIn("new 1", self.ingest([b]).stdout)

    def test_missing_url_still_invalid_unless_paste(self):
        a = P()
        a.pop("url")
        r = self.ingest([a])
        self.assertEqual(r.returncode, 2)
        self.assertIn("missing or empty url", r.stderr)

    def test_refresh_text_replaces_note_body_only(self):
        self.ingest([P(text="Summary only.")])
        note = next((self.vault / "postings/inbox").glob("*.md"))
        before = note.read_text().split("---\n", 2)[1]
        ledger_before = self.ledger_rows()
        r = self.ingest([P(text="Real posting text.\nMust know Go.", location="Remote, US")], "--refresh-text")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("new 0, duplicate 1", r.stdout)
        self.assertIn("text refreshed 1", r.stdout)
        txt = note.read_text()
        self.assertIn("Must know Go.", txt)
        self.assertNotIn("Summary only.", txt)
        self.assertIn('location: "Remote, US"', txt)
        self.assertEqual(self.ledger_rows(), ledger_before)
        self.assertEqual(self.ingest([P(text="Real posting text.\nMust know Go.", location="Remote, US")], "--refresh-text").stdout.count("text refreshed 0"), 1)

    def relink(self, *args):
        return subprocess.run([sys.executable, "-I", str(SKILL / "scripts/relink_posting.py"), "--vault", str(self.vault), *args],
                              capture_output=True, text=True)

    def test_relink_moves_link_and_keeps_the_job(self):
        board = P(source="board", url="https://jobboard.example.com/view/77?utm_source=x", text="Summary only.")
        self.ingest([board])
        key = self.ledger_rows()[0]["key"]
        ledger.update_line(self.vault, key, {"score": 71, "decision": "picked"})
        note = next((self.vault / "postings/inbox").glob("*.md"))
        pkt = self.vault / "applications/2026-12/acme-robotics-engineering-manager-x"
        pkt.mkdir(parents=True)
        (pkt / "posting.md").write_text(note.read_text())
        official = "https://boards.example.com/acme/jobs/1"
        r = self.relink("--key", key, "--url", official, "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("dry run", r.stdout)
        self.assertNotIn(official, note.read_text())
        r = self.relink("--key", key, "--url", official)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("notes updated 2", r.stdout)
        row = self.ledger_rows()[0]
        self.assertEqual((row["key"], row["url"], row["old_urls"]), (key, official, [board["url"]]))
        self.assertEqual((row["score"], row["decision"]), (71, "picked"))
        self.assertEqual(len(self.ledger_rows()), 1)
        for f in (note, pkt / "posting.md"):
            self.assertIn(f"url: {json.dumps(official)}\n", f.read_text())
            self.assertIn(f"key: {key}\n", f.read_text())
        # either link is now a duplicate of the same job, and the official page's text refreshes the same note
        r = self.ingest([P(source="board", url="https://jobboard.example.com/view/77")])
        self.assertIn("new 0, duplicate 1", r.stdout)
        r = self.ingest([P(text="Official text.", salary="$150,000 - $180,000")], "--refresh-text")
        self.assertIn(f"refreshed {key}", r.stdout)
        self.assertIn("Official text.", note.read_text())
        self.assertIn('salary: "$150,000 - $180,000"', note.read_text())
        # a second relink is a no-op; moving back swaps url and old_urls without duplicates
        self.assertIn("nothing to do", self.relink("--key", key, "--url", official + "/").stdout)
        self.relink("--key", key, "--url", board["url"])
        row = self.ledger_rows()[0]
        self.assertEqual((row["url"], row["old_urls"]), (board["url"], [official]))

    def test_relink_corrects_fields_without_moving(self):
        self.ingest([P(title="Engineering Manager (employer posting not found)", location="Detroit, MI", salary="")])
        key = self.ledger_rows()[0]["key"]
        note = next((self.vault / "postings/inbox").glob("*.md"))
        url = self.ledger_rows()[0]["url"]
        self.assertNotEqual(self.relink("--key", key).returncode, 0)  # nothing asked for
        r = self.relink("--key", key, "--location", "Remote, Michigan", "--title", "Engineering Manager")
        self.assertEqual(r.returncode, 0, r.stderr)
        txt = note.read_text()
        self.assertIn('location: "Remote, Michigan"\n', txt)
        self.assertIn('title: "Engineering Manager"\n', txt)
        row = self.ledger_rows()[0]
        self.assertEqual((row["key"], row["url"], row["title"], row.get("old_urls")), (key, url, "Engineering Manager", None))
        self.assertIn("nothing to do", self.relink("--key", key, "--location", "Remote, Michigan").stdout)

    def test_relink_refuses_a_link_owned_by_another_posting(self):
        self.ingest([P(), P(url="https://jobboard.example.com/view/77", source="board")])
        a, b = [r["key"] for r in self.ledger_rows()]
        before = self.ledger_rows()
        r = self.relink("--key", b, "--url", "https://boards.example.com/acme/jobs/1")
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"another posting, key {a}", r.stderr)
        self.assertEqual(self.ledger_rows(), before)
        self.assertNotEqual(self.relink("--key", "nosuchkey", "--url", "https://x.example.com/1").returncode, 0)

    def test_duplicate_without_flag_leaves_note_alone(self):
        self.ingest([P(text="Summary only.")])
        self.ingest([P(text="Other text.")])
        note = next((self.vault / "postings/inbox").glob("*.md"))
        self.assertIn("Summary only.", note.read_text())

    def test_dry_run_writes_nothing(self):
        r = self.ingest([P()], "--dry-run")
        self.assertIn("new 1", r.stdout)
        self.assertFalse((self.vault / "postings").exists())

    def test_corrupt_ledger_fails_loudly(self):
        d = self.vault / "postings/ledger"
        d.mkdir(parents=True)
        (d / "2026-11.jsonl").write_text("{broken\n")
        r = self.ingest([P()])
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("corrupt ledger line", r.stderr)
        self.assertFalse((self.vault / "postings/inbox").exists())

    def test_checks_earlier_months(self):
        self.ingest([P()])
        old = self.vault / "postings/ledger/2026-12.jsonl"
        old.rename(old.with_name("2026-10.jsonl"))
        self.assertIn("duplicate 1", self.ingest([P()]).stdout)

    def test_ledger_update_limited_fields(self):
        self.ingest([P()])
        key = self.ledger_rows()[0]["key"]
        run = lambda *a: subprocess.run([sys.executable, str(SKILL / "scripts/ledger.py"), *a, "--vault", str(self.vault),
                                         "--key", key], capture_output=True, text=True)
        r = run("update", "--score", "72", "--reasons", "loc:relocation,skills:missing:go", "--decision", "picked")
        self.assertEqual(r.returncode, 0, r.stderr)
        row = self.ledger_rows()[0]
        self.assertEqual((row["score"], row["decision"], row["url"]), (72, "picked", P()["url"]))
        self.assertEqual(row["reasons"], ["loc:relocation", "skills:missing:go"])
        self.assertNotEqual(run("update", "--decision", "maybe").returncode, 0)
        with self.assertRaises(SystemExit):
            ledger.update_line(self.vault, key, {"url": "x"})
        self.assertNotEqual(subprocess.run([sys.executable, str(SKILL / "scripts/ledger.py"), "lookup", "--vault",
                                            str(self.vault), "--key", "nope"], capture_output=True).returncode, 0)


class NormalizeUrl(unittest.TestCase):
    def test_session_values_stripped(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
        import ledger
        a = ledger.normalize_url("https://careers.example.com/jobs/abc?session_id=123_456.789")
        b = ledger.normalize_url("https://careers.example.com/jobs/abc?session_id=999&utm_source=x")
        self.assertEqual(a, b)
        self.assertEqual(a, "careers.example.com/jobs/abc")
        self.assertIn("gh_jid=5", ledger.normalize_url("https://x.example.com/job/?gh_jid=5&sid=1"))


if __name__ == "__main__":
    unittest.main()
