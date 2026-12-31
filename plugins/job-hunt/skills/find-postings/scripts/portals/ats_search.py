"""ATS site search. The search itself is the agent's WebSearch tool, not code.

translate: turn searches.yaml into site: queries.
harvest:   read saved WebSearch results and list ATS boards not yet in portals.yaml.
New boards are proposed, never written: profile/ changes need the applicant's approval."""
import re

SITES = {
    "greenhouse": ["boards.greenhouse.io", "job-boards.greenhouse.io"],
    "lever": ["jobs.lever.co"],
    "ashby": ["jobs.ashbyhq.com"],
}
BOARD_RE = {
    "greenhouse": re.compile(r"https?://(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/([A-Za-z0-9_-]+)"),
    "lever": re.compile(r"https?://jobs\.lever\.co/([A-Za-z0-9_.-]+)"),
    "ashby": re.compile(r"https?://jobs\.ashbyhq\.com/([A-Za-z0-9_.%-]+)"),
}


def translate(searches, max_titles=3):
    """Return [{'id','ats','query','allowed_domains'}]: one per ATS and title (and place).
    The search tool ignores site: in the query text, so the ATS hosts go in allowed_domains, the
    tool's domain filter; the query is the title and place only. id is unique and names the results."""
    loc = searches.get("locations") or {}
    where = ["remote"] if loc.get("remote") else []
    where += loc.get("onsite") or []
    titles = []
    for t in (searches.get("tracks") or {}).values():
        titles += (t.get("titles_keep") or [])[:max_titles]
        titles += (t.get("title_match") or {}).get("search") or []  # extra wordings to search for, such as "Senior Backend Engineer"
    out = []
    for ats, hosts in SITES.items():
        for title in dict.fromkeys(titles):
            for w in where or [""]:
                q = f'"{title}" {w}'.strip()
                out.append({"id": f"{ats}: {q}", "ats": ats, "query": q, "allowed_domains": list(hosts)})
    return out


def harvest(urls, portals_cfg):
    """urls: result URLs. Returns {ats: sorted new board slugs}."""
    known = {a: set((portals_cfg.get("portals", {}).get(a) or {}).get("boards") or []) for a in SITES}
    found = {a: set() for a in SITES}
    for u in urls:
        for ats, rx in BOARD_RE.items():
            m = rx.match(u)
            if m and m.group(1) not in known[ats]:
                found[ats].add(m.group(1))
    return {a: sorted(v) for a, v in found.items() if v}
