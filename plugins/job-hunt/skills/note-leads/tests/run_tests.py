#!/usr/bin/env python3
"""Offline tests against examples/vault with a fictional note. Run: python3 -I tests/run_tests.py (from the skill folder)."""
import json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL.parent / "ingest-postings" / "scripts"))
import ledger  # noqa: E402

VAULT_SRC = SKILL.parents[3] / "examples" / "vault"
SCRIPT = SKILL / "scripts" / "note_leads.py"
TD = '<td valign="top"><div>{}</div></td>'
BODY = ('<div>NEW</div>\n'
        '<div><a href="https://boards.example.com/acme/jobs/1?utm_source=x">Acme</a></div>\n<div><br></div>\n'
        '<div>https://boards.example.com/globex/jobs/2</div>\n<div><br></div>\n'
        '<div>PROCESSED</div>'
        '<table><tr>' + TD.format("Company") + TD.format("Rank") + '</tr>'
        '<tr><td><div><a href="https://boards.example.com/acme/jobs/1">Acme</a></div></td>' + TD.format("70 Good") + '</tr>'
        '<tr><td><div><a href="https://boards.example.com/old/jobs/9">Old</a></div></td>' + TD.format("50 Moderate") + '</tr></table>')


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = self.tmp / "vault"
        shutil.copytree(VAULT_SRC, self.vault)
        (self.vault / "postings" / "ledger").mkdir(parents=True, exist_ok=True)
        ledger.append_lines(self.vault, "2026-12", [{"key": "k1", "url": "https://boards.example.com/acme/jobs/1", "company": "Acme Robotics",
                            "title": "Staff Engineer", "source": "greenhouse", "found": "2026-12-10", "score": 70, "reasons": [],
                            "decision": None, "outcome": None, "criteria_v": 1}])
        self.html = self.tmp / "note.html"
        self.html.write_text(BODY)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *args, "--vault", str(self.vault)], capture_output=True, text=True)

    def test_check_flags_new_and_seen(self):
        r = self.run_cli("check", "--html", str(self.html))
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = [json.loads(x) for x in r.stdout.splitlines()]
        self.assertEqual([(x["status"], x["url"].split("/")[-1].split("?")[0]) for x in rows], [("seen", "1"), ("new", "2")])
        self.assertEqual(rows[0]["key"], "k1")  # tracking parameter stripped before the lookup
        self.assertIn("new 1, seen 1", r.stderr)

    def test_empty_new_is_quiet_success(self):
        self.html.write_text(BODY.split("<div>PROCESSED</div>")[0].split("<div>NEW</div>")[0] + "<div>NEW</div>\n<div>PROCESSED</div>")
        r = self.run_cli("check", "--html", str(self.html))
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        self.assertIn("nothing under NEW", r.stderr)

    def test_clear_needs_ledger_and_leaves_processed(self):
        out = self.tmp / "out.html"
        args = ("--html", str(self.html), "--out", str(out), "--backup-dir", str(self.tmp / "bk"))
        r = self.run_cli("clear", "--frag", "globex/jobs/2", *args)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not in the ledger", r.stderr)
        self.assertFalse(out.exists())
        r = self.run_cli("clear", "--frag", "acme/jobs/1", *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        new = out.read_text()
        self.assertNotIn("acme/jobs/1?utm", new)
        self.assertIn("globex/jobs/2", new)
        self.assertEqual(new.split("<div>PROCESSED</div>")[1], BODY.split("<div>PROCESSED</div>")[1])
        self.assertEqual(len(list((self.tmp / "bk").glob("*-before.html"))), 1)

    def test_clear_by_key_when_saved_under_employer_url(self):
        out = self.tmp / "out.html"
        args = ("--html", str(self.html), "--out", str(out), "--backup-dir", str(self.tmp / "bk"))
        r = self.run_cli("clear", "--frag", "globex/jobs/2=nokey", *args)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not in the ledger", r.stderr)
        r = self.run_cli("clear", "--frag", "globex/jobs/2=k1", *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("globex/jobs/2", out.read_text().split("<div>PROCESSED</div>")[0])

    def test_process_moves_link_adds_row_and_sorts(self):
        ledger.append_lines(self.vault, "2026-12", [{"key": "k2", "url": "https://boards.example.com/globex/careers/22", "company": "Globex Labs",
                            "title": "Platform Lead", "source": "note", "found": "2026-12-16", "score": 81, "reasons": ["align:track"],
                            "decision": None, "outcome": None, "criteria_v": 3}])
        inbox = self.vault / "postings" / "shortlist"
        inbox.mkdir(parents=True, exist_ok=True)
        (inbox / "k2.md").write_text('---\nkey: k2\nurl: "https://boards.example.com/globex/careers/22"\ncompany: "Globex Labs"\n'
                                     'title: "Platform Lead"\nsalary: "$150K - $190K"\nfound: 2026-12-16\nsummary: "Remote US. FIT: a. GAP: b."\n---\nText.\n')
        body = BODY.replace(TD.format("50 Moderate"), TD.format("50 Moderate") + TD.format("2026-12-01")).replace(
            TD.format("70 Good"), TD.format("70 Good") + TD.format("2026-12-10"))
        self.html.write_text(body)
        out = self.tmp / "out.html"
        r = self.run_cli("process", "--keys", "k2", "--frag", "globex/jobs/2=k2", "--html", str(self.html), "--out", str(out),
                         "--backup-dir", str(self.tmp / "bk"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("added 1 PROCESSED rows", r.stdout)
        pre, post = out.read_text().split("<div>PROCESSED</div>")
        self.assertNotIn("globex/jobs/2", pre)
        self.assertIn("acme/jobs/1?utm", pre)
        order = [x for x in ("globex/careers/22", "acme/jobs/1", "old/jobs/9")]
        self.assertEqual(sorted(order, key=post.index), order)  # 12-16, 12-10, 12-01
        self.assertIn("81 Strong", post)
        self.assertIn("Remote US. FIT: a. GAP: b.", post)
        self.assertIn("Not applied", post)
        self.html.write_text(out.read_text())
        r = self.run_cli("process", "--keys", "k2", "--html", str(self.html), "--out", str(out), "--backup-dir", str(self.tmp / "bk"))
        self.assertIn("added 0 PROCESSED rows", r.stdout)  # no second row for the same link

    def test_process_refuses_unknown_key(self):
        r = self.run_cli("process", "--keys", "nope", "--html", str(self.html), "--out", str(self.tmp / "o.html"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not in the ledger", r.stderr)

    def test_clear_ambiguous_fragment_refused(self):
        r = self.run_cli("clear", "--frag", "boards.example.com", "--html", str(self.html), "--out", str(self.tmp / "o.html"),
                         "--backup-dir", str(self.tmp / "bk"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("expected 1", r.stderr)

    def test_clear_and_process_take_a_link_pasted_twice(self):
        dup = '<div>https://boards.example.com/acme/jobs/1?utm_medium=y</div>\n<div><br></div>\n'
        self.html.write_text(BODY.replace("<div>PROCESSED</div>", dup + "<div>PROCESSED</div>"))
        out = self.tmp / "out.html"
        args = ("--html", str(self.html), "--out", str(out), "--backup-dir", str(self.tmp / "bk"))
        r = self.run_cli("clear", "--frag", "acme/jobs/1", *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("cleared 2 entries for 1 fragments", r.stdout)
        pre = out.read_text().split("<div>PROCESSED</div>")[0]
        self.assertNotIn("acme/jobs/1", pre)
        self.assertIn("globex/jobs/2", pre)
        r = self.run_cli("process", "--keys", "k1", "--frag", "acme/jobs/1=k1", *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("moved 2 NEW entries", r.stdout)

    def test_relink_points_row_at_official_link_and_fixes_title(self):
        board = "https://boards.example.com/old/jobs/9"
        official = "https://careers.example.com/initech/jobs/9"
        ledger.append_lines(self.vault, "2026-12", [{"key": "k9", "url": board, "company": "Initech",
                            "title": "Backend Engineer (employer posting not found)", "source": "note", "found": "2026-12-01",
                            "score": 50, "reasons": [], "decision": None, "outcome": None, "criteria_v": 3}])
        inbox = self.vault / "postings" / "inbox"
        inbox.mkdir(parents=True, exist_ok=True)
        note = inbox / "2026-12-01-initech-backend-engineer-k9.md"
        note.write_text(f'---\nkey: k9\nurl: "{board}"\ncompany: "Initech"\ntitle: "Backend Engineer (employer posting not found)"\n'
                        'location: "Springfield, IL"\nsalary: ""\nfound: 2026-12-01\n---\nText.\n')
        row = ('<tr><td><div><u><a href="' + board + '">Initech</a></u><br></div>\n'
               '<div>Backend Engineer (employer posting not found)</div>\n</td>' + TD.format("50 Moderate") + '</tr>')
        old_row = '<tr><td><div><a href="https://boards.example.com/old/jobs/9">Old</a></div></td>' + TD.format("50 Moderate") + '</tr>'
        self.html.write_text(BODY.replace(old_row, row))
        relink = SKILL.parent / "ingest-postings" / "scripts" / "relink_posting.py"
        r = subprocess.run([sys.executable, "-I", str(relink), "--vault", str(self.vault), "--key", "k9", "--url", official,
                            "--location", "Remote, Illinois"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        txt = note.read_text()
        self.assertIn('title: "Backend Engineer"\n', txt)
        self.assertIn('location: "Remote, Illinois"\n', txt)
        self.assertEqual(json.loads(subprocess.run([sys.executable, "-I", str(SKILL.parent / "ingest-postings/scripts/ledger.py"),
                         "lookup", "--vault", str(self.vault), "--key", "k9"], capture_output=True, text=True).stdout)["title"], "Backend Engineer")
        out = self.tmp / "out.html"
        args = ("--html", str(self.html), "--out", str(out), "--backup-dir", str(self.tmp / "bk"))
        r = self.run_cli("relink", "--keys", "k9", "--dry-run", *args)
        self.assertIn("relinked 1 (dry run", r.stdout)
        self.assertFalse(out.exists())
        r = self.run_cli("relink", "--keys", "k9", *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        new = out.read_text()
        self.assertIn(f'href="{official}"', new)
        self.assertNotIn(board, new)
        self.assertNotIn("not found", new)
        self.assertIn("<div>Backend Engineer</div>", new)
        self.assertIn("acme/jobs/1", new)  # other rows untouched
        self.assertEqual(new.replace(official, board).replace("<div>Backend Engineer</div>",
                         "<div>Backend Engineer (employer posting not found)</div>"), self.html.read_text())
        self.html.write_text(new)
        r = self.run_cli("relink", "--keys", "k9", *args)
        self.assertIn("relinked 0", r.stdout)  # nothing left on the old link

    def test_reconcile_lists_rows_missing_from_ledger(self):
        r = self.run_cli("reconcile", "--html", str(self.html))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([json.loads(x)["url"] for x in r.stdout.splitlines()], ["https://boards.example.com/old/jobs/9"])
        self.assertIn("rows 2, not in the ledger 1", r.stderr)

    def test_seen_by_company(self):
        r = self.run_cli("seen", "--company", "acme robotics")
        self.assertEqual(json.loads(r.stdout)["key"], "k1")

    def test_note_name_comes_from_the_vault(self):
        sys.path.insert(0, str(SKILL / "scripts"))
        import note_leads
        ns = type("A", (), {"note": None, "vault": str(self.vault)})
        self.assertEqual(note_leads.note_name(ns), "Shared Job Leads")
        (self.vault / "profile/note-leads.yaml").unlink()
        with self.assertRaises(SystemExit) as e:
            note_leads.note_name(ns)
        self.assertIn("note-leads.yaml", str(e.exception))
        self.assertEqual(note_leads.note_name(type("A", (), {"note": "Other", "vault": str(self.vault)})), "Other")

    def test_real_note_needs_macos_or_html(self):
        if sys.platform == "darwin":
            self.skipTest("on macOS the real note would be read")
        r = self.run_cli("check")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("macOS", r.stderr)

    def test_relinked_posting_still_matches_its_old_link(self):
        sys.path.insert(0, str(SKILL.parent / "ingest-postings" / "scripts"))
        ledger.relink_line(self.vault, "k1", "https://careers.acme.example/jobs/1")
        ledger.update_line(self.vault, "k1", {"decision": "picked"})
        r = self.run_cli("check", "--html", str(self.html))
        rows = [json.loads(x) for x in r.stdout.splitlines()]
        self.assertEqual((rows[0]["status"], rows[0]["key"]), ("seen", "k1"))
        r = self.run_cli("reconcile", "--html", str(self.html))
        self.assertIn("not in the ledger 1", r.stderr)  # only the Old row; the Acme row matches by its old link
        out = self.tmp / "out.html"
        r = self.run_cli("process", "--keys", "k1", "--html", str(self.html), "--out", str(out), "--backup-dir", str(self.tmp / "bk"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("added 0 PROCESSED rows", r.stdout)  # the row with the old link already stands for this job

    def test_refresh_updates_status_cell_only(self):
        ledger.append_lines(self.vault, "2026-12", [
            {"key": "k3", "url": "https://boards.example.com/initech/jobs/3", "company": "Initech", "title": "EM", "source": "lever",
             "found": "2026-12-11", "score": 62, "reasons": [], "decision": "passed", "outcome": None, "criteria_v": 1},
            {"key": "k4", "url": "https://boards.example.com/hooli/jobs/4", "company": "Hooli", "title": "SWE", "source": "lever",
             "found": "2026-12-11", "score": 66, "reasons": [], "decision": None, "outcome": None, "criteria_v": 1}])
        app = self.vault / "applications" / "2026-12" / "acme-staff-engineer"
        app.mkdir(parents=True)
        (app / "posting.md").write_text("---\nkey: k1\nurl: https://boards.example.com/acme/jobs/1\n---\ntext\n")
        (app / "application.md").write_text("---\ncompany: Acme Robotics\napplied: 2026-12-12\nstatus: interviewing\n---\n")

        def row(url, name, status):
            return (f'<tr><td><div><a href="{url}">{name}</a></div></td>' + TD.format("70 Good") + TD.format("2026-12-10")
                    + TD.format(status) + TD.format("") + TD.format("Remote. FIT: x.") + "</tr>")
        rows = [row("https://boards.example.com/acme/jobs/1", "Acme", "Not applied (two reqs, see 1234)"),          # application: interviewing
                row("https://boards.example.com/initech/jobs/3", "Initech", "Not applied"),    # ledger: passed
                row("https://boards.example.com/hooli/jobs/4", "Hooli", "<b>Applied 2026-11-01</b>"),  # no application: keep
                row("https://boards.example.com/old/jobs/9", "Old", "Not applied")]            # not in vault: keep
        head = "<tr>" + "".join(TD.format(h) for h in ("Company", "Rank", "Found", "Status", "Salary", "Summary")) + "</tr>"
        self.html.write_text("<div>NEW</div>\n<div>PROCESSED</div><table>" + head + "".join(rows) + "</table>")
        out = self.tmp / "out.html"
        r = self.run_cli("refresh", "--dry-run", "--html", str(self.html))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("status changes 2 (dry run", r.stdout)
        r = self.run_cli("refresh", "--html", str(self.html), "--out", str(out), "--backup-dir", str(self.tmp / "bk"))
        self.assertEqual(r.returncode, 0, r.stderr)
        new = out.read_text()
        self.assertIn("<b>Interviewing, applied 2026-12-12 (two reqs, see 1234)</b>", new)
        self.assertIn("<div>Passed</div>", new)
        self.assertIn("<b>Applied 2026-11-01</b>", new)
        self.assertEqual(new.count("Not applied"), 1)
        self.assertEqual(new.replace("<b>Interviewing, applied 2026-12-12 (two reqs, see 1234)</b>", "Not applied (two reqs, see 1234)").replace("<div>Passed</div>", "<div>Not applied</div>")
                         .replace("</div>\n</td>", "</div></td>"), self.html.read_text())
        r = self.run_cli("refresh", "--html", str(out), "--out", str(self.tmp / "again.html"))
        self.assertIn("status changes 0", r.stdout)  # a kept note does not repeat on the next run
        self.assertFalse((self.tmp / "again.html").exists())

    def test_closed_posting_shows_closed_not_passed(self):
        ledger.append_lines(self.vault, "2026-12", [
            {"key": "k5", "url": "https://boards.example.com/umbrella/jobs/5", "company": "Umbrella", "title": "EM", "source": "note",
             "found": "2026-12-12", "score": 70, "reasons": [], "decision": "passed", "outcome": "closed", "criteria_v": 1},
            {"key": "k6", "url": "https://boards.example.com/vandelay/jobs/6", "company": "Vandelay", "title": "SWE", "source": "note",
             "found": "2026-12-12", "score": 65, "reasons": [], "decision": "passed", "outcome": "closed", "criteria_v": 1}])

        def row(url, name, status):
            return (f'<tr><td><div><a href="{url}">{name}</a></div></td>' + TD.format("70 Good") + TD.format("2026-12-10")
                    + TD.format(status) + TD.format("") + TD.format("") + "</tr>")
        head = "<tr>" + "".join(TD.format(h) for h in ("Company", "Rank", "Found", "Status", "Salary", "Summary")) + "</tr>"
        rows = [row("https://boards.example.com/umbrella/jobs/5", "Umbrella", "Passed (req 77)"),
                row("https://boards.example.com/vandelay/jobs/6", "Vandelay", "<b>Interviewing, applied 2026-12-01</b>")]
        self.html.write_text("<div>NEW</div>\n<div>PROCESSED</div><table>" + head + "".join(rows) + "</table>")
        out = self.tmp / "out.html"
        r = self.run_cli("refresh", "--html", str(self.html), "--out", str(out), "--backup-dir", str(self.tmp / "bk"))
        self.assertEqual(r.returncode, 0, r.stderr)
        new = out.read_text()
        self.assertIn("<div>Closed (req 77)</div>", new)  # handwritten text kept
        self.assertIn("<b>Interviewing, applied 2026-12-01</b>", new)  # a later status is never replaced
        self.assertIn("status changes 1", r.stdout)
        # a new row for a closed posting says Closed too
        sys.path.insert(0, str(SKILL / "scripts"))
        import note_leads
        led = {"key": "k5", "decision": "passed", "outcome": "closed", "score": 70, "reasons": []}
        self.assertEqual(note_leads.status_text(led, None), "Closed")
        self.assertEqual(note_leads.status_text(dict(led, outcome=None), None), "Passed")

    def gated(self, key, n, reasons, summary=""):
        ledger.append_lines(self.vault, "2026-12", [{"key": key, "url": f"https://boards.example.com/gated/jobs/{n}", "company": f"Gated {n}",
                            "title": "Engineer", "source": "note", "found": "2026-12-20", "score": None, "reasons": reasons,
                            "decision": None, "outcome": None, "criteria_v": 3}])
        inbox = self.vault / "postings" / "inbox"
        inbox.mkdir(parents=True, exist_ok=True)
        (inbox / f"{key}.md").write_text(f'---\nkey: {key}\nurl: "https://boards.example.com/gated/jobs/{n}"\ncompany: "Gated {n}"\n'
                                         f'title: "Engineer"\nfound: 2026-12-20\nreasons: {json.dumps(reasons)}\n'
                                         f'summary: {json.dumps(summary)}\n---\nText.\n')

    def test_process_gives_excluded_row_a_reason(self):
        self.gated("g1", 1, ["gate:clearance", "loc:relocation", "company:unclassified"])
        self.gated("g2", 2, ["gate:out_of_scope"], "Not software: mining engineering, needs a PE license.")
        out = self.tmp / "out.html"
        r = self.run_cli("process", "--keys", "g1,g2", "--html", str(self.html), "--out", str(out), "--backup-dir", str(self.tmp / "bk"))
        self.assertEqual(r.returncode, 0, r.stderr)
        post = out.read_text().split("<div>PROCESSED</div>")[1]
        self.assertIn("<div>Needs a security clearance; would need relocation.</div>", post)  # codes in plain words
        self.assertIn("<div>Not software: mining engineering, needs a PE license.</div>", post)  # the posting's own reason wins
        self.assertEqual(post.count("0 Excluded"), 2)

    def test_reason_text(self):
        sys.path.insert(0, str(SKILL / "scripts"))
        import note_leads
        self.assertEqual(note_leads.reason_text(["excl:core:kotlin", "align:track"]), "Main work is kotlin, below the level needed.")
        self.assertEqual(note_leads.reason_text(["loc:relocation", "gate:title_dropped", "excl:pay"]),
                         "Title is excluded by the search; pay band is under the floor; would need relocation.")
        self.assertEqual(note_leads.reason_text(["loc:relocation", "skills:strong"]), "")  # relocation alone is no exclusion
        self.assertEqual(note_leads.summary_text({"reasons": ["align:track"]}, {}), "")

    def test_reasons_fills_empty_excluded_summaries_only(self):
        self.gated("g1", 1, ["gate:clearance"])
        self.gated("g2", 2, ["gate:out_of_scope"], "Not software: mining engineering.")

        def row(url, rank, status, summary):
            return (f'<tr><td><div><a href="{url}">X</a></div></td>' + TD.format(rank) + TD.format("2026-12-20")
                    + TD.format(status) + TD.format("") + TD.format(summary) + "</tr>")
        head = "<tr>" + "".join(TD.format(h) for h in ("Company", "Rank", "Found", "Status", "Salary", "Summary")) + "</tr>"
        rows = [row("https://boards.example.com/gated/jobs/1", "0 Excluded", "Passed (see thread)", ""),        # fill from codes
                row("https://boards.example.com/gated/jobs/2", "0 Excluded", "Not applied", ""),                # fill from summary
                row("https://boards.example.com/gated/jobs/2?x", "0 Excluded", "Not applied", "typed by hand"),  # has text: keep
                row("https://boards.example.com/acme/jobs/1", "70 Good", "Not applied", ""),                    # not Excluded: keep
                row("https://boards.example.com/old/jobs/9", "0 Excluded", "Not applied", "")]                  # not in vault: keep
        self.html.write_text("<div>NEW</div>\n<div>PROCESSED</div><table>" + head + "".join(rows) + "</table>")
        r = self.run_cli("reasons", "--dry-run", "--html", str(self.html))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Excluded with no summary 3, filled 2, left empty 1 (dry run", r.stdout)
        out = self.tmp / "out.html"
        r = self.run_cli("reasons", "--html", str(self.html), "--out", str(out), "--backup-dir", str(self.tmp / "bk"))
        self.assertEqual(r.returncode, 0, r.stderr)
        new = out.read_text()
        self.assertEqual(new.replace("<div>Needs a security clearance.</div>\n</td>", "<div></div></td>")
                         .replace("<div>Not software: mining engineering.</div>\n</td>", "<div></div></td>"), self.html.read_text())
        self.assertIn("Passed (see thread)", new)
        r = self.run_cli("reasons", "--html", str(out), "--out", str(self.tmp / "again.html"))
        self.assertIn("filled 0", r.stdout)
        self.assertFalse((self.tmp / "again.html").exists())


if __name__ == "__main__":
    unittest.main()
