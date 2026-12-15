"""JobsPipe aggregator. Key: env JOBSPIPE_API_KEY or JOBSPIPE_API_TOKEN. Host: api.jobspipe.dev.

Translation step: per track, one POST /v1/jobs/search with job_title_or (keep list),
job_title_not (drop list) and posted_at_max_age_days. Remote and each on-site city are
separate queries (remote:true, or city_or). No pay filter is sent, because it would
exclude postings with no posted pay; the shared filter handles pay. Free plan: 1,000
credits once, one credit per new job returned, so `max_results` caps each query."""
import os
import lib

URL = "https://api.jobspipe.dev/v1/jobs/search"


def _map(j):
    lo, hi = j.get("min_annual_salary_usd"), j.get("max_annual_salary_usd")
    url = j.get("final_url") or j.get("url") or j.get("source_url")
    return lib.posting(
        "jobspipe", url, j.get("company"), j.get("job_title"), j.get("description"),
        location=j.get("location"), remote=j.get("remote"), posted=j.get("date_posted"),
        salary=j.get("salary_string"), pay_min=lo, pay_max=hi)


def queries(searches):
    loc = searches.get("locations") or {}
    for tname, t in (searches.get("tracks") or {}).items():
        base = {"job_title_or": t.get("titles_keep") or []}
        if t.get("titles_drop"):
            base["job_title_not"] = t["titles_drop"]
        if searches.get("max_age_days"):
            base["posted_at_max_age_days"] = searches["max_age_days"]
        if loc.get("countries"):
            base["job_country_code_or"] = loc["countries"]
        if not base["job_title_or"]:
            continue
        if loc.get("remote"):
            yield f"{tname}:remote", {**base, "remote": True}
        if loc.get("onsite"):
            yield f"{tname}:onsite", {**base, "city_or": loc["onsite"]}


def run(name, searches, cfg, ctx):
    key = os.environ.get("JOBSPIPE_API_KEY") or os.environ.get("JOBSPIPE_API_TOKEN")
    if not key and not os.environ.get("JOBHUNT_FIXTURES"):
        raise SystemExit("jobspipe enabled but env JOBSPIPE_API_KEY (or JOBSPIPE_API_TOKEN) is not set (network secret)")
    limit, max_pages, max_results = cfg.get("page_size", 25), cfg.get("max_pages", 2), cfg.get("max_results", 50)
    for q, body in queries(searches):
        out, pages, stop, err, credits = [], 0, "no_more_pages", None, None
        cursor = None
        while True:
            b = {**body, "limit": limit}
            if cursor:
                b["cursor"] = cursor
            try:
                d = lib.fetch_json(URL, {"Authorization": f"Bearer {key or ''}"}, body=b)
            except lib.Blocked as e:
                stop, err = "blocked", str(e)
                break
            except lib.FetchError as e:
                stop, err = "error", str(e)
                break
            pages += 1
            md = d.get("metadata") or {}
            credits = md.get("credits_remaining", credits)
            out += [_map(j) for j in d.get("data") or []]
            cursor = md.get("next_cursor")
            if not cursor:
                break
            if pages >= max_pages or len(out) >= max_results:
                stop = "page_limit"
                break
        yield q, out, pages, stop, err
        ctx.setdefault("credits_remaining", {})["jobspipe"] = credits
