"""Shared filter: drops only postings that fail a stated criterion or lack required fields.
An unknown value passes."""
import datetime as dt
from lib import REQUIRED, parse_date


def _has(hay, needles):
    hay = hay.lower()
    return any(n.lower() in hay for n in needles)


def title_lists(searches):
    keep, drop = [], []
    for t in (searches.get("tracks") or {}).values():
        keep += t.get("titles_keep") or []
        drop += t.get("titles_drop") or []
    return keep, drop


def check(p, searches, today=None):
    """Return None to keep, or a drop reason string."""
    for f in REQUIRED:
        if not str(p.get(f) or "").strip():
            return f"missing:{f}"
    keep, drop = title_lists(searches)
    title = p["title"]
    if keep and not _has(title, keep):
        return "title:not_in_keep"
    if drop and _has(title, drop):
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
