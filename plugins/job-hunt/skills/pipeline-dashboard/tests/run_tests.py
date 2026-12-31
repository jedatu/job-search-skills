#!/usr/bin/env python3
"""Offline tests against examples/vault. Run: python3 -I tests/run_tests.py (from the skill folder)."""
import json, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
VAULT_SRC = SKILL.parents[3] / "examples" / "vault"
sys.path.insert(0, str(SKILL.parent / "ingest-postings" / "scripts"))
import ledger  # noqa: E402

NOTE = """---
key: {key}
source: "greenhouse"
url: "https://boards.example.com/x/{key}"
company: "Initech Systems"
title: "Staff Engineer"
location: "Remote"
salary: ""
found: 2026-12-10
status: shortlisted
score: 82
reasons: []
stretch: false
technologies: ["Python", "Rust", "k8s", "Terraform", "Elixir"]
tech_preferred: ["Terraform"]
tech_core: ["k8s"]
certifications: ["CKA"]
criteria_v: 1
---
Text.
"""


def line(key, score, decision, reasons):
    return {"key": key, "url": f"https://boards.example.com/x/{key}", "company": "Initech Systems", "title": "Staff Engineer",
            "source": "greenhouse", "found": "2026-12-10", "score": score, "reasons": reasons, "decision": decision,
            "outcome": None, "criteria_v": 1}


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = self.tmp / "vault"
        shutil.copytree(VAULT_SRC, self.vault)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def build(self, today="2026-12-16"):
        out = self.tmp / "out" / "d.html"
        js = self.tmp / "d.json"
        r = subprocess.run([sys.executable, str(SKILL / "scripts/pipeline_dashboard.py"), "build", "--vault", str(self.vault),
                            "--out", str(out), "--json", str(js), "--today", today], capture_output=True, text=True)
        return r, out, js

    def test_sample_vault_unchanged(self):
        r, out, js = self.build()
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(js.read_text())
        self.assertEqual(d["counts"]["applications"], 4)
        self.assertEqual(d["run_health"]["last_run"], None)
        self.assertEqual(d["funnel"][0]["n"], 0)
        html = out.read_text()
        self.assertIn("<!DOCTYPE html>", html)
        self.assertNotIn("__DATA__", html)
        for tab in ("today", "leads", "filtered", "applications", "insights"):
            self.assertIn(f'id="panel-{tab}"', html)
        import re
        nav = html.split('id="tabs">')[1].split("</nav>")[0]
        self.assertEqual(re.findall(r'data-tab="(\w+)"', nav),
                         ["today", "leads", "applications", "companies", "filtered", "insights"])
        self.assertIn("el('th',null,'Status'))),tb)", html)  # Applied by week tables carry a Status column
        for k in ("score", "company", "title", "posting_age", "location", "salary", "why"):  # every Leads column sorts
            self.assertIn(f'data-k="{k}"', html.split('id="leads"')[1].split("</thead>")[0])

    def test_missing_profile_fails(self):
        shutil.rmtree(self.vault / "profile")
        r, _, _ = self.build()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("missing vault folder", r.stderr)

    def test_counts(self):
        a = self.vault / "applications" / "2026-12" / "acme-robotics-staff-engineer" / "application.md"
        a.write_text(a.read_text().replace("applied: \n", "applied: 2026-12-16\n").replace("status: ready", "status: applied"))
        pn = self.vault / "applications" / "2026-12" / "northwind-freight-staff-engineer" / "posting.md"
        pn.write_text(pn.read_text().replace("title: Staff Engineer\n", "title: Staff Engineer\nfound: 2026-12-10\nurl: \"https://boards.example.com/northwind/1\"\n", 1))
        screen = self.vault / "applications" / "2026-12" / "globex-labs-platform-lead" / "application.md"
        screen.write_text(screen.read_text().replace("status: applied", "status: screening").replace("next_step_date:", "next_step_date: 2026-12-15"))
        (self.vault / "postings" / "shortlist").mkdir(parents=True)
        (self.vault / "postings" / "shortlist" / "a.md").write_text(NOTE.format(key="k1").replace(
            "reasons: []", 'reasons: ["align:track", "skills:missing:rust", "override:core:kubernetes"]'))
        ledger.append_lines(self.vault, "2026-12", [line("k1", 82, "picked", ["skills:missing:rust", "skills:missing:go"]),
                                                    line("k2", 62, "passed", ["loc:relocation"]), line("k3", 30, None, ["gate:non_us"])])
        run = {"run_id": "r1", "ts": "2026-12-16T01:00:00+00:00", "portal": "greenhouse", "query": "board:x", "results": 5, "kept": 1,
               "stop_reason": "blocked", "dropped": {}}
        (self.vault / "postings" / "runs").mkdir(parents=True)
        (self.vault / "postings" / "runs" / "2026-12.jsonl").write_text(json.dumps(run) + "\n")
        r, out, js = self.build()
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(js.read_text())
        self.assertEqual(d["today"]["sent_today"], 1)
        self.assertEqual(d["today"]["sent_week"], 1)
        self.assertEqual(d["funnel"][0]["n"], 3)
        self.assertEqual(d["funnel"][1]["n"], 1)
        self.assertEqual(d["funnel"][2]["n"], sum(1 for x in d["applications"] if x["applied"]))
        ages = {t["folder"]: t["posting_age"] for t in d["todos"]}
        self.assertEqual(ages["2026-12/northwind-freight-staff-engineer"], 6)  # found 2026-12-10, built 2026-12-16
        urls = {t["folder"]: t["url"] for t in d["todos"]}
        self.assertEqual(urls["2026-12/northwind-freight-staff-engineer"], "https://boards.example.com/northwind/1")
        known = [t["posting_age"] for t in d["todos"] if t["posting_age"] is not None]
        self.assertEqual(known, sorted(known))  # youngest posting first
        self.assertIsNone(d["todos"][-1]["posting_age"]) if any(t["posting_age"] is None for t in d["todos"]) else None
        kinds = {t["kind"] for t in d["todos"]}
        self.assertIn("due", kinds)
        self.assertIn("prep", kinds)
        gaps = {x["name"]: x for x in d["requirements"]["gaps"]}  # from the live notes, the same pool as the technologies box
        self.assertEqual(set(gaps), {"Rust", "Kubernetes"})
        self.assertEqual(gaps["Kubernetes"]["core_excluded"], 1)
        tech = {x["name"]: x for x in d["requirements"]["technologies"]}
        self.assertEqual(tech["Kubernetes"]["core"], 1)  # k8s folds into its skills.yaml name
        self.assertEqual(tech["Terraform"]["preferred"], 1)
        self.assertEqual((tech["Python"]["level"], tech["Rust"]["level"], tech["Elixir"]["level"]), ("strong", "none", "unrated"))
        self.assertEqual({x["name"] for x in d["requirements"]["certifications"]}, {"CKA"})
        band = {b["band"]: b for b in d["bands"]}
        self.assertEqual(band["75-100"]["picked"], 1)
        self.assertEqual(band["60-74"]["pick_rate"], 0)
        self.assertEqual(d["run_health"]["problems"][0]["stop_reason"], "blocked")
        self.assertEqual([(l["key"], l["score"]) for l in d["leads"]], [])  # k1 is picked, so not a lead

    def test_leads(self):
        (self.vault / "postings" / "shortlist").mkdir(parents=True)
        for k, sc in (("k1", 70), ("k2", 88), ("k3", 90)):
            n = NOTE.format(key=k).replace("score: 82", f"score: {sc}")
            if k == "k2":
                n = n.replace("found: 2026-12-10\n", "found: 2026-12-10\nposted: 2026-11-16\n")
            (self.vault / "postings" / "shortlist" / f"{k}.md").write_text(n)
        ledger.append_lines(self.vault, "2026-12", [line("k1", 70, None, []), line("k2", 88, None, []), line("k3", 90, "passed", [])])
        r, out, js = self.build()
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(js.read_text())
        self.assertEqual([(l["key"], l["score"]) for l in d["leads"]], [("k2", 88), ("k1", 70)])
        ages = {l["key"]: (l["posting_age"], l["age_found"]) for l in d["leads"]}
        self.assertEqual(ages["k2"], (30, False))  # posted 2026-11-16, built 2026-12-16
        self.assertEqual(ages["k1"], (6, True))  # no posted date: counts from found 2026-12-10

    def test_filtered_tab_and_summary(self):
        (self.vault / "postings" / "inbox").mkdir(parents=True)
        (self.vault / "postings" / "shortlist").mkdir(parents=True)
        ex = NOTE.format(key="e1").replace("status: shortlisted", "status: new").replace("score: 82", "score: 77").replace(
            "reasons: []", 'reasons: ["excl:pay"]').replace("criteria_v: 1", 'criteria_v: 1\nsummary: "Remote US. FIT: a. GAP: pay."')
        (self.vault / "postings" / "inbox" / "e1.md").write_text(ex)
        (self.vault / "postings" / "shortlist" / "k1.md").write_text(NOTE.format(key="k1").replace("criteria_v: 1", 'criteria_v: 1\nsummary: "Remote US. FIT: b."'))
        g = NOTE.format(key="g1").replace("status: shortlisted", "status: new").replace("score: 82", "score:").replace("reasons: []", 'reasons: ["gate:non_us"]')
        (self.vault / "postings" / "inbox" / "g1.md").write_text(g)
        ledger.append_lines(self.vault, "2026-12", [line("e1", 77, None, ["excl:pay"]), line("k1", 82, None, []), line("g1", None, None, ["gate:non_us"]), line("p1", 55, "passed", ["loc:relocation"]), line("c1", 60, "passed", [])])
        ledger.update_line(self.vault, "c1", {"outcome": "closed"})
        r, out, js = self.build()
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(js.read_text())
        self.assertEqual([(x["key"], x["stage"], x["score"]) for x in d["filtered"]], [("e1", "Ruled out", 77), ("c1", "Closed", 60), ("p1", "Passed", 55), ("g1", "Gated", None)])
        self.assertEqual(d["filtered"][0]["summary"], "Remote US. FIT: a. GAP: pay.")
        self.assertEqual(d["counts"]["filtered_stages"], {"Ruled out": 1, "Closed": 1, "Passed": 1, "Gated": 1})
        self.assertEqual([(x["key"], x["summary"]) for x in d["leads"]], [("k1", "Remote US. FIT: b.")])

    def test_every_posting_on_a_tab(self):
        (self.vault / "postings" / "inbox").mkdir(parents=True)
        (self.vault / "postings" / "shortlist").mkdir(parents=True)
        low = NOTE.format(key="l1").replace("status: shortlisted", "status: new").replace("score: 82", "score: 45")
        (self.vault / "postings" / "inbox" / "l1.md").write_text(low)
        un = NOTE.format(key="u1").replace("status: shortlisted", "status: new").replace("score: 82", "score:")
        (self.vault / "postings" / "inbox" / "u1.md").write_text(un)
        (self.vault / "postings" / "shortlist" / "k1.md").write_text(NOTE.format(key="k1"))
        ledger.append_lines(self.vault, "2026-12", [line("l1", 45, None, ["align:track"]), line("u1", None, None, []), line("k1", 82, None, []),
                                                    line("o1", 30, None, []), line("x1", 70, "picked", [])])
        r, out, js = self.build()
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(js.read_text())
        stages = {x["key"]: (x["stage"], x["score"]) for x in d["filtered"]}
        self.assertEqual(stages["l1"], ("Low score", 45))
        self.assertEqual(stages["u1"], ("Not scored", None))
        self.assertEqual(stages["o1"], ("Low score", 30))  # a ledger line whose note is gone still shows
        self.assertEqual(stages["x1"], ("Picked", 70))  # picked with no packet on file
        self.assertNotIn("k1", stages)
        shown = {x["key"] for x in d["leads"]} | set(stages) | {a["key"] for a in d["applications"] if a["key"]}
        every = {r["key"] for _, _, r in ledger.read_ledger(self.vault)}
        self.assertEqual(every - shown, set())  # nothing is on no tab
        self.assertEqual(sum(p["n"] for p in d["placement"]), d["postings_total"])
        self.assertIn({"where": "Filtered: Low score", "n": 2}, d["placement"])
        band = {b["band"]: b for b in d["bands"]}["40-59"]
        self.assertGreaterEqual(band["undecided"], 1)
        html = out.read_text()
        self.assertIn("'Low score'].includes(x.stage)", html)  # Low score rows get Reconsider

    def test_page_script_parses(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        r, out, js = self.build()
        self.assertEqual(r.returncode, 0, r.stderr)
        scripts = re.findall(r"<script>(.*?)</script>", out.read_text(), re.S)
        self.assertTrue(scripts)
        f = self.tmp / "page.js"
        f.write_text("\n".join(scripts))
        c = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
        self.assertEqual(c.returncode, 0, c.stderr)

    def test_reason_labels_name_pay_but_never_floor(self):
        r, out, js = self.build()
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(js.read_text())
        crit = (self.vault / "profile" / "criteria.yaml").read_text()
        self.assertEqual(d["labels"]["cap"], 59)
        self.assertTrue(d["labels"]["target"].startswith("$") and d["labels"]["threshold"].startswith("$"))
        self.assertNotIn("walk", json.dumps(d["labels"]))
        m = re.search(r"walk_away:\s*(\d+)", crit)
        if m:
            w = int(m.group(1))
            self.assertNotIn(f"${w / 1000:g}k", json.dumps(d["labels"]))

    def test_weeks_run_sunday_to_saturday(self):
        for name, day in (("acme-robotics-staff-engineer", "2026-12-06"), ("northwind-freight-staff-engineer", "2026-12-12"),
                          ("acme-robotics-engineering-manager", "2026-12-13")):
            a = self.vault / "applications" / "2026-12" / name / "application.md"
            t = a.read_text()
            t = re.sub(r"^applied:.*$", f"applied: {day}", t, flags=re.M)
            a.write_text(t)
        shutil.rmtree(self.vault / "applications" / "2026-12" / "globex-labs-platform-lead")
        r, _, js = self.build("2026-12-20")
        self.assertEqual(r.returncode, 0, r.stderr)
        w = json.loads(js.read_text())["weeks"]
        self.assertEqual([(x["start"], x["end"], x["count"]) for x in w],
                         [("2026-12-20", "2026-12-26", 0), ("2026-12-13", "2026-12-19", 1), ("2026-12-06", "2026-12-12", 2)])
        self.assertTrue(all("url" in x for wk in w for x in wk["apps"]))

    def test_data_is_escaped(self):
        a = self.vault / "applications" / "2026-12" / "acme-robotics-staff-engineer" / "application.md"
        a.write_text(a.read_text().replace("role: Staff Engineer", 'role: "</script><b>x"'))
        r, out, _ = self.build()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(out.read_text().count("</script>"), 2)  # data block and code block only

    def test_no_writes_to_vault(self):
        before = sorted(str(p.relative_to(self.vault)) for p in self.vault.rglob("*"))
        self.build()
        self.assertEqual(before, sorted(str(p.relative_to(self.vault)) for p in self.vault.rglob("*")))

    def app(self, repo="https://github.example.com/someone/job-search-skills"):
        out = self.tmp / "app" / "index.html"
        r = subprocess.run([sys.executable, str(SKILL / "scripts/pipeline_dashboard.py"), "app", "--out", str(out),
                            "--skills-repo", repo], capture_output=True, text=True)
        return r, out

    def test_app_page_has_no_data(self):
        r, out = self.app()
        self.assertEqual(r.returncode, 0, r.stderr)
        h = out.read_text()
        self.assertIn('<script id="data" type="application/json">null</script>', h)
        self.assertIn('"permissions": ["full-access"]', h)
        self.assertIn("<title>Job search app</title>", h)
        self.assertIn("https://github.example.com/someone/job-search-skills", h)
        for marker in ("__DATA__", "__SKILLS_REPO__", "<!--APP_"):
            self.assertNotIn(marker, h)
        self.assertNotEqual(self.app("not a url; rm -rf /")[0].returncode, 0)

    def test_prepped_clears_prep_todo(self):
        f = next(p for p in self.vault.glob("applications/*/*/application.md") if not (p.parent / "talking-points.md").exists())
        t = f.read_text()
        t = re.sub(r"^status: .*$", "status: interviewing", t, count=1, flags=re.M)
        t = re.sub(r"^status_date: .*$", "status_date: 2026-12-10", t, count=1, flags=re.M)
        f.write_text(t.rstrip("\n") + "\n- 2026-12-10 interviewing\n")
        kinds = lambda: [x["kind"] for x in json.loads(self.build()[2].read_text())["todos"] if f.parent.name in x["folder"]]
        self.assertIn("prep", kinds())
        f.write_text(f.read_text() + "- 2026-12-09 interview done\n")  # before the status began: does not count
        self.assertIn("prep", kinds())
        f.write_text(f.read_text() + "- 2026-12-11 interview done\n")
        self.assertNotIn("prep", kinds())

    def test_nothing_next_clears_set_next_step(self):
        f = next(iter(sorted(self.vault.glob("applications/*/*/application.md"))))
        t = f.read_text()
        t = re.sub(r"^status: .*$", "status: screening", t, count=1, flags=re.M)
        t = re.sub(r"^status_date: .*$", "status_date: 2026-12-10", t, count=1, flags=re.M)
        t = re.sub(r"^next_step:.*$", 'next_step: ""', t, count=1, flags=re.M)
        t = re.sub(r"^next_step_date:.*$", "next_step_date:", t, count=1, flags=re.M)
        f.write_text(t.rstrip("\n") + "\n- 2026-12-10 screening\n")
        kinds = lambda: [x["kind"] for x in json.loads(self.build()[2].read_text())["todos"] if f.parent.name in x["folder"]]
        self.assertIn("nonext", kinds())
        f.write_text(f.read_text() + "- 2026-12-12 done: recruiter screen, nothing next\n")
        self.assertNotIn("nonext", kinds())
        f.write_text(f.read_text() + "- 2026-12-14 interviewing\n")  # a later line brings the to-do back
        self.assertIn("nonext", kinds())
        h = (SKILL / "assets/dashboard.html").read_text()
        self.assertIn("'Nothing next'", h)
        self.assertIn("'Save next step'", h)

    def test_button_dates_taken_at_click(self):
        # A date baked into a button when the page is built goes stale if the app stays open past midnight.
        h = (SKILL / "assets/dashboard.html").read_text()
        self.assertIn("typeof spec==='function'?spec():spec", h)
        for line in h.splitlines():
            if "todayStr()" in line and "function todayStr" not in line and "function upd" not in line:
                self.assertRegex(line, r"\(\)=>|const go=", line[:120])
        a = (SKILL / "assets/app.js").read_text()
        self.assertIn("builtDay=localDate()", a)
        self.assertIn("addEventListener('visibilitychange',rollover)", a)

    def test_web_page_has_no_app_code(self):
        r, out, _ = self.build()
        h = out.read_text()
        for marker in ("claude-artifacts-manifest", "<!--APP_", "makeApp", "__DATA__"):
            self.assertNotIn(marker, h)

    def test_career_site_rules(self):
        sys.path.insert(0, str(SKILL / "scripts"))
        import pipeline_dashboard as pd
        cases = {
            "https://job-boards.greenhouse.io/acme/jobs/123": "https://job-boards.greenhouse.io/acme",
            "https://boards.greenhouse.io/embed/job_app?for=acme&token=1": "https://job-boards.greenhouse.io/acme",
            "https://jobs.ashbyhq.com/acme/7fb14fae-059f-4b56-8fa3-db274b891ca2": "https://jobs.ashbyhq.com/acme",
            "https://jobs.lever.co/acme/f05b60e7": "https://jobs.lever.co/acme",
            "https://acme.wd5.myworkdayjobs.com/en-US/AcmeCareers/job/Remote/Engineer_R1": "https://acme.wd5.myworkdayjobs.com/en-US/AcmeCareers",
            "https://jobs.acme.example/us/en/job/R1/Engineer": "https://jobs.acme.example/us/en",
            "https://acme.example/careers/a526201b-8e89-4d07-ad02-a1f3facab5a0": "https://acme.example/careers",
            "https://acme.jobs/remote/engineer/FDF4F04282A84251910B81170BD13CEB/job/": "https://acme.jobs",
            "https://acme.example/careers?gh_jid=123": "https://acme.example/careers",
            "https://www.linkedin.com/jobs/view/123": "",
            "https://recruiting.paylocity.com/Recruiting/Jobs/Details/1": "",
            "http://acme.example/careers": "",
            "": "",
        }
        for url, want in cases.items():
            self.assertEqual(pd.career_site(url), want, url)

    def test_companies_tab(self):
        apps = self.vault / "applications"
        def add(folder, company, status, applied, url):
            f = apps / "2026-12" / folder
            f.mkdir(parents=True, exist_ok=True)
            (f / "application.md").write_text(f"---\ncompany: {company}\nrole: Staff Engineer\nstatus: {status}\nstatus_date: 2026-12-10\napplied: {applied}\n---\n")
            (f / "posting.md").write_text(f"---\nurl: \"{url}\"\nfound: 2026-12-01\n---\nText.\n")
        add("initech-a", "Initech, Inc.", "applied", "2026-12-08", "https://jobs.ashbyhq.com/initech/1111aaaa")
        add("initech-b", "initech", "rejected", "", "https://jobs.ashbyhq.com/initech/2222bbbb")  # rejected counts without a date
        add("initech-c", "Initech Labs", "applied", "2026-12-09", "https://jobs.ashbyhq.com/initech/3333cccc")  # same board folds in
        add("initech-d", "Initech", "withdrawn", "", "https://jobs.ashbyhq.com/initech/4444dddd")  # never sent: not counted
        add("initech-e", "Initech", "ready", "", "https://jobs.ashbyhq.com/initech/5555eeee")  # not sent: not counted
        add("vandelay", "Vandelay", "applied", "2026-12-09", "https://www.linkedin.com/jobs/view/9")
        r, out, js = self.build()
        self.assertEqual(r.returncode, 0, r.stderr)
        co = json.loads(js.read_text())["companies"]
        top = co[0]
        self.assertEqual((top["company"], top["count"], top["career_site"], top["last_applied"]),
                         ("Initech", 3, "https://jobs.ashbyhq.com/initech", "2026-12-09"))
        self.assertEqual(top["aliases"], ["Initech Labs"])
        self.assertEqual([c["count"] for c in co], sorted([c["count"] for c in co], reverse=True))
        v = next(c for c in co if c["company"] == "Vandelay")
        self.assertEqual((v["career_site"], v["last_posting"]), ("", "https://www.linkedin.com/jobs/view/9"))
        self.assertIn('id="cq"', out.read_text())


if __name__ == "__main__":
    unittest.main()
