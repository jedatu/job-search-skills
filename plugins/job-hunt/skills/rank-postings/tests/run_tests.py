#!/usr/bin/env python3
"""Offline tests against examples/vault. Run: python3 -I tests/run_tests.py (from the skill folder)."""
import json, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "scripts"))
VAULT_SRC = SKILL.parents[3] / "examples" / "vault"
ING = SKILL.parent / "ingest-postings" / "scripts" / "ingest_postings.py"
import rank_postings as rp  # noqa: E402

P = lambda n, **k: {"source": "greenhouse", "url": f"https://boards.example.com/acme/jobs/{n}", "company": "Acme Robotics",
                    "title": "Staff Engineer", "text": "Build things.", "location": "Remote, US", **k}
DIMS = lambda v: {"technical": v, "experience": v, "alignment": v, "culture": v}


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = self.tmp / "vault"
        shutil.copytree(VAULT_SRC, self.vault)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def ingest(self, rows):
        f = self.tmp / "in.jsonl"
        f.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        r = subprocess.run([sys.executable, str(ING), "--vault", str(self.vault), "--input", str(f), "--today", "2026-12-15"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def run_rank(self, *args):
        return subprocess.run([sys.executable, str(SKILL / "scripts/rank_postings.py"), *args, "--vault", str(self.vault)],
                              capture_output=True, text=True)

    def queue(self):
        r = self.run_rank("queue")
        self.assertEqual(r.returncode, 0, r.stderr)
        return {j["title"] + "|" + j["location"]: j for j in map(json.loads, r.stdout.splitlines())}

    def apply(self, judgments, summary=True):
        if summary:  # most tests are not about the summary
            judgments = [{"summary": "Remote US. FIT: stack. GAP: none.", **j} if not j.get("gates") else j for j in judgments]
        f = self.tmp / "j.jsonl"
        f.write_text("\n".join(json.dumps(j) for j in judgments) + "\n")
        return self.run_rank("apply", "--input", str(f))

    def ledger(self, key):
        r = subprocess.run([sys.executable, str(SKILL.parent / "ingest-postings/scripts/ledger.py"), "lookup", "--vault",
                            str(self.vault), "--key", key], capture_output=True, text=True)
        return json.loads(r.stdout)

    def test_ungated_judgment_needs_a_reason(self):
        self.ingest([{"source": "greenhouse", "url": "https://boards.example.com/z/1", "company": "Zeta Co", "title": "Staff Engineer",
                      "location": "Remote - US", "text": "Build things."}])
        j = next(iter(self.queue().values()))
        r = self.apply([{"key": j["key"], "dims": DIMS(80), "reasons": []}])
        self.assertEqual(r.returncode, 2)
        self.assertIn("at least one code", r.stderr + r.stdout)
        self.assertEqual(self.ledger(j["key"])["criteria_v"], None)
        r = self.apply([{"key": j["key"], "gates": ["gate:out_of_scope"]}])
        self.assertEqual(r.returncode, 2)  # a gate the agent sets needs its reason in plain words
        self.assertIn("summary is required for a gate", r.stderr + r.stdout)
        r = self.apply([{"key": j["key"], "gates": ["gate:out_of_scope"], "summary": "Not software: mining engineering, needs a PE license."}])
        self.assertEqual(r.returncode, 0, r.stderr)
        note = next((self.vault / "postings" / "inbox").glob("*.md")).read_text()
        self.assertIn('summary: "Not software: mining engineering, needs a PE license."', note)
        self.assertEqual(self.ledger(j["key"])["score"], None)

    def test_summary_required_and_limited(self):
        self.ingest([P(1)])
        j = next(iter(self.queue().values()))
        r = self.apply([{"key": j["key"], "dims": DIMS(80), "reasons": ["align:track"]}], summary=False)
        self.assertEqual(r.returncode, 2)
        self.assertIn("summary is required", r.stderr)
        r = self.apply([{"key": j["key"], "dims": DIMS(80), "reasons": ["align:track"], "summary": " ".join(["word"] * 31)}])
        self.assertEqual(r.returncode, 2)
        self.assertIn("limit 30", r.stderr)
        r = self.apply([{"key": j["key"], "dims": DIMS(80), "reasons": ["align:track"], "summary": "Remote US. FIT: a, b. GAP: c."}])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('summary: "Remote US. FIT: a, b. GAP: c."', next((self.vault / "postings/shortlist").glob("*.md")).read_text())

    def set_overrides(self, text):
        crit = self.vault / "profile/criteria.yaml"
        crit.write_text(crit.read_text().replace("scoring_overrides: {}", "scoring_overrides: " + text))

    def test_pay_floor_excludes_and_scores(self):
        self.set_overrides("{pay: {floor: 130000}}")
        self.ingest([P(1, salary="$100K – $120K"), P(2, title="Principal Engineer", salary="$110K – $150K"),
                     P(3, title="Senior Engineer", salary="$140K – $160K")])
        q = self.queue()
        ks = {t.split("|")[0]: j["key"] for t, j in q.items()}
        self.apply([{"key": k, "dims": DIMS(80), "reasons": ["align:track"]} for k in ks.values()])
        low, mid, ok = (self.ledger(ks[t]) for t in ("Staff Engineer", "Principal Engineer", "Senior Engineer"))
        self.assertEqual(low["score"], 80)  # scored, never lowered
        self.assertIn("excl:pay", low["reasons"])
        self.assertNotIn("excl:pay", mid["reasons"])
        self.assertIn("pay:straddles_floor", mid["reasons"])
        self.assertNotIn("pay:straddles_floor", ok["reasons"])
        short = [p.read_text() for p in (self.vault / "postings/shortlist").glob("*.md")]
        self.assertEqual(len(short), 2)  # the excluded posting stays in the inbox
        inbox = next((self.vault / "postings/inbox").glob("*.md")).read_text()
        self.assertIn("score: 80", inbox)
        self.assertIn("status: new", inbox)

    def test_agent_exclusion_keeps_score_not_shortlisted(self):
        self.ingest([P(1)])
        j = next(iter(self.queue().values()))
        r = self.apply([{"key": j["key"], "dims": DIMS(90), "reasons": ["excl:stack", "align:track"]}])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.ledger(j["key"])["score"], 90)
        self.assertFalse(list((self.vault / "postings/shortlist").glob("*.md")))
        self.assertIn("excluded 1", r.stdout)
        self.assertEqual(self.apply([{"key": j["key"], "dims": DIMS(90), "reasons": ["excl:made_up"]}]).returncode, 2)

    def test_reinstate_excluded(self):
        self.ingest([P(1)])
        j = next(iter(self.queue().values()))
        self.apply([{"key": j["key"], "dims": DIMS(90), "reasons": ["excl:stack", "align:track"]}])
        r = self.run_rank("reinstate", "--keys", j["key"])
        self.assertEqual(r.returncode, 0, r.stderr)
        led = self.ledger(j["key"])
        self.assertIn("override:stack", led["reasons"])
        self.assertNotIn("excl:stack", led["reasons"])
        self.assertTrue(list((self.vault / "postings/shortlist").glob("*.md")))
        self.assertNotEqual(self.run_rank("reinstate", "--keys", j["key"]).returncode, 0)  # no longer Excluded

    def test_reinstate_low_score_stays_shortlisted(self):
        self.ingest([P(1)])
        j = next(iter(self.queue().values()))
        self.apply([{"key": j["key"], "dims": DIMS(40), "reasons": ["align:track"]}])
        self.assertFalse(list((self.vault / "postings/shortlist").glob("*.md")))
        r = self.run_rank("reinstate", "--keys", j["key"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("override:low_score", self.ledger(j["key"])["reasons"])
        short = list((self.vault / "postings/shortlist").glob("*.md"))
        self.assertEqual(len(short), 1)
        self.assertIn("status: shortlisted", short[0].read_text())
        # a later re-rank keeps the applicant's choice
        r = self.apply([{"key": j["key"], "dims": DIMS(40), "reasons": ["align:track"]}])
        self.assertEqual(r.returncode, 0, r.stderr)
        short = list((self.vault / "postings/shortlist").glob("*.md"))
        self.assertEqual(len(short), 1)
        self.assertIn("override:low_score", self.ledger(j["key"])["reasons"])
        self.assertNotEqual(self.run_rank("reinstate", "--keys", j["key"]).returncode, 0)  # already reinstated

    def test_reinstate_refuses_high_score(self):
        self.ingest([P(1)])
        j = next(iter(self.queue().values()))
        self.apply([{"key": j["key"], "dims": DIMS(90), "reasons": ["align:track"]}])
        self.assertNotEqual(self.run_rank("reinstate", "--keys", j["key"]).returncode, 0)

    def test_pass_undecided(self):
        self.ingest([P(1)])
        j = next(iter(self.queue().values()))
        self.apply([{"key": j["key"], "dims": DIMS(90), "reasons": ["align:track"]}])
        r = self.run_rank("pass", "--keys", j["key"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.ledger(j["key"])["decision"], "passed")
        notes = [p.read_text() for p in self.vault.glob("postings/*/*.md")]
        self.assertTrue(any("status: passed" in t for t in notes))
        self.assertNotEqual(self.run_rank("pass", "--keys", j["key"]).returncode, 0)  # already decided
        self.assertNotEqual(self.run_rank("pass", "--keys", "nosuchkey").returncode, 0)

    def test_pass_closed(self):
        self.ingest([P(1)])
        j = next(iter(self.queue().values()))
        self.apply([{"key": j["key"], "dims": DIMS(90), "reasons": ["align:track"]}])
        r = self.run_rank("pass", "--keys", j["key"], "--closed")
        self.assertEqual(r.returncode, 0, r.stderr)
        line = self.ledger(j["key"])
        self.assertEqual((line["decision"], line["outcome"]), ("passed", "closed"))

    def test_preferred_relocation_costs_less(self):
        self.set_overrides("{location: {relocation_preferred: -5, preferred_places: [OR, Orlando]}}")
        self.ingest([P(1, location="Portland, OR - Hybrid"), P(2, location="Orlando, FL - Hybrid"), P(3, location="Austin, TX - Hybrid"),
                     P(4, location="Moore, OK - Hybrid")])
        q = self.queue()
        self.apply([{"key": j["key"], "dims": DIMS(80), "reasons": ["align:track"]} for j in q.values()])
        got = {t.split("|")[1]: self.ledger(j["key"]) for t, j in q.items()}
        self.assertEqual(got["Portland, OR - Hybrid"]["score"], 75)
        self.assertIn("loc:relocation_preferred", got["Orlando, FL - Hybrid"]["reasons"])
        self.assertEqual(got["Austin, TX - Hybrid"]["score"], 65)
        self.assertEqual(got["Moore, OK - Hybrid"]["score"], 65)  # "OR" must not match inside other words or states

    def test_location_classes(self):
        c = rp.classify_location
        self.assertEqual(c("Remote - US")[:2], ("US", "remote"))
        self.assertEqual(c("Bangalore (EcoWorld)")[0], "other")
        self.assertEqual(c("Remote - London; Remote - UK")[0], "other")
        self.assertEqual(c("Denver, CO - Hybrid; Boston, MA - Remote")[:2], ("US", "remote"))
        self.assertEqual(c("Remote")[0], "unknown")
        self.assertEqual(c("Bellevue, WA, USA")[0], "US")
        self.assertEqual(c("Remote Canada")[0], "other")
        self.assertEqual(c("United States")[:2], ("US", "unknown"))
        self.assertEqual(c("USA")[:2], ("US", "unknown"))
        self.assertEqual(c("San Francisco, CA")[:2], ("US", "onsite"))
        self.assertEqual(c("")[:2], ("unknown", "unknown"))

    def test_band_parse(self):
        self.assertEqual(rp.parse_band("$246.5K – $395.6K • Multiple Ranges"), (246500, 395600))
        self.assertEqual(rp.parse_band("$150,000 - $190,000"), (150000, 190000))
        self.assertIsNone(rp.parse_band(""))

    def test_score_shortlist_and_ledger(self):
        self.ingest([P(1, salary="$190K – $230K")])
        q = self.queue()
        j = q["Staff Engineer|Remote, US"]
        r = self.apply([{"key": j["key"], "dims": DIMS(80), "reasons": ["align:track"], "stretch": False, "technologies": ["Python"]}])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(list((self.vault / "postings/shortlist").glob("*.md")))
        self.assertFalse(list((self.vault / "postings/inbox").glob("*.md")))
        led = self.ledger(j["key"])
        self.assertEqual(led["score"], 85)  # 80 + 5 pay bonus, band top 230K over target 200K
        self.assertEqual(led["criteria_v"], 1)
        self.assertIn("pay:above_target", led["reasons"])
        note = next((self.vault / "postings/shortlist").glob("*.md")).read_text()
        self.assertIn("score: 85", note)
        self.assertIn("status: shortlisted", note)
        self.assertIn('technologies: ["Python"]', note)
        self.assertEqual(self.queue(), {})

    def note(self):
        return next(iter(list((self.vault / "postings/shortlist").glob("*.md")) + list((self.vault / "postings/inbox").glob("*.md"))))

    def one(self, **j):
        self.ingest([P(1)])
        k = next(iter(self.queue().values()))["key"]
        r = self.apply([{"key": k, "dims": DIMS(80), "reasons": ["align:track"], **j}])
        return k, r

    def test_required_none_is_a_gap_preferred_is_not(self):
        k, r = self.one(technologies=["Go", "Rust", "Terraform", "Elixir"], preferred=["Terraform"])
        self.assertEqual(r.returncode, 0, r.stderr)
        led = self.ledger(k)
        self.assertIn("skills:missing:rust", led["reasons"])
        self.assertNotIn("skills:missing:terraform", led["reasons"])
        self.assertEqual(led["score"], 80)
        self.assertIn("Elixir", r.stdout)  # unrated, listed for the applicant
        self.assertIn('tech_preferred: ["Terraform"]', self.note().read_text())

    def test_core_language_at_some_caps_the_score(self):
        k, r = self.one(technologies=["TS", "Go"], core=["TS"])
        self.assertEqual(r.returncode, 0, r.stderr)
        led = self.ledger(k)
        self.assertEqual(led["score"], 59)
        self.assertIn("skills:core_some:typescript", led["reasons"])
        self.assertTrue(list((self.vault / "postings/inbox").glob("*.md")))

    def test_core_platform_at_some_or_core_at_none_is_excluded(self):
        for core, code in ((["k8s"], "excl:core:kubernetes"), (["Kotlin"], "excl:core:kotlin")):
            with self.subTest(core=core):
                self.setUp()
                k, r = self.one(technologies=core + ["Go"], core=core)
                led = self.ledger(k)
                self.assertIn(code, led["reasons"])
                self.assertEqual(led["score"], 80)
                self.assertTrue(list((self.vault / "postings/inbox").glob("*.md")))

    def test_core_strong_is_fine(self):
        k, r = self.one(technologies=["golang"], core=["golang"])
        self.assertEqual(self.ledger(k)["score"], 80)
        self.assertTrue(list((self.vault / "postings/shortlist").glob("*.md")))

    def test_agent_may_not_write_skill_gap_codes(self):
        k, r = self.one(reasons=["skills:missing:go"], technologies=["Go"])
        self.assertEqual(r.returncode, 2)
        self.assertIn("set by the script", r.stderr)

    def test_preferred_must_be_in_technologies(self):
        k, r = self.one(technologies=["Go"], preferred=["Rust"])
        self.assertEqual(r.returncode, 2)
        self.assertIn("not in technologies", r.stderr)

    def test_retag_replaces_gaps_and_keeps_score(self):
        k, r = self.one(technologies=["Rust"])
        self.assertIn("skills:missing:rust", self.ledger(k)["reasons"])
        f = self.tmp / "t.jsonl"
        f.write_text(json.dumps({"key": k, "technologies": ["Rust", "Python"], "preferred": ["Rust"], "core": ["Python"]}) + "\n")
        r = self.run_rank("retag", "--input", str(f))
        self.assertEqual(r.returncode, 0, r.stderr)
        led = self.ledger(k)
        self.assertNotIn("skills:missing:rust", led["reasons"])
        self.assertEqual(led["score"], 80)
        self.assertEqual(led["reasons"][0], "align:track")
        f.write_text(json.dumps({"key": k, "technologies": ["Kafka", "Python"], "core": ["Kafka"]}) + "\n")
        r = self.run_rank("retag", "--input", str(f))
        self.assertIn("excl:core:kafka", self.ledger(k)["reasons"])
        self.assertTrue(list((self.vault / "postings/inbox").glob("*.md")))
        self.assertIn("newly excluded 1", r.stdout)

    def test_retag_lowers_a_shortlisted_score_to_the_cap(self):
        k, r = self.one(technologies=["TypeScript"])
        f = self.tmp / "t.jsonl"
        f.write_text(json.dumps({"key": k, "technologies": ["TypeScript"], "core": ["TypeScript"]}) + "\n")
        r = self.run_rank("retag", "--input", str(f))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.ledger(k)["score"], 59)
        self.assertIn("status: new", self.note().read_text())

    def test_any_of_member_met_makes_the_others_preferred(self):
        k, r = self.one(technologies=["Kotlin", "Go", "Rust"], core=["Kotlin"], any_of=[["Kotlin", "Go"]])
        self.assertEqual(r.returncode, 0, r.stderr)
        led = self.ledger(k)
        self.assertNotIn("excl:core:kotlin", led["reasons"])
        self.assertNotIn("skills:missing:kotlin", led["reasons"])
        self.assertIn("skills:missing:rust", led["reasons"])  # not in a group: still a gap
        self.assertIn('"Kotlin"', re.search(r"^tech_preferred:.*$", self.note().read_text(), re.M).group(0))
        self.assertTrue(list((self.vault / "postings/shortlist").glob("*.md")))

    def test_any_of_with_no_member_met_changes_nothing(self):
        k, r = self.one(technologies=["Kotlin", "Rust"], any_of=[["Kotlin", "Rust"]])
        self.assertIn("skills:missing:kotlin", self.ledger(k)["reasons"])
        self.setUp()
        k, r = self.one(technologies=["Go"], any_of=[["Go", "Elm"]])
        self.assertEqual(r.returncode, 2)
        self.assertIn("not in technologies", r.stderr)

    def test_retag_any_of_lists_a_lifted_cap(self):
        k, r = self.one(technologies=["TypeScript", "Python"], core=["TypeScript"])
        self.assertEqual(self.ledger(k)["score"], 59)
        f = self.tmp / "t.jsonl"
        f.write_text(json.dumps({"key": k, "technologies": ["TypeScript", "Python"], "any_of": [["TypeScript", "Python"]],
                                 "core": ["TypeScript"]}) + "\n")
        r = self.run_rank("retag", "--input", str(f))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("core cap lifted", r.stdout)
        self.assertIn(k, r.stdout)

    def test_screen_rules_off_by_default(self):
        k, r = self.one(mgmt_years=8, mgmt_wording="managing", manages_managers="required", ai_shipped_required=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        led = self.ledger(k)
        self.assertEqual(led["score"], 80)
        self.assertFalse([c for c in led["reasons"] if c.startswith(("risk:", "excl:"))])

    SCREEN = ("{screen: {mgmt_years_max: 4, mgmt_years_risky: 3, managers_excluded: duties, ai_shipped_risky: true, "
              "risky_penalty: 8, leading_years: risky}}")

    def test_screen_rules(self):
        cases = [
            ({"mgmt_years": 5, "mgmt_wording": "managing"}, 80, "excl:mgmt_years", False),
            ({"mgmt_years": 5, "mgmt_wording": "leading"}, 72, "risk:mgmt_years", True),
            ({"mgmt_years": 4, "mgmt_wording": "managing"}, 72, "risk:mgmt_years", True),
            ({"mgmt_years": 3}, 72, "risk:mgmt_years", True),
            ({"mgmt_years": 2}, 80, None, True),
            ({"manages_managers": "duties"}, 80, "excl:manages_managers", False),
            ({"manages_managers": "either"}, 80, None, True),
            ({"ai_shipped_required": True}, 72, "risk:ai_shipped", True),
            ({"mgmt_years": 3, "ai_shipped_required": True}, 64, "risk:ai_shipped", True),
        ]
        for extra, score, code, short in cases:
            with self.subTest(extra=extra):
                self.setUp()
                self.set_overrides(self.SCREEN)
                k, r = self.one(**extra)
                self.assertEqual(r.returncode, 0, r.stderr)
                led = self.ledger(k)
                self.assertEqual(led["score"], score)
                if code:
                    self.assertIn(code, led["reasons"])
                else:
                    self.assertFalse([c for c in led["reasons"] if c.startswith(("risk:", "excl:"))])
                self.assertEqual(bool(list((self.vault / "postings/shortlist").glob("*.md"))), short)

    def test_duties_ok_when_few_years_stated(self):
        for extra, excluded in (({"manages_managers": "duties", "mgmt_years": 3}, False),
                                ({"manages_managers": "duties", "mgmt_years": 0}, True),
                                ({"manages_managers": "duties", "mgmt_years": 4}, True),
                                ({"manages_managers": "required", "mgmt_years": 2}, True)):
            with self.subTest(extra=extra):
                self.setUp()
                self.set_overrides("{screen: {managers_excluded: duties, duties_ok_up_to_years: 3}}")
                k, r = self.one(**extra)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual("excl:manages_managers" in self.ledger(k)["reasons"], excluded)

    def test_screen_required_only_and_bad_values(self):
        self.set_overrides("{screen: {managers_excluded: required}}")
        k, r = self.one(manages_managers="duties")
        self.assertNotIn("excl:manages_managers", self.ledger(k)["reasons"])
        for bad in ({"mgmt_years": "5"}, {"mgmt_wording": "running"}, {"manages_managers": "yes"}, {"ai_shipped_required": "yes"}):
            with self.subTest(bad=bad):
                self.assertEqual(self.apply([{"key": k, "dims": DIMS(80), "reasons": ["align:track"], **bad}]).returncode, 2)
        self.assertEqual(self.apply([{"key": k, "dims": DIMS(80), "reasons": ["align:track", "excl:mgmt_years"]}]).returncode, 2)

    def test_rescreen_backfill_is_repeatable(self):
        k, r = self.one()
        self.set_overrides(self.SCREEN)
        f = self.tmp / "s.jsonl"
        f.write_text(json.dumps({"key": k, "mgmt_years": 3, "ai_shipped_required": True}) + "\n")
        r = self.run_rank("rescreen", "--input", str(f), "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.ledger(k)["score"], 80)  # dry run writes nothing
        for _ in range(2):  # a second run must not take the penalty twice
            r = self.run_rank("rescreen", "--input", str(f))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(self.ledger(k)["score"], 64)
        f.write_text(json.dumps({"key": k, "mgmt_years": 0}) + "\n")
        self.run_rank("rescreen", "--input", str(f))
        led = self.ledger(k)
        self.assertEqual(led["score"], 80)
        self.assertFalse([c for c in led["reasons"] if c.startswith("risk:")])
        f.write_text(json.dumps({"key": k, "manages_managers": "required"}) + "\n")
        r = self.run_rank("rescreen", "--input", str(f))
        self.assertIn("shortlist->inbox", r.stdout)
        self.assertIn("excl:manages_managers", self.ledger(k)["reasons"])
        self.assertTrue(list((self.vault / "postings/inbox").glob("*.md")))

    def test_blank_location_is_not_a_move(self):
        self.ingest([P(1, location="")])
        j = next(iter(self.queue().values()))
        self.apply([{"key": j["key"], "dims": DIMS(80), "reasons": ["align:track"]}])
        led = self.ledger(j["key"])
        self.assertEqual(led["score"], 80)
        self.assertIn("loc:unverified", led["reasons"])
        self.assertNotIn("loc:relocation", led["reasons"])

    def test_band_from_text_when_salary_blank(self):
        self.ingest([P(1, text="Build things. Raised $40M.\n\nUS Base Salary Pay Range$175,000\u2014$245,000 USD")])
        j = next(iter(self.queue().values()))
        self.assertEqual((j["auto"]["band"], j["auto"]["band_source"]), ([175000, 245000], "text"))
        self.apply([{"key": j["key"], "dims": DIMS(80), "reasons": ["align:track"]}])
        led = self.ledger(j["key"])
        self.assertEqual(led["score"], 85)
        self.assertIn("pay:above_target", led["reasons"])
        self.ingest([P(2, salary="$190K - $230K", text="Other roles pay $90,000 - $100,000.")])
        j2 = next(iter(self.queue().values()))
        self.assertEqual((j2["auto"]["band"], j2["auto"]["band_source"]), ([190000, 230000], "salary"))

    def test_pay_only_raises(self):
        self.ingest([P(1, salary="$90K – $120K")])
        j = next(iter(self.queue().values()))
        self.apply([{"key": j["key"], "dims": DIMS(70), "reasons": ["align:track"]}])
        led = self.ledger(j["key"])
        self.assertEqual(led["score"], 70)
        self.assertIn("pay:band_short", led["reasons"])

    def test_near_threshold_bonus_and_repay(self):
        self.ingest([P(1, salary="$130K - $160K"), P(2, salary="$130K - $145K", title="Staff Engineer, Billing")])
        q = self.queue()
        self.apply([{"key": j["key"], "dims": DIMS(58), "reasons": ["align:track"]} for j in q.values()])
        keys = [j["key"] for j in q.values()]
        self.assertEqual([self.ledger(k)["score"] for k in keys], [58, 58])
        c = self.vault / "profile/criteria.yaml"
        c.write_text(c.read_text().replace("scoring_overrides: {}", "scoring_overrides:\n  pay: {near_threshold: 150000, bonus_near_threshold: 3}", 1))
        r = self.run_rank("repay", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("repaid 1; moved 1", r.stdout)
        self.assertEqual(self.ledger(keys[0])["score"], 58)  # dry run writes nothing
        self.assertEqual(self.run_rank("repay").returncode, 0)
        hi = next(k for k in keys if "pay:band_short" not in self.ledger(k)["reasons"])
        self.assertEqual(self.ledger(hi)["score"], 61)
        self.assertIn("pay:near_threshold", self.ledger(hi)["reasons"])
        self.assertTrue(any((self.vault / "postings/shortlist").glob("*.md")))
        self.assertIn("repaid 0", self.run_rank("repay").stdout)  # repeatable

    def test_non_us_gate_no_score(self):
        self.ingest([P(1, location="Remote Canada"), P(2, location="London, United Kingdom")])
        q = self.queue()
        for j in q.values():
            self.assertIn("gate:non_us", j["auto"]["gates"])
        r = self.apply([{"key": j["key"], "dims": DIMS(95), "reasons": ["align:track"]} for j in q.values()])
        self.assertEqual(r.returncode, 0, r.stderr)
        for j in q.values():
            led = self.ledger(j["key"])
            self.assertIsNone(led["score"])
            self.assertIn("gate:non_us", led["reasons"])
            self.assertEqual(led["criteria_v"], 1)
        self.assertEqual(len(list((self.vault / "postings/inbox").glob("*.md"))), 2)

    def test_relocation_lowers_not_fails(self):
        self.ingest([P(1, location="Austin, TX - Hybrid"), P(2, location="Springfield, IL - Hybrid")])
        q = self.queue()
        a, b = q["Staff Engineer|Austin, TX - Hybrid"], q["Staff Engineer|Springfield, IL - Hybrid"]
        self.apply([{"key": a["key"], "dims": DIMS(80), "reasons": ["align:track"]}, {"key": b["key"], "dims": DIMS(80), "reasons": ["align:track"]}])
        self.assertEqual(self.ledger(a["key"])["score"], 65)
        self.assertIn("loc:relocation", self.ledger(a["key"])["reasons"])
        self.assertEqual(self.ledger(b["key"])["score"], 77)
        self.assertIn("loc:home_hybrid", self.ledger(b["key"])["reasons"])

    def test_title_and_keyword_gates(self):
        self.ingest([P(1, title="Sales Engineer"), P(2, text="Requires Clearance.")])
        q = self.queue()
        self.assertIn("gate:title_dropped", q["Sales Engineer|Remote, US"]["auto"]["gates"])
        self.assertIn("gate:keyword", q["Staff Engineer|Remote, US"]["auto"]["gates"])

    def test_bad_lines_rejected_valid_applied(self):
        self.ingest([P(1)])
        j = next(iter(self.queue().values()))
        r = self.apply([{"key": j["key"], "dims": DIMS(60), "reasons": ["made:up"]},
                        {"key": "nope", "dims": DIMS(60), "reasons": ["align:track"]},
                        {"key": j["key"], "dims": {"technical": 120}}])
        self.assertEqual(r.returncode, 2)
        self.assertIn("rejected 3", r.stdout)
        self.assertIsNone(self.ledger(j["key"])["score"])
        r = self.apply([{"key": j["key"], "dims": DIMS(60), "reasons": ["align:track"]}])
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.ledger(j["key"])["score"], 60)

    def test_stale_requeue_and_applicant_status_kept(self):
        self.ingest([P(1)])
        j = next(iter(self.queue().values()))
        self.apply([{"key": j["key"], "dims": DIMS(70), "reasons": ["align:track"]}])
        crit = self.vault / "profile/criteria.yaml"
        crit.write_text(crit.read_text().replace("criteria_v: 1", "criteria_v: 2"))
        self.assertEqual(self.queue(), {})
        r = self.run_rank("queue", "--stale")
        self.assertEqual(len(r.stdout.splitlines()), 1)

    def test_non_tech_bonus_and_unclassified(self):
        crit = self.vault / "profile/criteria.yaml"
        crit.write_text(crit.read_text().replace("scoring_overrides: {}", "scoring_overrides: {company: {non_tech_bonus: 8}}"))
        (self.vault / "profile/companies.yaml").write_text(
            "companies:\n  Acme Robotics: {type: non_tech, reason: fictional, date: 2026-12-15}\n")
        self.ingest([P(1), P(2, company="Globex Labs", title="Principal Engineer")])
        q = self.queue()
        self.assertEqual({j["company"]: j["auto"]["company_type"] for j in q.values()},
                         {"Acme Robotics": "non_tech", "Globex Labs": "unclassified"})
        r = self.apply([{"key": j["key"], "dims": DIMS(60), "reasons": ["align:track"]} for j in q.values()])
        self.assertIn("unclassified companies", r.stdout)
        self.assertIn("Globex Labs", r.stdout.split("unclassified companies")[1])
        by = {j["company"]: self.ledger(j["key"]) for j in q.values()}
        self.assertEqual(by["Acme Robotics"]["score"], 68)
        self.assertIn("company:non_tech", by["Acme Robotics"]["reasons"])
        self.assertEqual(by["Globex Labs"]["score"], 60)
        self.assertIn("company:unclassified", by["Globex Labs"]["reasons"])

    def test_bonus_without_companies_file_fails_loudly(self):
        crit = self.vault / "profile/criteria.yaml"
        crit.write_text(crit.read_text().replace("scoring_overrides: {}", "scoring_overrides: {company: {non_tech_bonus: 8}}"))
        r = self.run_rank("queue")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("companies.yaml", r.stderr)

    def test_missing_criteria_fails_loudly(self):
        (self.vault / "profile/criteria.yaml").unlink()
        r = self.run_rank("queue")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("criteria.yaml", r.stderr)

    # --- prefilter --------------------------------------------------------------------------------
    def test_prefilter_uses_ranking_rules(self):
        import prefilter
        crit = self.vault / "profile/criteria.yaml"
        crit.write_text(crit.read_text().replace("scoring_overrides: {}", "scoring_overrides: {pay: {floor: 130000}}"))
        cfg = prefilter.config(self.vault)
        ck = lambda **k: prefilter.check(P(1, **k), cfg)
        self.assertEqual(ck(), (None, ["pay:unknown"]))
        self.assertEqual(ck(location="Toronto, Canada")[0], "gate:non_us")
        self.assertEqual(ck(title="Sales Engineer")[0], "gate:title_dropped")
        self.assertEqual(ck(text="Needs an active Clearance.")[0], "gate:keyword")
        self.assertEqual(ck(salary="$90,000 - $120,000")[0], "excl:pay")
        self.assertEqual(ck(salary="$120,000 - $160,000"), (None, []))  # straddles the floor: a flag in ranking, kept
        self.assertEqual(ck(title="Staff Engineer, Rust")[0], "excl:core:rust")
        self.assertEqual(ck(title="Staff Engineer, Kubernetes")[0], "excl:core:kubernetes")  # platform at some
        self.assertEqual(ck(title="Staff TypeScript Engineer")[0], "skills:core_some:typescript")  # capped at 59
        self.assertIsNone(ck(title="Staff Engineer (Rust or Go)")[0])  # a strong one is accepted
        self.assertIsNone(ck(title="Staff Engineer, Kotlin Platform", company="Kotlin Labs")[0])  # the company's product
        self.assertIsNone(ck(title="Staff Engineer, golang")[0])
        self.assertEqual(ck(location="Seattle, WA")[1], ["pay:unknown"])  # relocation is a penalty, not a drop
        self.assertEqual(prefilter.check(P(1, location="Seattle, WA"), cfg, "preferred_only")[0], "loc:relocation")
        self.assertIsNone(prefilter.check(P(1, location="Remote, US"), cfg, "preferred_only")[0])
        cfg["shortlist_min"] = 90
        self.assertEqual(ck(location="Seattle, WA")[0], "ceiling")  # 100 - 15 cannot reach 90

    def test_prefilter_audit_runs(self):
        r = subprocess.run([sys.executable, str(SKILL / "scripts" / "prefilter.py"), "audit", "--vault", str(self.vault)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("audit:", r.stdout)


if __name__ == "__main__":
    unittest.main()
