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
        self.assertEqual(len(runs), 3)
        self.assertTrue(all(x["stop_reason"] == "no_more_pages" for x in runs))
        drops = {k for x in runs for k in x["dropped"]}
        self.assertEqual(drops, {"title:not_in_keep", "age:too_old", "pay:band_short", "missing:url"})
        self.assertFalse((self.vault / "postings/inbox").exists())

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
        self.assertTrue(any("site:job-boards.greenhouse.io" in q["query"] for q in qs))
        pc = lib.load_yaml(self.vault, "profile/portals.yaml")
        new = ats_search.harvest(["https://boards.greenhouse.io/acme-robotics/jobs/1",
                                 "https://job-boards.greenhouse.io/newco/jobs/9",
                                 "https://jobs.lever.co/other/abc", "https://jobs.ashbyhq.com/initech-ai/x"], pc)
        self.assertEqual(new, {"greenhouse": ["newco"], "lever": ["other"]})


if __name__ == "__main__":
    unittest.main()
