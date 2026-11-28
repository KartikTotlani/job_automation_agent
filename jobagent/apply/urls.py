import re
from urllib.parse import parse_qs, urlparse

SUPPORTED = ("greenhouse", "lever", "ashby")


def apply_target(job: dict, companies: list[dict]) -> dict | None:
    """Direct application URL on the ATS itself (never a search-engine or aggregator page)."""
    src, url = job["source"], job["url"] or ""
    if src == "greenhouse":
        token = next((c["token"] for c in companies
                      if c["ats"] == "greenhouse" and c["name"].lower() == job["company"].lower()), None)
        jid = (parse_qs(urlparse(url).query).get("gh_jid") or [None])[0]
        if not jid:
            m = re.search(r"/jobs/(\d+)", url)
            jid = m.group(1) if m else None
        if token and jid:
            return {"ats": "greenhouse", "token": token, "id": jid,
                    "url": f"https://job-boards.greenhouse.io/{token}/jobs/{jid}"}
    elif src == "lever":
        m = re.match(r"https?://jobs\.lever\.co/([^/]+)/([0-9a-f-]{36})", url)
        if m:
            return {"ats": "lever", "token": m.group(1), "id": m.group(2),
                    "url": f"https://jobs.lever.co/{m.group(1)}/{m.group(2)}/apply"}
    elif src == "ashby":
        m = re.match(r"https?://jobs\.ashbyhq\.com/([^/]+)/([0-9a-f-]{36})", url)
        if m:
            return {"ats": "ashby", "token": m.group(1), "id": m.group(2),
                    "url": f"https://jobs.ashbyhq.com/{m.group(1)}/{m.group(2)}/application"}
    return None
