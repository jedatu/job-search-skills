"""Greenhouse, Lever and Ashby public feeds.

Translation step: these feeds take no query. The portal's input is a list of company
boards from profile/portals.yaml. Search criteria are applied by the shared filter.
Hosts to allow: boards-api.greenhouse.io, api.lever.co, api.ashbyhq.com. No key."""
import lib

MAX_PAGES = 20
PAGE = 100


def _greenhouse(board, ctx):
    d = lib.fetch_json(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true")
    out = []
    for j in d.get("jobs", []):
        out.append(lib.posting(
            "greenhouse", j.get("absolute_url"), j.get("company_name") or board, j.get("title"),
            lib.strip_html(j.get("content")), location=(j.get("location") or {}).get("name"),
            posted=j.get("updated_at") or j.get("first_published")))
    return out, 1, "no_more_pages"


def _lever(board, ctx):
    out, skip, pages = [], 0, 0
    while pages < MAX_PAGES:
        d = lib.fetch_json(f"https://api.lever.co/v0/postings/{board}?mode=json&limit={PAGE}&skip={skip}")
        pages += 1
        for j in d:
            c = j.get("categories") or {}
            sr = j.get("salaryRange") or {}
            wt = j.get("workplaceType")
            out.append(lib.posting(
                "lever", j.get("hostedUrl"), board, j.get("text"),
                (j.get("descriptionPlain") or "") + "\n" + (j.get("additionalPlain") or ""),
                location=c.get("location"), remote=(wt == "remote") if wt else None,
                posted=j.get("createdAt"), pay_min=sr.get("min"), pay_max=sr.get("max")))
        if len(d) < PAGE:
            return out, pages, "no_more_pages"
        skip += PAGE
    return out, pages, "page_limit"


def _ashby(board, ctx):
    d = lib.fetch_json(f"https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true")
    out = []
    for j in d.get("jobs", []):
        comp = (j.get("compensation") or {}).get("compensationTierSummary")
        out.append(lib.posting(
            "ashby", j.get("jobUrl"), board, j.get("title"),
            j.get("descriptionPlain") or lib.strip_html(j.get("descriptionHtml")),
            location=j.get("location"), remote=j.get("isRemote"), posted=j.get("publishedAt"),
            salary=comp))
    return out, 1, "no_more_pages"


FETCHERS = {"greenhouse": _greenhouse, "lever": _lever, "ashby": _ashby}


def run(name, searches, cfg, ctx):
    """Yield (query, postings, pages, stop_reason, error) per board."""
    for board in cfg.get("boards") or []:
        try:
            out, pages, stop = FETCHERS[name](board, ctx)
            yield f"board:{board}", out, pages, stop, None
        except lib.Blocked as e:
            yield f"board:{board}", [], 0, "blocked", str(e)
        except lib.FetchError as e:
            yield f"board:{board}", [], 0, "error", str(e)
