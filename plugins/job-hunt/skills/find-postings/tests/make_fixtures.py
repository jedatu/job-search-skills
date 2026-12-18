"""Regenerates fixtures/ (fictional data). Run: python3 tests/make_fixtures.py"""
import json, os, sys
from pathlib import Path
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "scripts"))
os.environ["JOBHUNT_FIXTURES"] = "x"
import lib

def w(d, url, data, body=None):
    name = lib._fixture_path(url, body).name
    p = HERE / "fixtures" / d
    p.mkdir(parents=True, exist_ok=True)
    (p / name).write_text(json.dumps(data, indent=1) + "\n")

esc = lambda s: s.replace("<", "&lt;").replace(">", "&gt;")
w("ats", "https://boards-api.greenhouse.io/v1/boards/acme-robotics/jobs?content=true&pay_transparency=true", {"jobs": [
 {"title": "Engineering Manager, Platform", "absolute_url": "https://boards.greenhouse.io/acme-robotics/jobs/1", "company_name": "Acme Robotics", "location": {"name": "Remote - US"}, "updated_at": "2026-12-10T12:00:00Z", "content": esc("<p>Lead a team.</p><ul><li>Python</li></ul>"), "pay_input_ranges": [{"min_cents": 18000000, "max_cents": 24000000, "currency_type": "USD", "title": "US Base Salary Pay Range"}]},
 {"title": "Sales Engineer Intern", "absolute_url": "https://boards.greenhouse.io/acme-robotics/jobs/2", "company_name": "Acme Robotics", "location": {"name": "Springfield"}, "updated_at": "2026-12-10T12:00:00Z", "content": "x"},
 {"title": "Staff Engineer", "absolute_url": "https://boards.greenhouse.io/acme-robotics/jobs/3", "company_name": "Acme Robotics", "location": {"name": "Springfield"}, "updated_at": "2026-01-02T12:00:00Z", "content": "old posting"}]})
w("ats", "https://api.lever.co/v0/postings/globex-labs?mode=json&limit=100&skip=0", [
 {"text": "AI Engineer", "hostedUrl": "https://jobs.lever.co/globex-labs/a1", "categories": {"location": "Remote"}, "workplaceType": "remote", "descriptionPlain": "Build agents.", "additionalPlain": "", "createdAt": 1796860800000, "salaryRange": {"min": 120000, "max": 140000}},
 {"text": "Principal Engineer", "hostedUrl": "https://jobs.lever.co/globex-labs/a2", "categories": {"location": "Springfield"}, "descriptionPlain": "No pay listed.", "createdAt": 1796860800000}])
w("ats", "https://api.ashbyhq.com/posting-api/job-board/initech-ai?includeCompensation=true", {"jobs": [
 {"title": "Forward Deployed Engineer", "jobUrl": "https://jobs.ashbyhq.com/initech-ai/f1", "location": "Remote", "isRemote": True, "publishedAt": "2026-12-12T00:00:00Z", "descriptionPlain": "Customer-facing.", "compensation": {"compensationTierSummary": "$180K - $220K"}},
 {"title": "Engineering Manager", "jobUrl": "", "location": "Remote", "isRemote": True, "publishedAt": "2026-12-12T00:00:00Z", "descriptionPlain": "no url"}]})
