#!/usr/bin/env python3
"""Offline tests against examples/vault. Run: python3 -I tests/run_tests.py (from the skill folder)."""
import json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "scripts"))
VAULT_SRC = SKILL.parents[3] / "examples" / "vault"
FIX = SKILL / "tests" / "fixtures" / "ats"
import lib, shared_filter, find_postings  # noqa: E402
from portals import ats_search, jsearch, jobspipe  # noqa: E402


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = self.tmp / "vault"
        shutil.copytree(VAULT_SRC, self.vault)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_cli(self, *args, env=None):
        e = {**os.environ, **(env or {})}
        return subprocess.run([sys.executable, str(SKILL / "scripts" / "find_postings.py"),
                               "--vault", str(self.vault), *args], capture_output=True, text=True, env=e)

    def test_ats_feeds_end_to_end(self):
        out = self.tmp / "out.jsonl"
        r = self.run_cli("--out", str(out), "--today", "2026-12-15", "--portal", "greenhouse",
                         "--portal", "lever", "--portal", "ashby", env={"JOBHUNT_FIXTURES": str(FIX)})
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = [json.loads(l) for l in out.read_text().splitlines()]
        self.assertEqual(sorted(x["title"] for x in rows),
                         ["Engineering Manager, Platform", "Forward Deployed Engineer", "Principal Engineer"])
        for x in rows:
            for f in lib.REQUIRED:
                self.assertTrue(x[f], f)
        runs = [json.loads(l) for f in (self.vault / "postings/runs").glob("*.jsonl") for l in f.read_text().splitlines()]
        self.assertEqual(len(runs), 4)  # three boards and the dedupe line
        self.assertTrue(all(x["stop_reason"] == "no_more_pages" for x in runs))
        self.assertEqual(runs[-1]["portal"], "dedupe")
        drops = {k for x in runs for k in x.get("dropped", {})}
        self.assertEqual(drops, {"title:not_in_keep", "age:too_old", "pay:band_short", "missing:url"})
        self.assertFalse((self.vault / "postings/inbox").exists())
        em = next(x for x in rows if x["title"] == "Engineering Manager, Platform")
        self.assertEqual((em["salary"], em["pay_min"], em["pay_max"]), ("$180,000 - $240,000 USD", 180000, 240000))

    def test_greenhouse_pay_from_structured_ranges(self):
        from portals import ats_feeds
        j = {"pay_input_ranges": [
            {"min_cents": 17500000, "max_cents": 24500000, "currency_type": "USD"},
            {"min_cents": 15000000, "max_cents": 21000000, "currency_type": "USD"},
            {"min_cents": 9000000, "max_cents": 12000000, "currency_type": "EUR"}]}
        self.assertEqual(ats_feeds.greenhouse_pay(j, ""), ("$150,000 - $245,000 USD", 150000, 245000))

    def test_greenhouse_pay_from_content_dash_variants(self):
        from portals import ats_feeds
        # Greenhouse sends content HTML-escaped; the pay box renders spans around an &mdash; divider.
        box = ('&lt;div class="title"&gt;US Base Salary Pay Range&lt;/div&gt;&lt;div class="pay-range"&gt;'
               '&lt;span&gt;$175,000&lt;/span&gt;&lt;span class="divider"&gt;&amp;mdash;&lt;/span&gt;'
               '&lt;span&gt;$245,000 USD&lt;/span&gt;&lt;/div&gt;')
        self.assertEqual(ats_feeds.greenhouse_pay({}, lib.strip_html(box)), ("$175,000—$245,000 USD", 175000, 245000))
        for text, want in [("Pay Range $175,000 - $245,000 USD", (175000, 245000)),
                           ("Pay Range: $175,000 – $245,000", (175000, 245000)),
                           ("Base pay $180K to $220K per year", (180000, 220000)),
                           ("between $150,000 and 190,000 annually", (150000, 190000))]:
            got = ats_feeds.greenhouse_pay({}, text)
            self.assertEqual(got[1:], want, text)
        self.assertEqual(ats_feeds.greenhouse_pay({}, "$45 - $60 per hour. Raised $20M."), (None, None, None))
        self.assertEqual(ats_feeds.greenhouse_pay({}, "New hire equity: $32,000-$48,000"), (None, None, None))
        self.assertEqual(ats_feeds.greenhouse_pay({}, "Range $175,120 - $218,9003"), (None, None, None))  # malformed amount
        self.assertEqual(ats_feeds.greenhouse_pay({}, "Sign-on bonus $20,000 - $30,000; base $150,000 - $190,000")[1:],
                         (150000, 190000))

    def test_posting_writes_salary_from_numbers(self):
        p = lib.posting("lever", "u", "c", "t", "x", pay_min=120000, pay_max=140000)
        self.assertEqual(p["salary"], "$120,000 - $140,000 USD")
        self.assertNotIn("salary", lib.posting("jsearch", "u", "c", "t", "x", pay_min=40, pay_max=55))
        self.assertEqual(lib.posting("ashby", "u", "c", "t", "x", salary="$1", pay_max=200000)["salary"], "$1")

    def test_missing_fixture_is_error_stop_and_exit_2(self):
        r = self.run_cli("--out", str(self.tmp / "o"), "--portal", "lever", env={"JOBHUNT_FIXTURES": str(self.tmp)})
        self.assertEqual(r.returncode, 2)
        self.assertIn("FAILED", r.stderr)

    def test_missing_profile_file_fails_loudly(self):
        (self.vault / "profile/portals.yaml").unlink()
        r = self.run_cli("--out", str(self.tmp / "o"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("missing vault file", r.stderr)

    def test_aggregator_without_key_fails_loudly(self):
        p = self.vault / "profile/portals.yaml"
        p.write_text(p.read_text().replace("aggregator:\n    enabled: false", "aggregator:\n    enabled: true"))
        r = self.run_cli("--out", str(self.tmp / "o"), "--portal", "jsearch", env={"JSEARCH_API_KEY": ""})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("JSEARCH_API_KEY", r.stderr)

    def test_unknown_values_pass_filter(self):
        s = lib.load_yaml(self.vault, "profile/searches.yaml")
        p = lib.posting("x", "https://e.com/1", "Co", "Staff Engineer", "t")
        self.assertIsNone(shared_filter.check(p, s))

    def test_jsearch_paging_and_budget(self):
        s = lib.load_yaml(self.vault, "profile/searches.yaml")
        calls = []
        def fake(url, headers=None, body=None, timeout=30):
            calls.append(url)
            return {"data": [{"job_title": "AI Engineer", "employer_name": "Co", "job_apply_link": f"https://x/{len(calls)}",
                              "job_description": "d"}], "cursor": "c"}
        with mock.patch.object(lib, "fetch_json", fake), mock.patch.dict(os.environ, {"JSEARCH_API_KEY": "k"}):
            res = list(jsearch.run("jsearch", s, {"max_pages": 2, "max_requests": 3}, {}))
        self.assertEqual(len(calls), 3)
        self.assertEqual(res[0][2:4], (2, "page_limit"))
        self.assertIn("work_from_home=true", calls[0])
        self.assertIn("date_posted=month", calls[0])

    def test_jobspipe_queries_and_blocked(self):
        s = lib.load_yaml(self.vault, "profile/searches.yaml")
        qs = dict(jobspipe.queries(s))
        self.assertEqual(set(qs), {"em:remote", "em:onsite", "ic:remote", "ic:onsite"})
        self.assertNotIn("min_salary_usd", qs["em:remote"])
        self.assertTrue(qs["em:remote"]["remote"])
        def boom(*a, **k):
            raise lib.Blocked("HTTP 403")
        with mock.patch.object(lib, "fetch_json", boom), mock.patch.dict(os.environ, {"JOBSPIPE_API_KEY": "k"}):
            res = list(jobspipe.run("jobspipe", s, {}, {}))
        self.assertTrue(all(r[3] == "blocked" for r in res))

    def test_ats_search_translate_and_harvest(self):
        s = lib.load_yaml(self.vault, "profile/searches.yaml")
        qs = ats_search.translate(s)
        self.assertTrue(all("site:" not in q["query"] for q in qs))
        gh = next(q for q in qs if q["ats"] == "greenhouse")
        self.assertEqual(gh["allowed_domains"], ["boards.greenhouse.io", "job-boards.greenhouse.io"])
        self.assertEqual(len({q["id"] for q in qs}), len(qs))
        pc = lib.load_yaml(self.vault, "profile/portals.yaml")
        new = ats_search.harvest(["https://boards.greenhouse.io/acme-robotics/jobs/1",
                                 "https://job-boards.greenhouse.io/newco/jobs/9",
                                 "https://jobs.lever.co/other/abc", "https://jobs.ashbyhq.com/initech-ai/x"], pc)
        self.assertEqual(new, {"greenhouse": ["newco"], "lever": ["other"]})

    def test_title_drops_whole_words_and_soft(self):
        td = shared_filter.title_dropped
        self.assertFalse(td("Staff Engineer, Internal Tools", ["Intern"]))
        self.assertTrue(td("Software Engineering Intern", ["Intern"]))
        self.assertFalse(td("Salesforce Engineer", ["Sales"]))
        self.assertTrue(td("Marketing Manager", [], ["Marketing"]))
        self.assertFalse(td("Software Engineer Sr. Manager, Marketing Technology", [], ["Marketing"]))
        self.assertFalse(td("Lead Solution Architect, Marketing Communications", ["Marketing"], ["marketing"]))
        self.assertTrue(td("VP, Engineering", ["VP"], ["Marketing"]))
        s = lib.load_yaml(self.vault, "profile/searches.yaml")
        s["tracks"]["em"]["titles_drop_soft"] = ["Marketing"]
        s["tracks"]["em"]["titles_keep"].append("Manager")
        self.assertEqual(shared_filter.check(lib.posting("x", "u", "c", "Marketing Manager", "t"), s), "title:in_drop")
        self.assertIsNone(shared_filter.check(lib.posting("x", "u", "c", "Engineering Manager, Marketing", "t"), s))

    def test_title_match_levels_and_roles(self):
        s = lib.load_yaml(self.vault, "profile/searches.yaml")
        chk = lambda t: shared_filter.check(lib.posting("x", "u", "c", t, "t"), s)
        self.assertEqual(chk("Senior Backend Engineer"), "title:not_in_keep")  # off until the profile sets title_match
        s["tracks"]["ic"]["title_match"] = {"levels": ["Senior", "Sr", "Staff"], "roles": ["Software Engineer", "Back End Engineer",
                                            "Full Stack Engineer", "Product Engineer"], "bare": True, "exclude": ["Embedded", "Test"],
                                            "search": ["Senior Backend Engineer"]}
        for t in ["Senior Backend Engineer", "Sr. Software Engineer", "Senior Back-End Engineer", "Senior Full-Stack Engineer",
                  "Fullstack Engineer, Senior", "Senior Product Engineer", "Staff Engineer, Payments", "Sr Engineer"]:
            self.assertIsNone(chk(t), t)
        for t in ["Senior Data Engineer", "Software Engineer II", "Senior Embedded Software Engineer", "Sr. Software Engineer in Test",
                  "Senior Manager, Software Engineering"]:
            self.assertEqual(chk(t), "title:not_in_keep", t)
        self.assertEqual(chk("Sales Senior Software Engineer"), "title:in_drop")  # drops still win
        self.assertIsNone(chk("Staff Engineer"))  # a titles_keep phrase is never stopped by exclude
        self.assertIn("Senior Backend Engineer", {q["query"].split('"')[1] for q in ats_search.translate(s)})

    def test_lever_text_keeps_lists(self):
        from portals import ats_feeds
        j = {"descriptionPlain": "Intro.", "additionalPlain": "Benefits.",
             "lists": [{"text": "Requirements", "content": "<li>8 years of Go</li><li>AWS</li>"}, {"text": "Empty", "content": ""}]}
        self.assertEqual(ats_feeds.lever_text(j), "Intro.\n\nRequirements\n8 years of Go\nAWS\n\nBenefits.")
        self.assertEqual(ats_feeds.lever_text({"lists": [{"text": "What you do", "content": "<li>Lead</li>"}]}), "What you do\nLead")

    def test_board_names(self):
        import boards
        d = self.tmp / "b"
        d.mkdir()
        (d / "ashby.txt").write_text("# x\nacme-ai\tAcme AI, Inc.\nplain-co\n")
        with mock.patch.object(boards, "DIR", d):
            boards._NAMES.clear()
            self.assertEqual(boards.directory("ashby"), ["acme-ai", "plain-co"])
            self.assertEqual(boards.name("ashby", "Acme-AI"), "Acme AI, Inc.")
            self.assertEqual(boards.name("ashby", "plain-co"), "Plain Co")
            self.assertEqual(boards.name("ashby", "scale%20army"), "Scale Army")
            self.assertEqual(boards.name("ashby", "the%20zebra"), "The Zebra")
            self.assertEqual(boards.name("ashby", "acme%26co"), "Acme&co")
        boards._NAMES.clear()

    def test_collapse_same_job_and_reposts(self):
        import employer
        body = "Lead a team building payments software. " * 5 + "Go AWS Postgres Kafka hiring mentoring roadmap"
        P = lambda n, c, t, text: {"source": "ashby", "url": f"https://x/{n}", "company": c, "title": t, "text": text}
        rows = [P(1, "Doit", "Engineering Manager - Travel App", body), P(2, "Doit", "Engineering Manager - Email App", body + " email"),
                P(3, "Doit", "Staff Engineer", "Write compilers in Rust for embedded targets, very different work entirely."),
                P(4, "Vultr", "Principal Engineer Networking", "Design cloud networking BGP EVPN at scale for our platform teams."),
                P(5, "Jobgether", "Principal Engineer Networking", "This position is listed on behalf of a partner company. Design cloud networking BGP EVPN at scale for our platform teams."),
                P(6, "Jobgether", "Engineering Manager", "This position is listed on behalf of a partner company. Something unrelated entirely here.")]
        kept, st = employer.collapse(rows, [])
        self.assertEqual(st, {"collapsed": 1, "reposts": 1, "relists": 0})
        self.assertEqual([k["url"][-1] for k in kept], ["1", "3", "4", "6"])
        self.assertIn("Also posted as:\n- Engineering Manager - Email App: https://x/2", kept[0]["text"])
        self.assertTrue(employer.is_recruiter("Jobgether"))
        self.assertTrue(employer.is_recruiter("Acme Talent", "Pragmatike is recruiting on behalf of a fast-growing company"))
        self.assertFalse(employer.is_recruiter("Vultr", rows[3]["text"]))
        # the vault already holds the same job under another title; the same URL is not a duplicate
        kept, st = employer.collapse([rows[1]], [rows[0]])
        self.assertEqual((kept, st["collapsed"]), ([], 1))
        kept, st = employer.collapse([rows[0]], [rows[0]])
        self.assertEqual(len(kept), 1)
        # a relist: same company, title, place and pay under a new link, lightly reworded
        old = {**rows[0], "location": "Remote US", "salary": "$225K - $300K", "company": "true-talent%20partners"}
        new = {**old, "url": "https://x/9", "company": "True Talent Partners", "text": body + " reworded lightly with new words"}
        kept, st = employer.collapse([new], [old])
        self.assertEqual((kept, st["relists"]), ([], 1))
        for k, v in (("location", "Dublin, Ireland"), ("salary", ""), ("title", "Engineering Manager - Other")):
            kept, st = employer.collapse([{**new, k: v}], [old])
            self.assertEqual(len(kept), 1, k)

    # --- sweep, boards, enforced site search, Hacker News -------------------------------------------
    def boards_dir(self, gh=(), ashby=(), lever=()):
        d = self.tmp / "boards"
        d.mkdir()
        for name, lst in (("greenhouse", gh), ("ashby", ashby), ("lever", lever)):
            (d / f"{name}.txt").write_text("# test\n" + "".join(b + "\n" for b in lst))
        return d

    def test_sweep_filters_and_prefilters(self):
        import boards
        from portals import sweep
        d = self.boards_dir(gh=["acme-robotics", "sweepco", "deadco", "umbrellacorp"])
        today = "2026-12-20T10:00:00Z"
        lists = {"sweepco": [
            {"id": 1, "title": "Staff Engineer", "location": {"name": "Remote, United States"}, "first_published": today,
             "absolute_url": "https://job-boards.greenhouse.io/sweepco/jobs/1", "company_name": "SweepCo"},
            {"id": 2, "title": "Staff Engineer", "location": {"name": "London"}, "first_published": today,
             "absolute_url": "https://job-boards.greenhouse.io/sweepco/jobs/2", "company_name": "SweepCo"},
            {"id": 3, "title": "Staff Engineer, Kotlin", "location": {"name": "Remote"}, "first_published": today,
             "absolute_url": "https://job-boards.greenhouse.io/sweepco/jobs/3", "company_name": "SweepCo"},
            {"id": 4, "title": "Staff Engineer (Kotlin or Go)", "location": {"name": "Remote"}, "first_published": today,
             "absolute_url": "https://job-boards.greenhouse.io/sweepco/jobs/4", "company_name": "SweepCo"},
            {"id": 5, "title": "Office Manager", "location": {"name": "Remote"}, "first_published": today,
             "absolute_url": "https://job-boards.greenhouse.io/sweepco/jobs/5", "company_name": "SweepCo"}]}
        calls = []
        def fake(url, headers=None, body=None, timeout=30):
            calls.append(url)
            if "/deadco/" in url:
                raise lib.FetchError(f"HTTP 404 from {url}")
            if url.endswith("/sweepco/jobs"):
                return {"jobs": lists["sweepco"]}
            if "/sweepco/jobs/1?" in url:
                return {"content": "Build. $180,000 - $240,000", "pay_input_ranges": []}
            if "/sweepco/jobs/4?" in url:
                return {"content": "Build things.", "pay_input_ranges": []}
            raise AssertionError(url)
        ctx = {"vault": str(self.vault), "portals_cfg": lib.load_yaml(self.vault, "profile/portals.yaml"),
               "today": __import__("datetime").date(2026, 12, 21)}
        s = lib.load_yaml(self.vault, "profile/searches.yaml")
        with mock.patch.object(boards, "DIR", d), mock.patch.object(lib, "fetch_json", fake):
            res = list(sweep.run("sweep", s, {"ats": ["greenhouse"]}, ctx))
        (q, kept, pages, stop, err), = res
        self.assertEqual((q, stop, err), ("sweep:greenhouse", "no_more_pages", None))
        self.assertEqual(sorted(p["url"][-1] for p in kept), ["1", "4"])
        self.assertFalse(any("acme-robotics" in c or "umbrellacorp" in c for c in calls))  # watched and excluded
        st = ctx["sweep_stats"]["greenhouse"]
        self.assertEqual((st["boards"], st["ok"], st["dead"]), (2, 1, 1))
        self.assertEqual(st["dropped"], {"title:not_in_keep": 1, "prefilter:gate:non_us": 1, "prefilter:excl:core": 1})
        one = next(p for p in kept if p["url"].endswith("1"))
        self.assertEqual((one["pay_max"], one["text"]), (240000, "Build. $180,000 - $240,000"))
        four = next(p for p in kept if p["url"].endswith("4"))
        self.assertIn("pay:unknown", four["prefilter_flags"])  # no band: kept, never dropped
        self.assertNotIn("gh_id", one)

    def test_sweep_mostly_blocked_is_reported(self):
        import boards
        from portals import sweep
        d = self.boards_dir(lever=["a", "b", "c"])
        def boom(*a, **k):
            raise lib.Blocked("HTTP 403")
        ctx = {"vault": str(self.vault), "portals_cfg": lib.load_yaml(self.vault, "profile/portals.yaml")}
        with mock.patch.object(boards, "DIR", d), mock.patch.object(lib, "fetch_json", boom):
            (_, kept, _, stop, err), = list(sweep.run("sweep", {}, {"ats": ["lever"]}, ctx))
        self.assertEqual((kept, stop), ([], "blocked"))
        self.assertIn("3 of 3 boards failed", err)

    def test_boards_add_dedups_and_excludes(self):
        import boards
        d = self.boards_dir(gh=["known"])
        pc = lib.load_yaml(self.vault, "profile/portals.yaml")
        with mock.patch.object(boards, "DIR", d):
            found = boards.from_urls(["https://job-boards.greenhouse.io/known/jobs/1", "https://boards.greenhouse.io/NewCo/jobs/2",
                                      "https://job-boards.greenhouse.io/umbrella-corp/jobs/3", "https://jobs.lever.co/globex-labs/x",
                                      "https://jobs.ashbyhq.com/embed", "https://jobs.ashbyhq.com/fresh/abc"])
            new = boards.add(self.vault, pc, found, "test")
            again = boards.add(self.vault, pc, found, "test")
            sl = boards.sweep_list(self.vault, pc, "greenhouse")
        self.assertEqual(new, {"greenhouse": ["newco"], "ashby": ["fresh"]})
        self.assertEqual(again, {})
        self.assertEqual(sl, ["known", "newco"])
        lines = (self.vault / "postings/boards.jsonl").read_text().splitlines()
        self.assertEqual(len(lines), 2)

    def test_ats_search_harvest_needs_every_query(self):
        d = self.boards_dir()
        qs = [q["id"] for q in ats_search.translate(lib.load_yaml(self.vault, "profile/searches.yaml"))]
        res = {q: [] for q in qs[1:]}
        res[qs[1]] = ["https://jobs.ashbyhq.com/brandnew/1"]
        f = self.tmp / "res.json"
        f.write_text(json.dumps(res))
        cli = [sys.executable, str(SKILL / "scripts" / "ats_search.py"), "harvest", "--vault", str(self.vault),
               "--results", str(f), "--add"]
        r = subprocess.run(cli, capture_output=True, text=True, env={**os.environ, "JOBHUNT_BOARDS_DIR": str(d)})
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("MISSING 1 queries", r.stderr)
        runs = [json.loads(l) for f in (self.vault / "postings/runs").glob("*.jsonl") for l in f.read_text().splitlines()]
        self.assertEqual(len(runs), len(qs))
        self.assertEqual([x["query"] for x in runs if x["stop_reason"] == "error"], [qs[0]])
        self.assertIn('"board": "brandnew"', (self.vault / "postings/boards.jsonl").read_text())
        res[qs[0]] = []
        f.write_text(json.dumps(res))
        r = subprocess.run(cli, capture_output=True, text=True, env={**os.environ, "JOBHUNT_BOARDS_DIR": str(d)})
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_hn_hiring_finds_boards(self):
        import boards, hn_hiring
        d = self.boards_dir(gh=["known"])
        def fake(url, headers=None, body=None, timeout=30):
            if "search_by_date" in url:
                return {"hits": [{"title": "Ask HN: Who wants to be hired? (December 2026)", "objectID": "1"},
                                 {"title": "Ask HN: Who is hiring? (December 2026)", "objectID": "2"}]}
            self.assertTrue(url.endswith("/items/2"))
            return {"children": [{"text": "Co | Remote | <a href=\"https:&#x2F;&#x2F;jobs.ashbyhq.com&#x2F;hnco\">jobs</a>"},
                                 {"text": "Known | https://job-boards.greenhouse.io/known/jobs/5."}]}
        argv = ["hn_hiring.py", "--vault", str(self.vault), "--add"]
        with mock.patch.object(boards, "DIR", d), mock.patch.object(lib, "fetch_json", fake), mock.patch.object(sys, "argv", argv):
            hn_hiring.main()
        self.assertIn('"board": "hnco", "source": "hn"', (self.vault / "postings/boards.jsonl").read_text())
        self.assertNotIn("known", (self.vault / "postings/boards.jsonl").read_text())


if __name__ == "__main__":
    unittest.main()
