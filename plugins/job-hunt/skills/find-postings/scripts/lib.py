"""Shared helpers for find-postings. Standard library plus PyYAML (pip install pyyaml)."""
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pay_band  # noqa: E402

try:
    import yaml
except ImportError:  # fail loudly, no fallback parser
    sys.exit("find-postings needs PyYAML: pip install pyyaml")

USER_AGENT = "job-hunt-find-postings/0.1"
REQUIRED = ("source", "url", "company", "title", "text")
STOP_REASONS = ("no_more_pages", "page_limit", "blocked", "error")


class Blocked(Exception):
    """The host refused us: proxy allowlist, 401, 403 or 429."""


class FetchError(Exception):
    pass


def load_yaml(vault, rel):
    p = Path(vault) / rel
    if not p.is_file():
        sys.exit(f"missing vault file: {p}")
    data = yaml.safe_load(p.read_text()) or {}
    if not isinstance(data, dict):
        sys.exit(f"{p} must be a YAML mapping")
    return data


def strip_html(s):
    s = html.unescape(s or "")
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h[1-6]>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    return re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t]+", " ", s)).strip()


def _fixture_path(url, body):
    key = re.sub(r"[^A-Za-z0-9]+", "_", url.split("://", 1)[-1]).strip("_")
    if body is not None:
        key += "__post"
    return Path(os.environ["JOBHUNT_FIXTURES"]) / f"{key}.json"


def fetch_json(url, headers=None, body=None, timeout=30):
    """GET, or POST when body is given. JOBHUNT_FIXTURES=<dir> reads canned files instead
    (tests only; the run report is still written the same way)."""
    if os.environ.get("JOBHUNT_FIXTURES"):
        fp = _fixture_path(url, body)
        if not fp.is_file():
            raise FetchError(f"no fixture for {url}: expected {fp.name}")
        return json.loads(fp.read_text())
    h = {"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 407, 429):
            raise Blocked(f"HTTP {e.code} from {url}")
        raise FetchError(f"HTTP {e.code} from {url}")
    except urllib.error.URLError as e:
        raise FetchError(f"{url}: {e.reason}")
    except json.JSONDecodeError:
        raise FetchError(f"{url}: response was not JSON")


def posting(source, url, company, title, text, **extra):
    """Build one contract line. Optional keys: location, remote, posted, salary, pay_min, pay_max."""
    out = {"source": source, "url": url or "", "company": company or "",
           "title": title or "", "text": text or ""}
    out.update({k: v for k, v in extra.items() if v not in (None, "")})
    if not out.get("salary") and out.get("pay_max"):  # numbers only, as Lever and JSearch give: keep a salary string too
        try:
            if float(out["pay_max"]) >= 20000:  # annual only; an hourly figure stays out of salary
                out["salary"] = pay_band.money(out.get("pay_min") or out["pay_max"], out["pay_max"])
        except (TypeError, ValueError):
            pass
    return out


def report(run_id, portal, query, pages, results, stop_reason, **extra):
    assert stop_reason in STOP_REASONS, stop_reason
    line = {"run_id": run_id, "ts": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "portal": portal, "query": query, "pages": pages, "results": results,
            "stop_reason": stop_reason}
    line.update(extra)
    return line


def parse_date(s):
    if not s:
        return None
    s = str(s).strip()
    try:
        if s.isdigit():  # epoch ms or s
            n = int(s)
            return dt.datetime.fromtimestamp(n / 1000 if n > 1e11 else n, dt.timezone.utc).date()
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).date()
    except ValueError:
        return None
