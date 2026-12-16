#!/usr/bin/env python3
"""Offline tests against examples/vault. Run: python3 -I tests/run_tests.py (from the skill folder)."""
import json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
VAULT_SRC = SKILL.parents[3] / "examples" / "vault"
SK = SKILL.parent
ING, LED, RANK, REC = (SK / "ingest-postings/scripts/ingest_postings.py", SK / "ingest-postings/scripts/ledger.py",
                       SK / "rank-postings/scripts/rank_postings.py", SKILL / "scripts/reconsider.py")
P = lambda n, **k: {"source": "greenhouse", "url": f"https://boards.example.com/acme/jobs/{n}", "company": "Acme Robotics",
                    "title": "Staff Engineer", "text": "Build things.", "location": "Remote, US", **k}


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = self.tmp / "vault"
        shutil.copytree(VAULT_SRC, self.vault)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_py(self, script, *args, ok=True):
        r = subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True)
        if ok:
            self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def jsonl(self, name, rows):
        f = self.tmp / name
        f.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        return str(f)

    def ledger(self, key):
        return json.loads(self.run_py(LED, "lookup", "--vault", str(self.vault), "--key", key).stdout)

    def setup_passed(self, rows):
        """Ingest, rank under the current criteria, pass each, then lower criteria_v so each is stale."""
        self.run_py(ING, "--vault", str(self.vault), "--input", self.jsonl("in.jsonl", rows), "--today", "2026-12-10")
        keys = [json.loads(l)["key"] for l in self.run_py(RANK, "queue", "--vault", str(self.vault)).stdout.splitlines()]
        return keys

    def v(self):
        return str(self.vault)

    def test_full_cycle(self):
        keys = self.setup_passed([P(1, title="Staff Engineer A"), P(2, title="Staff Engineer B"),
                                  P(3, url="https://www.linkedin.com/jobs/view/3", title="Staff Engineer C")])
        self.assertEqual(len(keys), 3)
        for k in keys:  # an old pass: ledger only, no note, never ranked
            self.run_py(LED, "update", "--vault", self.v(), "--key", k, "--decision", "passed")
        for f in (self.vault / "postings").glob("inbox/*.md"):
            f.unlink()
        out = self.run_py(REC, "list", "--vault", self.v(), "--out", str(self.tmp / "before.jsonl"))
        rows = {r["title"]: r for r in map(json.loads, out.stdout.splitlines())}
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows["Staff Engineer C"]["fetch"], "blocked_source")
        self.assertIsNone(rows["Staff Engineer A"]["note"])
        # restore A and B; C is blocked and rejected
        fresh = self.jsonl("fresh.jsonl", [{"key": rows[t]["key"], "text": "Build robots in Python.", "location": "Remote, US"}
                                           for t in ("Staff Engineer A", "Staff Engineer B", "Staff Engineer C")])
        r = self.run_py(REC, "restore", "--vault", self.v(), "--input", fresh, "--manifest", str(self.tmp / "m.json"), ok=False)
        self.assertEqual(r.returncode, 2)
        self.assertIn("blocked_source", r.stderr)
        notes = list((self.vault / "postings/inbox").glob("*.md"))
        self.assertEqual(len(notes), 2)
        self.assertIn("status: passed", notes[0].read_text())
        # rank them: A strong, B weak
        ka, kb = rows["Staff Engineer A"]["key"], rows["Staff Engineer B"]["key"]
        dims = lambda v: {"technical": v, "experience": v, "alignment": v, "culture": v}
        j = self.jsonl("j.jsonl", [{"key": ka, "dims": dims(85), "reasons": ["align:track"], "summary": "Remote US. FIT: a. GAP: b."}, {"key": kb, "dims": dims(30), "reasons": ["align:track"], "summary": "Remote US. FIT: a. GAP: b."}])
        self.run_py(RANK, "apply", "--vault", self.v(), "--input", j)
        rep = self.run_py(REC, "report", "--vault", self.v(), "--before", str(self.tmp / "before.jsonl"))
        verdict = {json.loads(l)["key"]: json.loads(l)["verdict"] for l in rep.stdout.splitlines()}
        self.assertEqual(verdict[ka], "reopen candidate")
        self.assertEqual(verdict[kb], "stays passed")
        self.assertEqual(verdict[rows["Staff Engineer C"]["key"]], "not re-scored, or unchanged")
        # applicant decision stayed through ranking
        self.assertEqual(self.ledger(ka)["decision"], "passed")
        self.run_py(REC, "reopen", "--vault", self.v(), "--keys", ka)
        self.run_py(REC, "settle", "--vault", self.v(), "--manifest", str(self.tmp / "m.json"))
        left = list((self.vault / "postings").glob("*/*.md"))
        self.assertEqual([p.parent.name for p in left], ["shortlist"])  # B deleted, A reopened
        self.assertIsNone(self.ledger(ka)["decision"])
        self.assertEqual(self.ledger(kb)["decision"], "passed")

    def test_reopen(self):
        keys = self.setup_passed([P(1)])
        k = keys[0]
        self.run_py(LED, "update", "--vault", self.v(), "--key", k, "--decision", "passed")
        j = self.jsonl("j.jsonl", [{"key": k, "dims": {d: 90 for d in ("technical", "experience", "alignment", "culture")}, "reasons": ["align:track"], "summary": "Remote US. FIT: a. GAP: b."}])
        self.run_py(RANK, "apply", "--vault", self.v(), "--input", j)
        self.run_py(REC, "reopen", "--vault", self.v(), "--keys", k)
        self.assertIsNone(self.ledger(k)["decision"])
        p = next((self.vault / "postings/shortlist").glob("*.md"))
        self.assertIn("status: shortlisted", p.read_text())
        self.assertFalse(list((self.vault / "postings/inbox").glob("*.md")))
        r = self.run_py(REC, "reopen", "--vault", self.v(), "--keys", k, ok=False)  # no longer passed
        self.assertNotEqual(r.returncode, 0)

    def test_current_criteria_skipped_unless_all(self):
        k = self.setup_passed([P(1)])[0]
        j = self.jsonl("j.jsonl", [{"key": k, "dims": {d: 50 for d in ("technical", "experience", "alignment", "culture")}, "reasons": ["align:track"], "summary": "Remote US. FIT: a. GAP: b."}])
        self.run_py(RANK, "apply", "--vault", self.v(), "--input", j)
        self.run_py(LED, "update", "--vault", self.v(), "--key", k, "--decision", "passed")
        self.assertEqual(self.run_py(REC, "list", "--vault", self.v()).stdout.strip(), "")
        self.assertIn(k, self.run_py(REC, "list", "--vault", self.v(), "--all").stdout)


if __name__ == "__main__":
    unittest.main()
