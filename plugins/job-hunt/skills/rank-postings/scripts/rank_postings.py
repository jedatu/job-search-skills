#!/usr/bin/env python3
"""rank-postings helper. PyYAML required (pip install pyyaml); otherwise standard library.

  rank_postings.py queue --vault V [--stale] [--keys a,b]
      JSONL of postings still to rank: key, path, company, title, location, salary, auto
      (script-read location, band and gates). Ranked = criteria_v set. --stale adds postings
      ranked under an older criteria_v.
  rank_postings.py rescreen --vault V --input screen.jsonl [--dry-run]
      Backfill of the screen fields (mgmt_years, mgmt_wording, manages_managers, ai_shipped_required) for postings
      ranked before them. Replaces excl:mgmt_years, excl:manages_managers and risk: codes and moves notes to match.
  rank_postings.py repay --vault V [--add-missing] [--dry-run]
      After the pay settings change: re-reads each ranked, ungated note's band, swaps its pay: code and the points
      that code gives, and moves the note between inbox and shortlist to match. The judgment is not redone. A note
      whose band cannot be read from its salary or text keeps its pay code. A note with no pay code at all (ranked
      before the band was read from the text) is left alone unless --add-missing. The applicant's decisions stay.
  rank_postings.py reinstate --vault V --keys a,b
      After the applicant agrees to reconsider Excluded postings: replaces each excl:<rule> reason with
      override:<rule>, sets the note to shortlisted and moves it to postings/shortlist/. Score unchanged.
      Also takes an undecided, ungated posting that scored under shortlist_min: adds override:low_score, which
      keeps it shortlisted through later re-ranks, rescreens and retags.
  rank_postings.py pass --vault V --keys a,b [--closed]
      The applicant passes on undecided postings: sets the ledger decision to passed and the note status
      to passed. The note stays where it is. Refuses a key that already has a decision. --closed is for a
      posting that is no longer available: it also sets the ledger outcome to closed.
  rank_postings.py apply --vault V --input judgments.jsonl [--dry-run]
      Combines the agent's judgments with the deterministic gates and adjustments, then writes the
      note frontmatter (moves it to postings/shortlist/ at shortlist_min) and the ledger line.
  rank_postings.py retag --vault V --input tags.jsonl [--dry-run]
      Backfill for postings ranked before required, preferred and core were tagged. Line:
      {"key":"..","technologies":[],"preferred":[],"core":[]}. Replaces the technology lists and every
      skills:missing, skills:core_some and excl:core code, keeps the score unless the core cap lowers it,
      and moves the note between inbox and shortlist to match. Gated postings are refused.

Judgment line: {"key":"..", "dims":{"technical":0-100,"experience":..,"alignment":..,"culture":..},
  "gates":["gate:.."], "reasons":["skills:missing:go"], "stretch":false, "technologies":[],
  "preferred":[], "core":[], "certifications":[], "summary":"Location. FIT: a, b. GAP: c, d.", "work_mode":"remote|hybrid|onsite" (optional), "country":"US" (optional),
  "salary_bottom":int, "salary_top":int (optional, when the band is in the text not the note),
  "any_of":[["Kafka","Flink"]] (optional: technologies the posting accepts one of),
  "mgmt_years":int, "mgmt_wording":"managing|leading", "manages_managers":"required|duties|either|no",
  "ai_shipped_required":bool (optional screen fields; see screen_result)}
dims may be omitted when gates is non-empty. summary is 30 words or fewer; for a gated posting it is the reason
in plain words from the posting ("Needs an active security clearance.", "Not software: mining engineering."). An excl:<rule> code
(excl:stack, excl:language; the script adds excl:pay) keeps the score but marks the posting Excluded: it is
never shortlisted and stays in postings/inbox/.
technologies is every technology the posting names; preferred (nice to have) and core (the main work of the
job) are subsets of it. The script turns them into skills:missing, skills:core_some and excl:core codes from
profile/skills.yaml (see skill_levels.py); the agent never writes those codes. Exit 2 when any line is rejected; valid lines still apply."""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "ingest-postings" / "scripts"))
sys.path.insert(0, str(HERE.parents[1] / "find-postings" / "scripts"))
try:
    import yaml
except ImportError:
    sys.exit("rank-postings needs PyYAML: pip install pyyaml")
import ledger  # noqa: E402
import graph_tags  # noqa: E402
import pay_band  # noqa: E402
import shared_filter  # noqa: E402
import employer  # noqa: E402
sys.path.insert(0, str(HERE))
import skill_levels  # noqa: E402

DIMS = ("technical", "experience", "alignment", "culture")
SCRIPT_SKILL_CODE = re.compile(r"^(skills:(missing|core_some):|excl:core:)")
AGENT_CODE = re.compile(r"^((skills|exp|align|culture|track):[a-z0-9_:+.#-]+|gate:[a-z_]+|excl:(stack|language))$")
STATES = ("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH "
          "OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC").split()
STATE_RE = re.compile(r",\s*(" + "|".join(STATES) + r")\b")
US_RE = re.compile(r"\b(united states|usa|u\.s\.|us)\b", re.I)
NON_US_PHRASES = [
    "canada", "india", "brazil", "mexico", "argentina", "colombia", "chile", "peru", "united kingdom", "uk", "england",
    "scotland", "ireland", "poland", "bulgaria", "armenia", "germany", "france", "spain", "portugal", "italy",
    "netherlands", "belgium", "sweden", "norway", "denmark", "finland", "switzerland", "austria", "romania", "ukraine",
    "serbia", "croatia", "czech", "hungary", "greece", "turkey", "israel", "egypt", "nigeria", "kenya", "south africa",
    "uae", "dubai", "singapore", "japan", "china", "korea", "taiwan", "philippines", "vietnam", "indonesia", "malaysia",
    "thailand", "australia", "new zealand", "emea", "apac", "latam", "europe", "london", "dublin", "bangalore",
    "bengaluru", "hyderabad", "pune", "mumbai", "delhi", "toronto", "vancouver", "montreal", "berlin", "paris",
    "amsterdam", "warsaw", "sydney", "melbourne", "tokyo", "hong kong", "munich", "zurich", "stockholm", "copenhagen",
    "oslo", "helsinki", "barcelona", "madrid", "lisbon", "prague", "budapest", "bucharest", "krakow", "vienna",
    "tel aviv", "seoul", "shanghai", "beijing", "shenzhen", "manila", "auckland", "cape town", "lagos", "nairobi",
    "sao paulo", "são paulo", "buenos aires", "bogota", "bogotá", "medellin", "santiago", "mexico city", "cdmx",
    "guadalajara", "chennai", "noida", "gurgaon", "gurugram", "ottawa", "calgary", "edinburgh", "manchester",
    "cambridge, uk", "estonia", "latvia", "lithuania", "luxembourg", "cyprus", "malta", "pakistan", "bangladesh",
    "sri lanka", "costa rica", "uruguay", "paraguay", "ecuador", "guatemala"]
NON_US_RE = re.compile(r"\b(" + "|".join(re.escape(p) for p in NON_US_PHRASES) + r")\b", re.I)


def norm_company(s):
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r",?\s*(inc|llc|corp|co|ltd)\.?$", "", (s or "").lower().strip())).strip()


def company_type(name, cfg):
    return cfg["_companies"].get(norm_company(name), "unclassified")


def deep_merge(a, b):
    out = dict(a)
    for k, v in (b or {}).items():
        out[k] = deep_merge(a[k], v) if isinstance(v, dict) and isinstance(a.get(k), dict) else v
    return out


def load_yaml(path):
    if not path.is_file():
        sys.exit(f"missing file: {path}")
    d = yaml.safe_load(path.read_text())
    if not isinstance(d, dict):
        sys.exit(f"{path} must be a YAML mapping")
    return d


LOW_SCORE = "override:low_score"  # the applicant reconsidered a posting that scored under shortlist_min


def config(vault):
    v = Path(vault)
    crit = load_yaml(v / "profile" / "criteria.yaml")
    searches = load_yaml(v / "profile" / "searches.yaml")
    cfg = deep_merge(load_yaml(HERE.parent / "references" / "defaults.yaml"), crit.get("scoring_overrides") or {})
    if abs(sum(cfg["weights"][d] for d in DIMS) - 1.0) > 1e-6:
        sys.exit("scoring weights must sum to 1.0")
    sal = crit.get("salary") or {}
    for k in ("target_ask", "threshold"):
        if not isinstance(sal.get(k), (int, float)):
            sys.exit(f"profile/criteria.yaml needs salary.{k}")
    if not isinstance(crit.get("criteria_v", crit.get("version")), int):
        sys.exit("profile/criteria.yaml needs an integer criteria_v")
    cfg["_v"] = crit.get("criteria_v", crit.get("version"))
    cfg["_companies"] = {}
    if cfg["company"]["non_tech_bonus"]:
        cf = load_yaml(v / "profile" / "companies.yaml")  # fail loudly: a bonus needs the list
        for name, e in (cf.get("companies") or {}).items():
            if not isinstance(e, dict) or e.get("type") not in ("tech", "non_tech"):
                sys.exit(f"profile/companies.yaml: {name}: type must be tech or non_tech")
            cfg["_companies"][norm_company(name)] = e["type"]
    scr = cfg["screen"]
    if scr["managers_excluded"] not in ("none", "required", "duties"):
        sys.exit("scoring screen.managers_excluded must be none, required or duties")
    if scr["leading_years"] not in ("managing", "risky"):
        sys.exit("scoring screen.leading_years must be managing or risky")
    cfg["_sal"] = sal
    cfg["_levels"] = skill_levels.load(vault)
    cfg["_searches"] = searches
    return cfg


def read_note(path):
    t = path.read_text()
    m = re.match(r"---\n(.*?)\n---\n", t, re.S)
    if not m:
        sys.exit(f"{path}: no frontmatter")
    fm = {}
    for line in m.group(1).splitlines():
        k, _, val = line.partition(":")
        val = val.strip()
        try:
            fm[k] = json.loads(val) if val[:1] in '"[' else val
        except json.JSONDecodeError:
            fm[k] = val
    return t, m, fm


def find_notes(vault):
    out = {}
    for sub in ("inbox", "shortlist"):
        for p in sorted((Path(vault) / "postings" / sub).glob("*.md")):
            key = re.search(r"^key:\s*(\S+)", p.read_text(), re.M)
            if key:
                out[key.group(1)] = p
    return out


def classify_location(loc):
    """Return (country, mode, home) from a location string. country: US, other or unknown.
    Several places separated by ';' or ' | ': the best US one wins."""
    best = None
    for seg in re.split(r"\s*(?:;|\|)\s*", loc or ""):
        if not seg.strip():
            continue
        s = seg.lower()
        mode = "remote" if "remote" in s else "hybrid" if "hybrid" in s else "onsite"
        rest = NON_US_RE.sub("", US_RE.sub("", seg))
        if mode == "onsite" and not re.search(r"[A-Za-z]", rest):
            mode = "unknown"  # a bare country says nothing about on-site or remote
        if STATE_RE.search(seg) or US_RE.search(seg):
            country = "US"
        elif NON_US_RE.search(seg):
            country = "other"
        else:
            country = "unknown"
        rank = ({"US": 0, "unknown": 1, "other": 2}[country], {"remote": 0, "unknown": 1, "hybrid": 2, "onsite": 3}[mode])
        if best is None or rank < best[0]:
            best = (rank, country, mode, seg)
    if best is None:
        return "unknown", "unknown", ""  # a blank location says nothing: no relocation cost, loc:unverified
    return best[1], best[2], best[3]


def parse_band(text):
    """Dollar amounts in a posted salary string; 246.5K and 246,500 both read. Returns (bottom, top) or None."""
    nums = []
    for m in re.finditer(r"\$\s*([\d,]+(?:\.\d+)?)\s*([kK])?", text or ""):
        v = float(m.group(1).replace(",", ""))
        v = v * 1000 if m.group(2) or v < 1000 else v
        if v >= 20000:
            nums.append(v)
    return (int(min(nums)), int(max(nums))) if nums else None


def title_dropped(title, drops, soft=()):
    return shared_filter.title_dropped(title, drops, soft)


def auto_read(fm, text, cfg):
    s = cfg["_searches"]
    drops = set()
    for tr in (s.get("tracks") or {}).values():
        drops.update(tr.get("titles_drop") or [])
    gates = []
    country, mode, seg = classify_location(fm.get("location", ""))
    allowed = [c.upper() for c in (s.get("locations") or {}).get("countries", ["US"])]
    if country == "other" and "US" in allowed and len(allowed) == 1:
        gates.append("gate:non_us")
    if title_dropped(fm.get("title", ""), drops, shared_filter.soft_drops(s)):
        gates.append("gate:title_dropped")
    body = fm.get("title", "") + "\n" + text
    for kw in (s.get("keywords") or {}).get("exclude") or []:
        if re.search(r"(?<![A-Za-z0-9])" + re.escape(kw) + r"(?![A-Za-z0-9])", body, re.I):
            gates.append("gate:keyword")
            break
    band, source = parse_band(fm.get("salary", "")), "salary"
    if not band:  # salary blank but the posting text has a dollar range, as on older Greenhouse ingests
        b = pay_band.band_in_text(text)
        band, source = (b[:2], "text") if b else (None, None)
    return {"company_type": company_type(fm.get("company", ""), cfg), "recruiter": employer.is_recruiter(fm.get("company", ""), text),
            "country": country, "work_mode": mode, "place": seg,
            "band": band, "band_source": source, "gates": gates}


def preferred_place(place, cfg):
    """True when the place names one of location.preferred_places. A two-letter entry is a state
    code and matches only as ', OR'; any other entry matches as a whole word, any case."""
    for term in cfg["location"].get("preferred_places") or []:
        if re.fullmatch(r"[A-Z]{2}", term):
            if re.search(r",\s*" + term + r"\b", place or ""):
                return True
        elif re.search(r"(?<![A-Za-z])" + re.escape(term) + r"(?![A-Za-z])", place or "", re.I):
            return True
    return False


def adjustments(auto, j, cfg):
    adj, codes = 0, []
    country = j.get("country") or auto["country"]
    mode = j.get("work_mode") or auto["work_mode"]
    loc = cfg["location"]
    if country == "unknown" or mode == "unknown":
        codes.append("loc:unverified")  # work_mode or country in the line settles it
    if mode not in ("remote", "unknown"):
        home = [h.lower() for h in (cfg["_searches"].get("locations") or {}).get("onsite") or []]
        place = (auto["place"] or "").lower()
        if any(h in place for h in home):
            key = "home_hybrid" if mode == "hybrid" else "home_onsite"
        else:
            key = "relocation"
        if key == "relocation" and preferred_place(auto["place"], cfg):
            key = "relocation_preferred"
        adj += loc[key]
        codes.append(f"loc:{key}")
    if auto["company_type"] == "non_tech":
        adj += cfg["company"]["non_tech_bonus"]
        codes.append("company:non_tech")
    elif auto["company_type"] == "unclassified" and cfg["company"]["non_tech_bonus"]:
        codes.append("company:unclassified")
    if auto.get("recruiter"):
        codes.append("company:recruiter")  # a flag: the employer is hidden; no points
    band = auto["band"]
    if j.get("salary_top"):
        band = (j.get("salary_bottom") or j["salary_top"], j["salary_top"])
    sal = cfg["_sal"]
    if band:
        if band[1] >= sal["target_ask"]:
            adj += cfg["pay"]["bonus_at_target"]
            codes.append("pay:above_target")
        elif band[1] >= sal["threshold"]:
            adj += cfg["pay"]["bonus_at_threshold"]
            codes.append("pay:at_threshold")
        elif cfg["pay"].get("near_threshold") and band[1] >= cfg["pay"]["near_threshold"]:
            adj += cfg["pay"].get("bonus_near_threshold") or 0
            codes.append("pay:near_threshold")
        else:
            codes.append("pay:band_short")
        floor = cfg["pay"].get("floor") or 0
        if floor and band[1] < floor:
            codes.append("excl:pay")
        elif floor and band[0] < floor:
            codes.append("pay:straddles_floor")
    return adj, codes


MGMT_WORDING = ("managing", "leading")
MANAGES_MANAGERS = ("required", "duties", "either", "no")


def screen_result(j, cfg):
    """(codes, penalty) from the stated minimums a screener checks as yes or no. Off unless the profile turns it on.
    mgmt_years above screen.mgmt_years_max -> excl:mgmt_years (or risk:mgmt_years for "leading teams" wording when
    screen.leading_years is risky); at or above screen.mgmt_years_risky -> risk:mgmt_years. manages_managers
    "required" (and "duties" when screen.managers_excluded is duties, unless the posting states a management minimum of
    1 to screen.duties_ok_up_to_years years) -> excl:manages_managers. ai_shipped_required
    -> risk:ai_shipped when screen.ai_shipped_risky. Each risk: code takes screen.risky_penalty points off."""
    s = cfg["screen"]
    codes = []
    yrs = j.get("mgmt_years") or 0
    lead = j.get("mgmt_wording") == "leading"
    if s["mgmt_years_max"] and yrs > s["mgmt_years_max"]:
        codes.append("risk:mgmt_years" if lead and s["leading_years"] == "risky" else "excl:mgmt_years")
    elif s["mgmt_years_risky"] and yrs >= s["mgmt_years_risky"]:
        codes.append("risk:mgmt_years")
    mm = j.get("manages_managers") or "no"
    if mm == "duties" and s["duties_ok_up_to_years"] and 0 < yrs <= s["duties_ok_up_to_years"]:
        mm = "no"  # the posting asks only a few years managing, so managers in the duties are not a real bar
    if (s["managers_excluded"] == "required" and mm == "required") or (s["managers_excluded"] == "duties" and mm in ("required", "duties")):
        codes.append("excl:manages_managers")
    if s["ai_shipped_risky"] and j.get("ai_shipped_required"):
        codes.append("risk:ai_shipped")
    return codes, s["risky_penalty"] * sum(c.startswith("risk:") for c in codes)


def check_screen(j):
    if j.get("mgmt_years") is not None and (not isinstance(j["mgmt_years"], int) or isinstance(j["mgmt_years"], bool) or j["mgmt_years"] < 0):
        return "mgmt_years must be a whole number of years, 0 when the posting states no management minimum"
    if j.get("mgmt_wording") not in (None, *MGMT_WORDING):
        return "mgmt_wording must be managing or leading"
    if j.get("manages_managers") not in (None, *MANAGES_MANAGERS):
        return "manages_managers must be required, duties, either or no"
    if j.get("ai_shipped_required") is not None and not isinstance(j["ai_shipped_required"], bool):
        return "ai_shipped_required must be true or false"
    return None


def band_name(score, cfg):
    for n in ("strong", "good", "moderate", "weak"):
        if score >= cfg["bands"][n]:
            return n
    return "poor"


def check_judgment(j):
    if not isinstance(j, dict) or not j.get("key"):
        return "missing key"
    gates, reasons = j.get("gates") or [], j.get("reasons") or []
    for c in gates + reasons:
        if isinstance(c, str) and SCRIPT_SKILL_CODE.match(c):
            return f"{c} is set by the script from technologies, preferred and core; leave it out"
        if not isinstance(c, str) or not AGENT_CODE.match(c):
            return f"bad reason code {c!r}"
    if any(not c.startswith("gate:") for c in gates):
        return "gates must start with gate:"
    if any(c.startswith("gate:") for c in reasons):
        return "gate codes belong in gates"
    sm = j.get("summary")
    if gates and (not isinstance(sm, str) or not sm.strip()):
        return ('summary is required for a gate you set: the reason in plain words from the posting, such as '
                '"Needs an active security clearance. On-site only." in 30 words or fewer')
    if not gates and (not isinstance(sm, str) or not sm.strip()):
        return 'summary is required for an ungated posting: "Location. FIT: a, b. GAP: c, d." in 30 words or fewer'
    if len(sm.split()) > 30:
        return f"summary is {len(sm.split())} words, limit 30"
    if not gates:
        d = j.get("dims")
        if not isinstance(d, dict) or any(not isinstance(d.get(k), (int, float)) or not 0 <= d[k] <= 100 for k in DIMS):
            return "dims needs technical, experience, alignment, culture, each 0 to 100"
        if not reasons:
            return "reasons needs at least one code for an ungated posting, such as skills:strong, skills:missing:<tech>, align:track or align:domain"
    if j.get("stretch") is not None and not isinstance(j["stretch"], bool):
        return "stretch must be true or false"
    err = check_tech(j) or check_screen(j)
    if err:
        return err
    if j.get("work_mode") not in (None, "remote", "hybrid", "onsite"):
        return "work_mode must be remote, hybrid or onsite"
    return None


def check_tech(j):
    for k in ("technologies", "preferred", "core", "certifications"):
        v = j.get(k, [])
        if not isinstance(v, list) or any(not isinstance(x, str) for x in v):
            return f"{k} must be a list of strings"
    groups = j.get("any_of", [])
    if not isinstance(groups, list) or any(not isinstance(g, list) or len(g) < 2 or any(not isinstance(x, str) for x in g) for g in groups):
        return "any_of must be a list of groups, each a list of two or more technologies the posting accepts one of"
    names = {skill_levels.norm(t) for t in j.get("technologies") or []}
    extra = [x for g in groups for x in g if skill_levels.norm(x) not in names]
    if extra:
        return f"any_of names {extra} that are not in technologies"
    return skill_levels.check_subsets(j.get("technologies") or [], j.get("preferred") or [], j.get("core") or [])


def tech_result(j, cfg):
    """(codes, cap, unrated, frontmatter updates) for the posting's technologies."""
    tech = j.get("technologies") or []
    pref, core = skill_levels.resolve_any_of(tech, j.get("preferred") or [], j.get("core") or [], j.get("any_of") or [], cfg["_levels"])
    codes, cap, unrated = skill_levels.assess(tech, pref, core, cfg["_levels"])
    upd = {"technologies": json.dumps(tech), "tech_preferred": json.dumps(pref), "tech_core": json.dumps(core)}
    return codes, cap, unrated, upd


OPTIONAL_FM = ("summary", "tech_preferred", "tech_core")


def set_fm(block, updates):
    lines = block.splitlines()
    seen = set()
    for i, line in enumerate(lines):
        k = line.partition(":")[0]
        if k in updates:
            lines[i] = f"{k}: {updates[k]}".rstrip()
            seen.add(k)
    for k in OPTIONAL_FM:  # fields older notes lack are added at the end of the block
        if k in updates and k not in seen:
            lines.append(f"{k}: {updates[k]}".rstrip())
            seen.add(k)
    missing = set(updates) - seen
    if missing:
        sys.exit(f"note frontmatter lacks fields: {sorted(missing)}")
    return "\n".join(lines)


def cmd_queue(a):
    cfg = config(a.vault)
    keys = set(a.keys.split(",")) if a.keys else None
    n = 0
    for key, path in find_notes(a.vault).items():
        text, m, fm = read_note(path)
        cv = fm.get("criteria_v")
        done = isinstance(cv, int) or str(cv).isdigit()
        if keys is not None and key not in keys:
            continue
        if done and keys is None and not (a.stale and int(cv) < cfg["_v"]):
            continue
        auto = auto_read(fm, text[m.end():], cfg)
        print(json.dumps({"key": key, "path": str(path.relative_to(a.vault)), "company": fm.get("company"),
                          "title": fm.get("title"), "location": fm.get("location"), "salary": fm.get("salary"),
                          "auto": auto}))
        n += 1
    print(f"queued {n}", file=sys.stderr)


def cmd_apply(a):
    cfg = config(a.vault)
    notes = find_notes(a.vault)
    rejects, done, seen, all_unrated = [], [], set(), set()
    for n, line in enumerate(Path(a.input).read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            j = json.loads(line)
        except json.JSONDecodeError as e:
            rejects.append(f"line {n}: invalid JSON: {e}")
            continue
        err = check_judgment(j)
        if not err and j["key"] in seen:
            err = "duplicate key in input"
        if not err and j["key"] not in notes:
            err = f"no inbox or shortlist note for key {j['key']}"
        if err:
            rejects.append(f"line {n}: {err}")
            continue
        seen.add(j["key"])
        path = notes[j["key"]]
        text, m, fm = read_note(path)
        auto = auto_read(fm, text[m.end():], cfg)
        gates = list(dict.fromkeys((j.get("gates") or []) + auto["gates"]))
        adj, codes = adjustments(auto, j, cfg)
        tcodes, cap, unrated, tupd = tech_result(j, cfg)
        scodes, penalty = screen_result(j, cfg)
        all_unrated.update(unrated)
        reasons = list(dict.fromkeys(gates + (j.get("reasons") or []) + ([] if gates else tcodes + scodes) + codes))
        if not gates and LOW_SCORE in (fm.get("reasons") if isinstance(fm.get("reasons"), list) else []):
            reasons.append(LOW_SCORE)  # the applicant reconsidered a low score; a re-rank keeps that
        excluded = any(c.startswith("excl:") for c in reasons)
        if gates:
            score, dest, status = None, "inbox", "new"
        else:
            raw = sum(cfg["weights"][d] * j["dims"][d] for d in DIMS)
            score = max(0, min(100, round(raw + adj - penalty)))
            if cap:
                score = min(score, cfg["skills"]["core_some_cap"])
            short = (score >= cfg["shortlist_min"] or LOW_SCORE in reasons) and not excluded
            dest, status = ("shortlist", "shortlisted") if short else ("inbox", "new")
        if fm.get("status") in ("picked", "passed", "applied"):
            status = fm["status"]  # the applicant's decision stays
        upd = {"score": "" if score is None else score, "reasons": json.dumps(reasons), "stretch": str(bool(j.get("stretch"))).lower(),
               "certifications": json.dumps(j.get("certifications") or []), "criteria_v": cfg["_v"], "status": status, **tupd}
        if j.get("summary"):  # a gated line carries the gate's reason in plain words; script-only gates may have none
            upd["summary"] = json.dumps(j["summary"].strip(), ensure_ascii=False)
        done.append((j["key"], fm, score, gates, reasons, path, dest, m, text, upd))
    if not a.dry_run:
        verticals = graph_tags.load_verticals(a.vault)
        for key, fm, score, gates, reasons, path, dest, m, text, upd in done:
            new = "---\n" + set_fm(m.group(1), upd) + "\n---\n" + text[m.end():]
            new = graph_tags.retag(new, verticals)
            target = Path(a.vault) / "postings" / dest / path.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(new)
            if target != path:
                path.unlink()
            ledger.update_line(a.vault, key, {"score": score, "reasons": reasons, "criteria_v": cfg["_v"]})
    counts = {}
    for _, _, score, gates, reasons, *_ in done:
        b = "gated" if gates else "excluded" if any(c.startswith("excl:") for c in reasons) else band_name(score, cfg)
        counts[b] = counts.get(b, 0) + 1
    print(("dry run: " if a.dry_run else "") + f"ranked {len(done)}, rejected {len(rejects)}; " +
          ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    for key, fm, score, gates, reasons, path, dest, *_ in sorted(done, key=lambda r: -(r[2] if r[2] is not None else -1))[:15]:
        print(f"  {score if score is not None else '--':>3}  {fm.get('company')} | {fm.get('title')}  [{', '.join(reasons)}]")
    if cfg["company"]["non_tech_bonus"]:
        un = sorted({fm.get("company") for _, fm, *_ in done if company_type(fm.get("company", ""), cfg) == "unclassified"})
        if un:
            print(f"unclassified companies (research, then add to profile/companies.yaml): {', '.join(un)}")
    print_unrated(all_unrated)
    for r in rejects:
        print("rejected " + r, file=sys.stderr)
    sys.exit(2 if rejects else 0)


def print_unrated(unrated):
    if unrated:
        print("technologies profile/skills.yaml does not rate (no gap counted; ask the applicant for a level, then retag): "
              + ", ".join(sorted(unrated, key=str.lower)))


def cmd_retag(a):
    cfg = config(a.vault)
    notes = find_notes(a.vault)
    rejects, done, seen, all_unrated, lifted = [], [], set(), set(), []
    for n, line in enumerate(Path(a.input).read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            j = json.loads(line)
        except json.JSONDecodeError as e:
            rejects.append(f"line {n}: invalid JSON: {e}")
            continue
        err = None if isinstance(j, dict) and j.get("key") else "missing key"
        err = err or check_tech(j)
        if not err and j["key"] in seen:
            err = "duplicate key in input"
        if not err and j["key"] not in notes:
            err = f"no inbox or shortlist note for key {j['key']}"
        if not err:
            text, m, fm = read_note(notes[j["key"]])
            old = fm.get("reasons") if isinstance(fm.get("reasons"), list) else []
            if any(c.startswith("gate:") for c in old):
                err = "gated posting: nothing to retag"
            elif not str(fm.get("score", "")).strip().isdigit():
                err = "posting is not ranked yet: rank it with apply"
        if err:
            rejects.append(f"line {n}: {err}")
            continue
        seen.add(j["key"])
        path = notes[j["key"]]
        tcodes, cap, unrated, tupd = tech_result(j, cfg)
        all_unrated.update(unrated)
        overrides = {c for c in old if c.startswith("override:")}
        tcodes = [c for c in tcodes if "override:" + c[5:] not in overrides]
        late = ("loc:", "pay:", "company:", "override:")  # script codes stay after the judgment codes, as apply writes them
        kept = [c for c in old if not SCRIPT_SKILL_CODE.match(c)]
        reasons = list(dict.fromkeys([c for c in kept if not c.startswith(late)] + tcodes + [c for c in kept if c.startswith(late)]))
        old_score = int(fm["score"])
        score = min(old_score, cfg["skills"]["core_some_cap"]) if cap else old_score
        if not cap and any(c.startswith("skills:core_some:") for c in old) and old_score == cfg["skills"]["core_some_cap"]:
            lifted.append(j["key"])  # the uncapped score is not stored: rank it again with queue --keys and apply
        excluded = any(c.startswith("excl:") for c in reasons)
        short = (score >= cfg["shortlist_min"] or LOW_SCORE in reasons) and not excluded
        dest, status = ("shortlist", "shortlisted") if short else ("inbox", "new")
        if fm.get("status") in ("picked", "passed", "applied"):
            status = fm["status"]
            dest = path.parent.name  # the applicant's decision stays, and so does the note
        upd = {"score": score, "reasons": json.dumps(reasons), "status": status, **tupd}
        done.append((j["key"], fm, old_score, score, old, reasons, path, dest, m, text, upd))
    if not a.dry_run:
        verticals = graph_tags.load_verticals(a.vault)
        for key, fm, old_score, score, old, reasons, path, dest, m, text, upd in done:
            new = graph_tags.retag("---\n" + set_fm(m.group(1), upd) + "\n---\n" + text[m.end():], verticals)
            target = Path(a.vault) / "postings" / dest / path.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(new)
            if target != path:
                path.unlink()
            ledger.update_line(a.vault, key, {"score": score, "reasons": reasons})
    moved = sum(1 for d in done if d[7] != d[6].parent.name)
    capped = sum(1 for d in done if d[3] < d[2])
    newly_excl = sum(1 for d in done if any(c.startswith("excl:") for c in d[5]) and not any(c.startswith("excl:") for c in d[4]))
    print(("dry run: " if a.dry_run else "") + f"retagged {len(done)}, rejected {len(rejects)}; "
          f"capped {capped}, newly excluded {newly_excl}, moved {moved}")
    for key, fm, old_score, score, old, reasons, path, dest, *_ in done:
        gone = [c for c in old if c not in reasons]
        added = [c for c in reasons if c not in old]
        if gone or added or score != old_score:
            print(f"  {old_score}->{score}  {fm.get('company')} | {fm.get('title')}  +{added} -{gone}")
    print_unrated(all_unrated)
    if lifted:
        print("core cap lifted, score was held at the cap; rank again with queue --keys and apply: " + ",".join(lifted))
    for r in rejects:
        print("rejected " + r, file=sys.stderr)
    sys.exit(2 if rejects else 0)


SCREEN_CODE = re.compile(r"^(excl:(mgmt_years|manages_managers)|risk:[a-z_]+)$")


def cmd_rescreen(a):
    """Backfill of the screen fields for postings already ranked. Line: {"key", "mgmt_years", "mgmt_wording",
    "manages_managers", "ai_shipped_required"}. Replaces the screen codes, gives back the old risk: penalty and takes
    the new one at the current screen.risky_penalty, and moves the note between inbox and shortlist to match."""
    cfg = config(a.vault)
    notes = find_notes(a.vault)
    pen = cfg["screen"]["risky_penalty"]
    rejects, done, seen = [], [], set()
    for n, line in enumerate(Path(a.input).read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            j = json.loads(line)
        except json.JSONDecodeError as e:
            rejects.append(f"line {n}: invalid JSON: {e}")
            continue
        err = None if isinstance(j, dict) and j.get("key") else "missing key"
        err = err or check_screen(j)
        if not err and j["key"] in seen:
            err = "duplicate key in input"
        if not err and j["key"] not in notes:
            err = f"no inbox or shortlist note for key {j['key']}"
        if not err:
            text, m, fm = read_note(notes[j["key"]])
            old = fm.get("reasons") if isinstance(fm.get("reasons"), list) else []
            if any(c.startswith("gate:") for c in old):
                err = "gated posting: nothing to screen"
            elif not str(fm.get("score", "")).strip().isdigit():
                err = "posting is not ranked yet: rank it with apply"
        if err:
            rejects.append(f"line {n}: {err}")
            continue
        seen.add(j["key"])
        path = notes[j["key"]]
        scodes, penalty = screen_result(j, cfg)
        overrides = {c for c in old if c.startswith("override:")}
        scodes = [c for c in scodes if "override:" + c[5:] not in overrides]
        kept = [c for c in old if not SCREEN_CODE.match(c)]
        late = ("loc:", "pay:", "company:", "override:")
        reasons = list(dict.fromkeys([c for c in kept if not c.startswith(late)] + scodes + [c for c in kept if c.startswith(late)]))
        old_score = int(fm["score"])
        base = old_score + pen * sum(c.startswith("risk:") for c in old)
        score = max(0, min(100, base - pen * sum(c.startswith("risk:") for c in scodes)))
        if any(c.startswith("skills:core_some:") for c in reasons):
            score = min(score, cfg["skills"]["core_some_cap"])
        excluded = any(c.startswith("excl:") for c in reasons)
        short = (score >= cfg["shortlist_min"] or LOW_SCORE in reasons) and not excluded
        dest, status = ("shortlist", "shortlisted") if short else ("inbox", "new")
        if fm.get("status") in ("picked", "passed", "applied"):
            status = fm["status"]
            dest = path.parent.name  # the applicant's decision stays, and so does the note
        upd = {"score": score, "reasons": json.dumps(reasons), "status": status}
        done.append((j["key"], fm, old_score, score, old, reasons, path, dest, m, text, upd))
    if not a.dry_run:
        verticals = graph_tags.load_verticals(a.vault)
        for key, fm, old_score, score, old, reasons, path, dest, m, text, upd in done:
            new = graph_tags.retag("---\n" + set_fm(m.group(1), upd) + "\n---\n" + text[m.end():], verticals)
            target = Path(a.vault) / "postings" / dest / path.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(new)
            if target != path:
                path.unlink()
            ledger.update_line(a.vault, key, {"score": score, "reasons": reasons})
    moved = sum(1 for d in done if d[7] != d[6].parent.name)
    print(("dry run: " if a.dry_run else "") + f"screened {len(done)}, rejected {len(rejects)}; moved {moved}")
    for key, fm, old_score, score, old, reasons, path, dest, *_ in sorted(done, key=lambda d: -d[2]):
        gone = [c for c in old if c not in reasons]
        added = [c for c in reasons if c not in old]
        if gone or added or score != old_score:
            mv = f"  {path.parent.name}->{dest}" if dest != path.parent.name else ""
            print(f"  {old_score}->{score}{mv}  {fm.get('company')} | {fm.get('title')}  +{added} -{gone}")
    for r in rejects:
        print("rejected " + r, file=sys.stderr)
    sys.exit(2 if rejects else 0)


PAY_CODES = ("pay:above_target", "pay:at_threshold", "pay:near_threshold", "pay:band_short")


def pay_points(code, cfg):
    return {"pay:above_target": cfg["pay"]["bonus_at_target"], "pay:at_threshold": cfg["pay"]["bonus_at_threshold"],
            "pay:near_threshold": cfg["pay"].get("bonus_near_threshold") or 0}.get(code, 0)


def cmd_repay(a):
    """Swap the pay code and its points on ranked notes after the pay settings change. Old points are read at the
    current settings for the old code, so change one pay setting at a time and repay after each."""
    cfg = config(a.vault)
    done = []
    for key, path in find_notes(a.vault).items():
        text, m, fm = read_note(path)
        old = fm.get("reasons") if isinstance(fm.get("reasons"), list) else []
        if any(c.startswith("gate:") for c in old) or not str(fm.get("score", "")).strip().isdigit():
            continue
        auto = auto_read(fm, text[m.end():], cfg)
        if not auto["band"]:
            continue
        _, codes = adjustments(auto, {}, cfg)
        new_code = next((c for c in codes if c in PAY_CODES), None)
        old_code = next((c for c in old if c in PAY_CODES), None)
        if new_code == old_code or (old_code is None and not a.add_missing):
            continue
        old_score = int(fm["score"])
        score = max(0, min(100, old_score - pay_points(old_code, cfg) + pay_points(new_code, cfg)))
        if any(c.startswith("skills:core_some:") for c in old):
            score = min(score, cfg["skills"]["core_some_cap"])
        reasons = [new_code if c == old_code else c for c in old] if old_code else old + [new_code]
        excluded = any(c.startswith("excl:") for c in reasons)
        short = (score >= cfg["shortlist_min"] or LOW_SCORE in reasons) and not excluded
        dest, status = ("shortlist", "shortlisted") if short else ("inbox", "new")
        if fm.get("status") in ("picked", "passed", "applied"):
            status = fm["status"]
            dest = path.parent.name  # the applicant's decision stays, and so does the note
        upd = {"score": score, "reasons": json.dumps(reasons), "status": status}
        done.append((key, fm, old_score, score, old_code, new_code, path, dest, m, text, upd, reasons))
    if not a.dry_run:
        verticals = graph_tags.load_verticals(a.vault)
        for key, fm, old_score, score, oc, nc, path, dest, m, text, upd, reasons in done:
            new = graph_tags.retag("---\n" + set_fm(m.group(1), upd) + "\n---\n" + text[m.end():], verticals)
            target = Path(a.vault) / "postings" / dest / path.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(new)
            if target != path:
                path.unlink()
            ledger.update_line(a.vault, key, {"score": score, "reasons": reasons})
    moved = sum(1 for d in done if d[7] != d[6].parent.name)
    print(("dry run: " if a.dry_run else "") + f"repaid {len(done)}; moved {moved}")
    for key, fm, old_score, score, oc, nc, path, dest, *_ in sorted(done, key=lambda d: -d[3]):
        mv = f"  {path.parent.name}->{dest}" if dest != path.parent.name else ""
        print(f"  {old_score}->{score}{mv}  {fm.get('company')} | {fm.get('title')}  {oc} -> {nc}  [{fm.get('status')}]")


def cmd_reinstate(a):
    """Excluded postings: excl:<rule> becomes override:<rule>. Low-score postings (undecided, ungated, scored under
    shortlist_min, not Excluded): override:low_score is added. Either way the note is shortlisted; the score stays."""
    cfg = config(a.vault)
    notes = find_notes(a.vault)
    state = {d["key"]: d for _, _, d in ledger.read_ledger(Path(a.vault))}
    keys = [k for k in a.keys.split(",") if k]
    for k in keys:  # check everything before writing anything
        if k not in notes or k not in state:
            sys.exit(f"key {k} has no note and ledger line")
        if state[k].get("decision"):
            sys.exit(f"key {k} already has the decision {state[k]['decision']}")
        codes = state[k].get("reasons") or []
        score = state[k].get("score")
        low = (isinstance(score, (int, float)) and score < cfg["shortlist_min"] and LOW_SCORE not in codes
               and not any(c.startswith("gate:") for c in codes))
        if not any(c.startswith("excl:") for c in codes) and not low:
            sys.exit(f"key {k} is neither Excluded nor an ungated low score")
    for k in keys:
        path = notes[k]
        text, m, fm = read_note(path)
        reasons = [("override:" + c[5:]) if c.startswith("excl:") else c for c in state[k]["reasons"]]
        score = state[k].get("score")
        if isinstance(score, (int, float)) and score < cfg["shortlist_min"] and LOW_SCORE not in reasons:
            reasons.append(LOW_SCORE)
        upd = {"reasons": json.dumps(reasons), "status": "shortlisted"}
        target = Path(a.vault) / "postings" / "shortlist" / path.name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("---\n" + set_fm(m.group(1), upd) + "\n---\n" + text[m.end():])
        if target != path:
            path.unlink()
        ledger.update_line(a.vault, k, {"reasons": reasons})
    print(f"reinstated {len(keys)}")


def cmd_pass(a):
    notes = find_notes(a.vault)
    state = {d["key"]: d for _, _, d in ledger.read_ledger(Path(a.vault))}
    keys = [k for k in a.keys.split(",") if k]
    if not keys:
        sys.exit("no keys given")
    for k in keys:  # check everything before writing anything
        if k not in state:
            sys.exit(f"key {k} has no ledger line")
        if state[k].get("decision"):
            sys.exit(f"key {k} already has the decision {state[k]['decision']}")
    for k in keys:
        if k in notes:
            path = notes[k]
            text, m, fm = read_note(path)
            path.write_text("---\n" + set_fm(m.group(1), {"status": "passed"}) + "\n---\n" + text[m.end():])
        ledger.update_line(a.vault, k, {"decision": "passed", "outcome": "closed"} if a.closed else {"decision": "passed"})
    print(f"{'closed' if a.closed else 'passed'} {len(keys)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("queue")
    q.add_argument("--vault", required=True)
    q.add_argument("--stale", action="store_true")
    q.add_argument("--keys")
    p = sub.add_parser("apply")
    p.add_argument("--vault", required=True)
    p.add_argument("--input", required=True)
    p.add_argument("--dry-run", action="store_true")
    t = sub.add_parser("retag")
    t.add_argument("--vault", required=True)
    t.add_argument("--input", required=True)
    t.add_argument("--dry-run", action="store_true")
    sc = sub.add_parser("rescreen")
    sc.add_argument("--vault", required=True)
    sc.add_argument("--input", required=True)
    sc.add_argument("--dry-run", action="store_true")
    rp_ = sub.add_parser("repay")
    rp_.add_argument("--vault", required=True)
    rp_.add_argument("--dry-run", action="store_true")
    rp_.add_argument("--add-missing", action="store_true", help="also give a pay code to ranked notes that have none")
    r = sub.add_parser("reinstate")
    r.add_argument("--vault", required=True)
    r.add_argument("--keys", required=True)
    s = sub.add_parser("pass")
    s.add_argument("--vault", required=True)
    s.add_argument("--keys", required=True)
    s.add_argument("--closed", action="store_true", help="the posting is no longer available: also set ledger outcome closed")
    a = ap.parse_args()
    {"queue": cmd_queue, "apply": cmd_apply, "retag": cmd_retag, "rescreen": cmd_rescreen, "repay": cmd_repay, "reinstate": cmd_reinstate, "pass": cmd_pass}[a.cmd](a)


if __name__ == "__main__":
    main()
