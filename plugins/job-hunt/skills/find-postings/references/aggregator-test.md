# Aggregator test: JSearch versus JobsPipe

Goal: keep the one that catches more of the postings the applicant finds by hand.

1. The applicant lists 20 or more postings found by hand in the last two weeks, as
   `known.jsonl` lines `{"url","company","title"}`. Put it outside the skills repo.
2. Allow `api.openwebninja.com` and `api.jobspipe.dev` on the environment. Store
   `JSEARCH_API_KEY` and `JOBSPIPE_API_KEY` as secrets. Free tiers: JSearch 200 requests a
   month; JobsPipe 1,000 credits once, one per new job.
3. In a copy of the vault's `portals.yaml` (never edit the real one for a test), run each
   provider alone: `find_postings.py --vault <v> --portal jsearch --out js.jsonl`, then
   `--portal jobspipe --out jp.jsonl`. Use `--dry-run` to keep the test out of the run log.
4. `python3 scripts/aggregator_test.py --known known.jsonl --result jsearch=js.jsonl --result jobspipe=jp.jsonl`
5. Choose by recall first, then direct ATS links, then credit cost. Aggregators can return
   LinkedIn, Indeed or Workday links: the avoided-source column counts them. The applicant
   decides whether results that point there are acceptable.
