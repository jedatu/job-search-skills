"""JSearch aggregator (OpenWeb Ninja). Key: env JSEARCH_API_KEY. Host: api.openwebninja.com.

Translation step: each query is free text "<title> jobs in <place>" plus date_posted and
work_from_home. One query per title in the first `max_titles` keep-titles of each track,
for remote and then for each on-site city. `max_requests` caps total requests per run
(free plan: 200 a month). Response shape of search-v2 is read tolerantly (live run 2026-12-15:
`data` is {jobs: [...], cursor})."""
import os
import urllib.parse
import lib

BASE = "https://api.openwebninja.com/jsearch/search-v2"


def _date_posted(days):
    if not days:
        return None
    return "today" if days <= 1 else "3days" if days <= 3 else "week" if days <= 7 else "month"


def queries(searches, cfg):
    loc = searches.get("locations") or {}
    n = cfg.get("max_titles", 3)
    titles = []
    for t in (searches.get("tracks") or {}).values():
        titles += (t.get("titles_keep") or [])[:n]
    for title in dict.fromkeys(titles):
        if loc.get("remote"):
            yield f"{title} jobs", True
        for city in loc.get("onsite") or []:
            yield f"{title} jobs in {city}", False


def _map(j):
    return lib.posting(
        "jsearch", j.get("job_apply_link"), j.get("employer_name"), j.get("job_title"),
        j.get("job_description"), location=j.get("job_location"), remote=j.get("job_is_remote"),
        posted=j.get("job_posted_at_datetime_utc"), salary=j.get("job_salary_string"),
        pay_min=j.get("job_min_salary"), pay_max=j.get("job_max_salary"),
        apply_is_direct=j.get("job_apply_is_direct"), publisher=j.get("job_publisher"))


def run(name, searches, cfg, ctx):
    key = os.environ.get("JSEARCH_API_KEY")
    if not key and not os.environ.get("JOBHUNT_FIXTURES"):
        raise SystemExit("jsearch enabled but env JSEARCH_API_KEY is not set (network secret)")
    max_pages, budget = cfg.get("max_pages", 2), cfg.get("max_requests", 20)
    used = 0
    for q, remote in queries(searches, cfg):
        out, pages, cursor, stop, err = [], 0, None, "no_more_pages", None
        while True:
            if used >= budget:
                stop = "page_limit"
                break
            params = {"query": q}
            dp = _date_posted(searches.get("max_age_days"))
            if dp:
                params["date_posted"] = dp
            if remote:
                params["work_from_home"] = "true"
            if cursor:
                params["cursor"] = cursor
            try:
                d = lib.fetch_json(BASE + "?" + urllib.parse.urlencode(params), {"x-api-key": key or ""})
            except lib.Blocked as e:
                stop, err = "blocked", str(e)
                break
            except lib.FetchError as e:
                stop, err = "error", str(e)
                break
            used += 1
            pages += 1
            dd = d.get("data") or {}
            out += [_map(j) for j in (dd.get("jobs") if isinstance(dd, dict) else dd) or []]
            cursor = (dd.get("cursor") if isinstance(dd, dict) else None) or d.get("cursor") or d.get("next_cursor")
            if not cursor:
                break
            if pages >= max_pages:
                stop = "page_limit"
                break
        yield q + (" [remote]" if remote else ""), out, pages, stop, err
        if used >= budget:
            return
