"""Shared filter: drops only postings that fail a stated criterion or lack required fields.
An unknown value passes.

Title drops match whole words, as rank-postings does ("Intern" never drops "Internal Tools").
A word in a track's titles_drop_soft drops a title only when the title has no engineering word
(ENGINEERING_WORDS): "Marketing Manager" is dropped, "Software Engineer, Marketing Technology" is not."""
import datetime as dt
import re
from lib import REQUIRED, parse_date

ENGINEERING_WORDS = ("engineer", "engineering", "software", "developer", "architect")


def _has(hay, needles):
    hay = hay.lower()
    return any(n.lower() in hay for n in needles)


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
    keep, drop = title_lists(searches)
    title = p["title"]
    if keep and not _has(title, keep):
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
