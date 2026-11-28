"""Add companies to track, without editing code.

  python run.py sources                 reads config/my_companies.txt (one company per line) and adds what it can
  python run.py add-company Feedzai     one company by name (auto-detects Greenhouse / Lever / Ashby / Workday)
  python run.py add-company Qualys --url https://www.qualys.com/company/careers     (a company website works too)
  python run.py add-company Mastercard --url https://mastercard.wd1.myworkdayjobs.com/CorporateCareers

Give a job-board link and it is exact. Give a company website or careers page and the tool looks inside the page for
the job system it embeds. Give only a name and it tries common board names, then the company's /careers page."""
import re

import requests
import yaml

from .ats import FETCHERS
from .common import HEADERS, BoardNotFound, FetchError
from .pipeline import AUTO_PATH, CONFIG_DIR, load_config

WATCHLIST = CONFIG_DIR / "my_companies.txt"
_URL_RULES = [
    ("greenhouse", re.compile(r"greenhouse\.io/(?:embed/job_(?:board|app)\?for=)?([A-Za-z0-9_-]+)", re.I)),
    ("lever", re.compile(r"jobs\.lever\.co/([A-Za-z0-9_-]+)", re.I)),
    ("ashby", re.compile(r"jobs\.ashbyhq\.com/([A-Za-z0-9_.%-]+)", re.I)),
]
_WORKDAY = re.compile(r"https?://([a-z0-9-]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Za-z]{2}/)?([^/?#]+)", re.I)
_WORKDAY_ANY = re.compile(r"([a-z0-9-]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Za-z]{2}/)?([A-Za-z0-9_-]+)", re.I)
_HTML_RULES = [
    ("greenhouse", re.compile(r"greenhouse\.io/embed/job_(?:board|app)(?:/js)?\?for=([A-Za-z0-9_-]+)", re.I)),
    ("greenhouse", re.compile(r"(?:boards|job-boards)\.greenhouse\.io/([A-Za-z0-9_-]+)", re.I)),
    ("lever", re.compile(r"jobs\.lever\.co/([A-Za-z0-9_-]+)", re.I)),
    ("lever", re.compile(r"api\.lever\.co/v0/postings/([A-Za-z0-9_-]+)", re.I)),
    ("ashby", re.compile(r"jobs\.ashbyhq\.com/([A-Za-z0-9_.%-]+)", re.I)),
]
_RESERVED = {"embed", "v1", "js", "jobs", "assets", "static", "api", "boards", "www", "job", "docs", "cdn"}
CAMPAIGNS = {"india": ["INDIA_PRODUCT"], "international": ["INTERNATIONAL"], "both": ["INDIA_PRODUCT", "INTERNATIONAL"]}


def parse_source_url(url: str | None):
    """Job-board link -> (ats, token), or None."""
    m = _WORKDAY.search(url or "")
    if m:
        return "workday", f"{m.group(1)}/{m.group(2).lower()}/{m.group(3)}"
    for ats, rx in _URL_RULES:
        m = rx.search(url or "")
        if m and m.group(1).lower() not in _RESERVED:
            return ats, m.group(1)
    return None


def detect_boards(html: str) -> list[tuple[str, str]]:
    """Job boards referenced anywhere in a page's HTML/scripts (embeds, links, API calls). Pure, so it is tested offline."""
    text = (html or "").replace("\\/", "/")
    out: list[tuple[str, str]] = []
    for ats, rx in _HTML_RULES:
        for m in rx.finditer(text):
            tok = m.group(1)
            if tok.lower() in _RESERVED or (ats, tok) in out:
                continue
            out.append((ats, tok))
    for m in _WORKDAY_ANY.finditer(text):
        cand = ("workday", f"{m.group(1)}/{m.group(2).lower()}/{m.group(3)}")
        if cand not in out:
            out.append(cand)
    return out


def _fetch_html(url: str) -> str | None:
    try:
        r = requests.get(url, headers=HEADERS, timeout=(6, 15))
    except requests.RequestException:
        return None
    return r.text[:2_000_000] if r.status_code == 200 else None


def detect_from_site(url: str) -> list[tuple[str, str]]:
    """Looks inside a company website / careers page (and its usual /careers paths) for the job system it uses."""
    first = url if url.startswith("http") else "https://" + url
    pages = [first]
    base = re.match(r"(https?://[^/]+)", first)
    if base:
        for p in ("/careers", "/jobs", "/careers/jobs", "/company/careers"):
            if base.group(1) + p not in pages:
                pages.append(base.group(1) + p)
    for u in pages[:5]:
        html = _fetch_html(u)
        found = detect_boards(html) if html else []
        if found:
            return found
    return []


def slug_guesses(name: str) -> list[str]:
    toks = re.findall(r"[a-z0-9]+", name.lower())
    if not toks:
        return []
    joined = "".join(toks)
    return list(dict.fromkeys([joined, "-".join(toks), joined + "inc", joined + "hq"]))


def _append_auto(entry: dict) -> None:
    existing = []
    if AUTO_PATH.exists():
        with open(AUTO_PATH, encoding="utf-8") as f:
            existing = (yaml.safe_load(f) or {}).get("companies", [])
    if not any(c["ats"] == entry["ats"] and c["token"] == entry["token"] for c in existing):
        existing.append(entry)
    with open(AUTO_PATH, "w", encoding="utf-8") as f:
        yaml.safe_dump({"companies": existing}, f, sort_keys=False)


def _try(cands, name, campaigns, ctype, explicit, known):
    for ats, token in cands:
        if (ats, token) in known:
            return True, f"already tracked as {ats}/{token}"
        try:
            jobs = FETCHERS[ats](token, name)
        except (BoardNotFound, FetchError):
            continue
        if not explicit and not jobs:
            continue
        _append_auto({"name": name, "ats": ats, "token": token, "type": ctype, "campaigns": campaigns})
        sample = f" e.g. {jobs[0].url}" if jobs else ""
        extra = " (Workday: discovery only, you apply manually)" if ats == "workday" else ""
        return True, f"added via {ats}/{token}: {len(jobs)} matching job(s) right now.{sample}{extra}"
    return None


def add_company(name: str, url: str | None = None, campaigns: list[str] | None = None, ctype: str = "PRODUCT"):
    """Returns (ok, message)."""
    campaigns = campaigns or CAMPAIGNS["both"]
    cfg = load_config()["companies"]
    if any(c["name"].lower() == name.lower() for c in cfg):
        return True, "already tracked"
    known = {(c["ats"], c["token"]) for c in cfg}

    if url:
        ps = parse_source_url(url)
        cands = [ps] if ps else detect_from_site(url)
        if not cands:
            return False, "no Greenhouse/Lever/Ashby/Workday job board found on that page (the company may use another system)"
        res = _try(cands, name, campaigns, ctype, True, known)
        return res or (False, "found a job-board link on that page but it returned no data")

    slug = slug_guesses(name)
    res = _try([(a, s) for s in slug for a in ("greenhouse", "lever", "ashby")], name, campaigns, ctype, False, known)
    if res:
        return res
    if slug:   # last resort: the company's own /careers page (verify the sample link it prints!)
        for host in (f"https://www.{slug[0]}.com", f"https://{slug[0]}.com"):
            cands = detect_from_site(host)
            res = _try(cands, name, campaigns, ctype, False, known) if cands else None
            if res:
                return res[0], res[1] + f"  [found via {host}: check the link above is really {name}]"
    return False, ("no public job board found. Paste their careers link after the name "
                   "(a Greenhouse/Lever/Ashby/Workday link, or their company website / careers page).")


def process_watchlist() -> None:
    if not WATCHLIST.exists():
        print(f"{WATCHLIST} not found.")
        return
    added = 0
    for raw in WATCHLIST.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        name = parts[0]
        url = parts[1] if len(parts) > 1 and parts[1] else None
        camp = CAMPAIGNS.get((parts[2] if len(parts) > 2 else "both").lower(), CAMPAIGNS["both"])
        ctype = (parts[3] if len(parts) > 3 and parts[3] else "PRODUCT").upper()
        ok, msg = add_company(name, url, camp, ctype)
        added += 1 if ok and msg.startswith("added") else 0
        print(f"  {'OK ' if ok else '-- '} {name}: {msg}")
    print(f"\n{added} new source(s) added. They are used by the next `python run.py discover`.")
