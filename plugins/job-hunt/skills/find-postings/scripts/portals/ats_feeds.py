"""Greenhouse, Lever and Ashby public feeds.

Translation step: these feeds take no query. The portal's input is a list of company
boards from profile/portals.yaml. Search criteria are applied by the shared filter.
Hosts to allow: boards-api.greenhouse.io, api.lever.co, api.ashbyhq.com. No key."""
import re

import boards
import lib
import pay_band

MAX_PAGES = 20
PAGE = 100


def greenhouse_pay(j, text):
    """(salary, pay_min, pay_max) for one Greenhouse job. The structured pay_input_ranges come first
    (USD ranges only; several zones give lowest min to highest max). Otherwise the first dollar range
    in the job text. (None, None, None) when neither has one."""
    usd = [r for r in j.get("pay_input_ranges") or []
           if (r.get("currency_type") or "USD").upper() == "USD" and r.get("max_cents")]
    if usd:
        lo = min((r.get("min_cents") or r["max_cents"]) for r in usd) / 100
        hi = max(r["max_cents"] for r in usd) / 100
        if hi >= 20000:
            return pay_band.money(lo, hi), int(lo), int(hi)
    b = pay_band.band_in_text(text)
    if b:
        return b[2], b[0], b[1]
    return None, None, None


def _greenhouse(board, ctx):
    d = lib.fetch_json(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true&pay_transparency=true")
    out = []
    for j in d.get("jobs", []):
        text = lib.strip_html(j.get("content"))
        salary, lo, hi = greenhouse_pay(j, text)
        out.append(lib.posting(
            "greenhouse", j.get("absolute_url"), j.get("company_name") or board, j.get("title"),
            text, location=(j.get("location") or {}).get("name"),
            posted=j.get("first_published") or j.get("updated_at"), salary=salary, pay_min=lo, pay_max=hi))
    return out, 1, "no_more_pages"


def lever_text(j):
    """The whole Lever posting: the description, then each list (responsibilities, requirements and the
    like, which Lever keeps apart from the description) under its heading, then the closing text."""
    parts = [j.get("descriptionPlain") or ""]
    for lst in j.get("lists") or []:
        body = lib.strip_html(lst.get("content"))
        if body:
            parts.append(f"{(lst.get('text') or '').strip()}\n{body}".strip())
    parts.append(j.get("additionalPlain") or "")
    return "\n\n".join(p.strip() for p in parts if p and p.strip())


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
                "lever", j.get("hostedUrl"), boards.name("lever", board), j.get("text"), lever_text(j),
                location=with_country(c.get("location"), j.get("country")), remote=(wt == "remote") if wt else None,
                posted=j.get("createdAt"), pay_min=sr.get("min"), pay_max=sr.get("max")))
        if len(d) < PAGE:
            return out, pages, "no_more_pages"
        skip += PAGE
    return out, pages, "page_limit"


def _ashby(board, ctx):
    d = lib.fetch_json(f"https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true")
    out = []
    for j in d.get("jobs", []):
        if j.get("isListed") is False:
            continue
        comp = (j.get("compensation") or {}).get("compensationTierSummary")
        out.append(lib.posting(
            "ashby", j.get("jobUrl"), boards.name("ashby", board), j.get("title"),
            j.get("descriptionPlain") or lib.strip_html(j.get("descriptionHtml")),
            location=with_country(j.get("location"), ((j.get("address") or {}).get("postalAddress") or {}).get("addressCountry")),
            remote=j.get("isRemote"), posted=j.get("publishedAt"),
            salary=comp))
    return out, 1, "no_more_pages"


ISO = {"US": "United States", "USA": "United States", "CA": "Canada", "GB": "United Kingdom", "UK": "United Kingdom",
       "IE": "Ireland", "IN": "India", "DE": "Germany", "FR": "France", "ES": "Spain", "PT": "Portugal", "IT": "Italy",
       "NL": "Netherlands", "PL": "Poland", "BR": "Brazil", "MX": "Mexico", "AR": "Argentina", "CO": "Colombia",
       "AU": "Australia", "NZ": "New Zealand", "SG": "Singapore", "JP": "Japan", "IL": "Israel", "SE": "Sweden",
       "CH": "Switzerland", "RO": "Romania", "UA": "Ukraine", "PH": "Philippines", "AE": "UAE"}


def with_country(loc, country):
    """Add the feed's country to the location text when the text does not already say it, so ranking can
    tell a US remote job from one elsewhere."""
    loc = loc or ""
    c = (country or "").strip()
    if len(c) <= 3:  # an ISO code: name it, or leave it out, since a code such as CA reads as a US state
        c = ISO.get(c.upper(), "")
    if not c or c.lower() in loc.lower() or (c == "United States" and _says_us(loc)):
        return loc or None
    return f"{loc}, {c}" if loc else c


def _says_us(loc):
    return bool(re.search(r"\b(usa|u\.s\.|us|united states)\b", loc, re.I))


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
