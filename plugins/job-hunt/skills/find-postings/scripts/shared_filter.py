"""Shared filter: drops only postings that fail a stated criterion or lack required fields.
An unknown value passes.

Title drops match whole words, as rank-postings does ("Intern" never drops "Internal Tools").
A word in a track's titles_drop_soft drops a title only when the title has no engineering word
(ENGINEERING_WORDS): "Marketing Manager" is dropped, "Software Engineer, Marketing Technology" is not.

A title is kept when it contains a titles_keep phrase, or when it matches a track's title_match: one of its
levels and one of its roles, each as whole words in any order ("Sr. Backend Engineer", "Software Engineer,
Senior"). A space in a role also matches a hyphen or nothing, so "Full Stack Engineer" matches "Full-Stack" and
"Fullstack". With bare: true, a level directly before Engineer or Developer also counts ("Staff Engineer,
Payments"). A dot after a level ("Sr.") is ignored. A word in title_match.exclude, as a whole word, stops a
title_match ("Senior Embedded Software Engineer") but never a titles_keep phrase."""
import datetime as dt
import re
from lib import REQUIRED, parse_date

ENGINEERING_WORDS = ("engineer", "engineering", "software", "developer", "architect")


def _has(hay, needles):
    hay = hay.lower()
    return any(n.lower() in hay for n in needles)


def _phrase_rx(phrase):
    words = re.findall(r"[A-Za-z0-9.#+]+", phrase)
    body = r"[\s\-/]*".join(re.escape(w) for w in words)
    return re.compile(r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])", re.I)


def match_rules(searches):
    """[(level regexes, role regexes, bare)] from each track's title_match."""
    out = []
    for t in (searches.get("tracks") or {}).values():
        tm = t.get("title_match") or {}
        levels = [str(x).rstrip(".") for x in tm.get("levels") or []]
        roles = [str(x) for x in tm.get("roles") or []]
        if levels and (roles or tm.get("bare")):
            lv = [re.compile(r"(?<![A-Za-z0-9])" + re.escape(x) + r"\.?(?![A-Za-z0-9])", re.I) for x in levels]
            bare = None
            if tm.get("bare"):
                alt = "|".join(re.escape(x) for x in levels)
                bare = re.compile(r"(?<![A-Za-z0-9])(?:" + alt + r")\.?\s+(?:engineer|developer)(?![A-Za-z0-9])", re.I)
            ex = [_phrase_rx(str(x)) for x in tm.get("exclude") or []]
            out.append((lv, [_phrase_rx(r) for r in roles], bare, ex))
    return out


def title_matches(title, rules):
    """True when the title meets one track's title_match: a level and a role, or the bare level-before-role form."""
    for lv, roles, bare, ex in rules:
        if any(r.search(title or "") for r in ex):
            continue
        if bare and bare.search(title or ""):
            return True
        if any(r.search(title or "") for r in lv) and any(r.search(title or "") for r in roles):
            return True
    return False


def title_kept(title, searches):
    """True when the title passes the keep side of the filter (see the module note). No keep rules: everything passes."""
    keep, _ = title_lists(searches)
    rules = match_rules(searches)
    if not keep and not rules:
        return True
    return _has(title, keep) if keep and _has(title, keep) else title_matches(title, rules)


def title_lists(searches):
    keep, drop = [], []
    for t in (searches.get("tracks") or {}).values():
        keep += t.get("titles_keep") or []
        drop += t.get("titles_drop") or []
    return keep, drop


def soft_drops(searches):
    out = set()
    for t in (searches.get("tracks") or {}).values():
        out.update(w.lower() for w in t.get("titles_drop_soft") or [])
    return out


def _word(title, w):
    return re.search(r"(?<![A-Za-z0-9])" + re.escape(w) + r"(?![A-Za-z0-9])", title or "", re.I)


def is_engineering(title):
    return any(_word(title, w) for w in ENGINEERING_WORDS)


def title_dropped(title, drops, soft=()):
    """True when a drop word is in the title as a whole word. A soft word counts only in a title
    with no engineering word. rank-postings calls this too, so the two read titles the same way."""
    soft = {s.lower() for s in soft}
    eng = None
    for d in list(drops) + [s for s in soft if s not in {x.lower() for x in drops}]:
        if _word(title, d):
            if d.lower() in soft:
                eng = is_engineering(title) if eng is None else eng
                if eng:
                    continue
            return True
    return False


def check(p, searches, today=None):
    """Return None to keep, or a drop reason string."""
    for f in REQUIRED:
        if not str(p.get(f) or "").strip():
            return f"missing:{f}"
    _, drop = title_lists(searches)
    title = p["title"]
    if not title_kept(title, searches):
        return "title:not_in_keep"
    if (drop or soft_drops(searches)) and title_dropped(title, drop, soft_drops(searches)):
        return "title:in_drop"
    kw = (searches.get("keywords") or {}).get("exclude") or []
    if kw and _has(title, kw):
        return "keyword:excluded_in_title"
    age = searches.get("max_age_days")
    d = parse_date(p.get("posted"))
    if age and d and ((today or dt.date.today()) - d).days > age:
        return "age:too_old"
    # Location is not filtered: ranking orders by location preference and relocation only lowers the score.
    minpay = (searches.get("pay") or {}).get("min_base_usd")
    top = p.get("pay_max") or p.get("pay_min")
    if minpay and top and top < minpay:
        return "pay:band_short"
    return None


def apply(postings, searches, today=None):
    kept, dropped = [], {}
    for p in postings:
        why = check(p, searches, today)
        if why:
            dropped[why] = dropped.get(why, 0) + 1
        else:
            kept.append(p)
    return kept, dropped
