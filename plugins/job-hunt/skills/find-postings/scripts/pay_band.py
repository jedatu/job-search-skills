"""Reads a posted pay range out of free text. Standard library only, no imports from other modules,
so rank-postings and track-application can load it too.

A range is two dollar amounts joined by a hyphen, en dash, em dash, "to" or "and", for example
"$175,000 - $245,000 USD", "$175,000—$245,000", "$180K to $220K" or "between $150,000 and 190,000".
Amounts under $20,000 after the K are ignored, so hourly ranges do not count. A range just after
"equity", "bonus", "stipend" and similar words is not base pay and is skipped."""
import re

# A well-formed amount: 175,000 or 175000 or 246.5, never a run like 218,9003.
_NUM = r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?!\d|,\d)\s*([kK])?"
# A range right after these words is not base pay.
_NOT_BASE = re.compile(r"(equity|stock|rsus?|shares|bonus|sign[- ]on|stipend|relocation|commission|funding|raised)\W*(\w+\W*){0,3}$", re.I)
RANGE = re.compile(r"\$\s*" + _NUM + r"(?:\s*USD)?\s*(?:-|\u2013|\u2014|\bto\b|\band\b)\s*\$?\s*" + _NUM
                   + r"(?:\s*(?:USD|per year|/\s*yr|/\s*year|annually))?", re.I)


def _val(num, k):
    v = float(num.replace(",", ""))
    return v * 1000 if k else v


def find_ranges(text):
    """[(low, high, matched text)] for every annual-looking dollar range in text."""
    out = []
    for m in RANGE.finditer(text or ""):
        lo, hi = _val(m.group(1), m.group(2)), _val(m.group(3), m.group(4))
        if lo >= 20000 and hi >= lo and not _NOT_BASE.search(text[max(0, m.start() - 40):m.start()]):
            out.append((int(lo), int(hi), re.sub(r"\s+", " ", m.group(0)).strip()))
    return out


def band_in_text(text):
    """(low, high, posted text) spanning every range found, or None. Several ranges, as in pay zones,
    give the lowest low and the highest high, and their texts joined by '; '."""
    rs = find_ranges(text)
    if not rs:
        return None
    return min(r[0] for r in rs), max(r[1] for r in rs), "; ".join(dict.fromkeys(r[2] for r in rs))


def money(lo, hi, currency="USD"):
    """'$175,000 - $245,000 USD' from two numbers; one figure when they match."""
    f = lambda x: f"${int(round(float(x))):,}"
    s = f(lo) if not hi or float(hi) == float(lo) else f(lo) + " - " + f(hi)
    return f"{s} {currency}".strip() if currency else s
