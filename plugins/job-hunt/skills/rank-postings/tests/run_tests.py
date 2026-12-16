#!/usr/bin/env python3
"""Offline tests against examples/vault. Run: python3 -I tests/run_tests.py (from the skill folder)."""
import json, shutil, subprocess, sys, tempfile, unittest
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

    def apply(self, judgments):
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
        self.assertEqual(r.returncode, 0, r.stderr)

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

    def test_pay_only_raises(self):
        self.ingest([P(1, salary="$90K – $120K")])
        j = next(iter(self.queue().values()))
        self.apply([{"key": j["key"], "dims": DIMS(70), "reasons": ["align:track"]}])
        led = self.ledger(j["key"])
        self.assertEqual(led["score"], 70)
        self.assertIn("pay:band_short", led["reasons"])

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


if __name__ == "__main__":
    unittest.main()
