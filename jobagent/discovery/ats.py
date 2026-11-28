"""Public ATS job-board JSON endpoints. Field names verified against live responses (Oct 2026):
 - Greenhouse: id, title, location.name, absolute_url, first_published, updated_at, content (escaped HTML)
 - Lever:      id, text, categories.{location,allLocations}, country, createdAt (ms), hostedUrl, descriptionPlain, lists[]
 - Ashby:      id, title, location, secondaryLocations[], address, publishedAt, isListed, isRemote, jobUrl, descriptionPlain
"""
import re
from datetime import datetime, timezone

from .common import BoardNotFound, FetchError, get_json, parse_iso, post_json, strip_html
from .countries import ISO, infer_countries
from .models import JobPosting


# ---------------- Greenhouse ----------------
def parse_greenhouse(data: dict, token: str, company: str) -> list[JobPosting]:
    out = []
    for j in data.get("jobs", []):
        loc = (j.get("location") or {}).get("name") or ""
        out.append(JobPosting(
            source="greenhouse", token=token, company=company, native_id=str(j["id"]),
            title=(j.get("title") or "").strip(), location=loc, url=j.get("absolute_url") or "",
            posted_at=parse_iso(j.get("first_published") or j.get("updated_at")),
            description=strip_html(j.get("content")),
            countries=infer_countries(loc), is_remote="remote" in loc.lower(),
        ))
    return out


def fetch_greenhouse(token: str, company: str) -> list[JobPosting]:
    # Listing without content is light and works for every board (content=true 404s on some, e.g. Postman,
    # and is huge on others). Descriptions are fetched per job only for fresh, relevant, new jobs.
    data = get_json(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs", {"content": "false"})
    return parse_greenhouse(data, token, company)


def enrich_greenhouse(p: JobPosting) -> None:
    """Fill p.description from the per-job endpoint. Silent on failure (job is then scored on title only)."""
    try:
        d = get_json(f"https://boards-api.greenhouse.io/v1/boards/{p.token}/jobs/{p.native_id}")
        p.description = strip_html(d.get("content"))
    except FetchError:
        pass


# ---------------- Lever ----------------
def parse_lever(data: list, token: str, company: str) -> list[JobPosting]:
    out = []
    for p in data:
        cats = p.get("categories") or {}
        locs = cats.get("allLocations") or ([cats["location"]] if cats.get("location") else [])
        loc = "; ".join(locs)
        countries = infer_countries(loc)
        iso = ISO.get((p.get("country") or "").upper())
        if iso and iso not in countries:
            countries.append(iso)
        created = p.get("createdAt")
        posted = datetime.fromtimestamp(created / 1000, tz=timezone.utc) if created else None
        parts = [p.get("descriptionPlain") or strip_html(p.get("description"))]
        for lst in p.get("lists") or []:
            parts.append(f"{lst.get('text', '')}\n{strip_html(lst.get('content'))}")
        parts.append(p.get("additionalPlain") or "")
        out.append(JobPosting(
            source="lever", token=token, company=company, native_id=str(p["id"]),
            title=(p.get("text") or "").strip(), location=loc, url=p.get("hostedUrl") or "",
            posted_at=posted, description="\n\n".join(x for x in parts if x).strip(),
            countries=countries, is_remote=(p.get("workplaceType") == "remote"),
        ))
    return out


def fetch_lever(token: str, company: str) -> list[JobPosting]:
    data = get_json(f"https://api.lever.co/v0/postings/{token}", {"mode": "json"})
    if not isinstance(data, list):
        return []
    return parse_lever(data, token, company)


# ---------------- Ashby ----------------
def _ashby_country(addr: dict | None) -> str:
    return (((addr or {}).get("postalAddress")) or {}).get("addressCountry") or ""


def parse_ashby(data: dict, token: str, company: str) -> list[JobPosting]:
    out = []
    for j in data.get("jobs", []):
        if j.get("isListed") is False:
            continue
        primary = j.get("location") or ""
        parts = [primary, _ashby_country(j.get("address"))]
        for s in j.get("secondaryLocations") or []:
            parts += [s.get("location") or "", _ashby_country(s.get("address"))]
        seen, uniq = set(), []
        for x in parts:
            if x and x not in seen:
                seen.add(x)
                uniq.append(x)
        out.append(JobPosting(
            source="ashby", token=token, company=company, native_id=str(j["id"]),
            title=(j.get("title") or "").strip(), location=primary, url=j.get("jobUrl") or "",
            posted_at=parse_iso(j.get("publishedAt")),
            description=j.get("descriptionPlain") or strip_html(j.get("descriptionHtml")),
            countries=infer_countries("; ".join(uniq)), is_remote=bool(j.get("isRemote")),
        ))
    return out


def fetch_ashby(token: str, company: str) -> list[JobPosting]:
    data = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{token}", {"includeCompensation": "false"})
    return parse_ashby(data, token, company)


# ---------------- Workday ----------------
# Public 'cxs' endpoints. Discovery only: applying on Workday needs an account/login, so those applications stay manual
# (the dashboard still tailors the resume and answers for them). Token format: tenant/wdN/site, e.g. mastercard/wd1/CorporateCareers
def _wd_age(text: str | None):
    """Workday's list only says 'Posted Today / Yesterday / N Days Ago / 30+ Days Ago'."""
    t = (text or "").lower()
    if "today" in t:
        return 0
    if "yesterday" in t:
        return 1
    m = re.search(r"(\d+)\+?\s*days?", t)
    if m:
        return int(m.group(1)) + (30 if "+" in t else 0)
    return None


def parse_workday_detail(detail: dict, tenant: str, wd: str, site: str, company: str):
    info = (detail or {}).get("jobPostingInfo") or {}
    title = (info.get("title") or "").strip()
    if not title:
        return None
    locs = [info.get("location") or ""] + list(info.get("additionalLocations") or [])
    country = ((info.get("country") or {}).get("descriptor")) or ""
    text = "; ".join(x for x in locs + [country] if x)
    start = info.get("startDate") or ""
    posted = parse_iso(start + "T00:00:00+00:00") if len(start) == 10 else parse_iso(start)
    url = info.get("externalUrl") or f"https://{tenant}.{wd}.myworkdayjobs.com/en-US/{site}"
    return JobPosting(source="workday", token=f"{tenant}/{wd}/{site}", company=company,
                      native_id=str(info.get("jobReqId") or info.get("id") or title), title=title,
                      location=(locs[0] if locs else ""), url=url, posted_at=posted,
                      description=strip_html(info.get("jobDescription")), countries=infer_countries(text),
                      is_remote="remote" in text.lower())


def fetch_workday(token: str, company: str) -> list[JobPosting]:
    parts = token.split("/")
    if len(parts) != 3:
        raise FetchError("workday token must look like tenant/wd1/site")
    tenant, wd, site = parts
    api = f"https://{tenant}.{wd}.myworkdayjobs.com/wday/cxs/{tenant}/{site}"
    from ..scoring import rules as R
    out, offset = [], 0
    while offset < 400:
        data = post_json(f"{api}/jobs", {"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": ""})
        posts = data.get("jobPostings") or []
        if not posts:
            break
        for p in posts:
            age, title, path = _wd_age(p.get("postedOn")), p.get("title") or "", p.get("externalPath")
            if age is None or age > 6 or not path:
                continue
            if not R.title_passes(title):
                continue
            try:
                detail = get_json(f"{api}{path}")
            except FetchError:
                continue
            jp = parse_workday_detail(detail, tenant, wd, site, company)
            if jp:
                out.append(jp)
        offset += 20
    return out


FETCHERS = {"greenhouse": fetch_greenhouse, "lever": fetch_lever, "ashby": fetch_ashby, "workday": fetch_workday}
