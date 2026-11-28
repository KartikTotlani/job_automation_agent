"""Offline self-test: parsers and filters run against sample records shaped like the real ATS responses.
Run with: python run.py selftest   (no network needed)"""
from datetime import datetime, timedelta, timezone

from .ats import parse_ashby, parse_greenhouse, parse_lever
from .countries import infer_countries
from .pipeline import evaluate

NOW = datetime.now(timezone.utc)
CFG_IN = {"countries": ["India"], "max_age_days": 3, "visa": "NOT_REQUIRED"}
CFG_INTL = {"countries": ["UAE", "Ireland", "UK", "Germany", "Netherlands"], "max_age_days": 5, "visa": "UNCLEAR"}


def _check(name: str, cond: bool) -> bool:
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    return cond


def run() -> bool:
    ok = True
    # country inference
    ok &= _check("Bengaluru -> India", infer_countries("Bengaluru, Karnataka, India") == ["India"])
    ok &= _check("multi-location picks any match", "UK" in infer_countries("New York, New York, United States; London, UK"))
    ok &= _check("Remote alone -> no country", infer_countries("Remote") == [])
    ok &= _check("Dublin -> Ireland", infer_countries("Dublin") == ["Ireland"])

    iso = lambda days: (NOW - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S-04:00")

    # greenhouse
    gh = {"jobs": [
        {"id": 1, "title": "Senior Software Engineer", "location": {"name": "Bengaluru, Karnataka, India"},
         "absolute_url": "https://job-boards.greenhouse.io/x/jobs/1", "first_published": iso(1), "content": "&lt;p&gt;Python&lt;/p&gt;"},
        {"id": 2, "title": "Old Role", "location": {"name": "Bengaluru, Karnataka, India"},
         "absolute_url": "https://job-boards.greenhouse.io/x/jobs/2", "first_published": iso(30), "content": ""},
        {"id": 3, "title": "No Date", "location": {"name": "Bengaluru, India"}, "absolute_url": "u", "content": ""},
    ]}
    jobs = parse_greenhouse(gh, "x", "TestCo")
    ok &= _check("greenhouse parsed 3", len(jobs) == 3)
    ok &= _check("greenhouse html stripped", jobs[0].description == "Python")
    ok &= _check("fresh India job accepted", evaluate(jobs[0], CFG_IN, NOW)[0] == "India")
    ok &= _check("30-day-old job rejected", evaluate(jobs[1], CFG_IN, NOW)[1] == "stale")
    ok &= _check("missing date never trusted", evaluate(jobs[2], CFG_IN, NOW)[1] == "no_posted_date")
    ok &= _check("India job rejected by INTERNATIONAL", evaluate(jobs[0], CFG_INTL, NOW)[1] == "wrong_country")

    # lever
    lv = [{"id": "abc", "text": "Data Engineer", "categories": {"location": "hyderabad", "allLocations": ["hyderabad"]},
           "country": "IN", "createdAt": int((NOW - timedelta(days=2)).timestamp() * 1000),
           "hostedUrl": "https://jobs.lever.co/x/abc", "descriptionPlain": "Spark", "lists": [{"text": "Req", "content": "<li>SQL</li>"}]}]
    j = parse_lever(lv, "x", "TestCo")[0]
    ok &= _check("lever India + 2 days old accepted", evaluate(j, CFG_IN, NOW)[0] == "India")
    ok &= _check("lever lists included", "SQL" in j.description)

    # ashby
    ab = {"jobs": [{"id": "z", "title": "AI Engineer", "location": "Remote - European Union", "isListed": True, "isRemote": True,
                    "publishedAt": (NOW - timedelta(days=1)).isoformat(), "jobUrl": "https://jobs.ashbyhq.com/x/z",
                    "address": {"postalAddress": {"addressCountry": "European Union"}},
                    "secondaryLocations": [{"location": "Ireland", "address": {"postalAddress": {"addressCountry": "Ireland"}}},
                                           {"location": "Berlin", "address": {"postalAddress": {"addressCountry": "Germany"}}}],
                    "descriptionPlain": "LLMs"},
                   {"id": "h", "title": "Hidden", "location": "Dublin", "isListed": False, "publishedAt": NOW.isoformat(), "jobUrl": "u"}]}
    jobs = parse_ashby(ab, "x", "TestCo")
    ok &= _check("ashby unlisted job dropped", len(jobs) == 1)
    ok &= _check("ashby secondary locations -> Ireland/Germany", {"Ireland", "Germany"} <= set(jobs[0].countries))
    ok &= _check("ashby accepted for INTERNATIONAL", evaluate(jobs[0], CFG_INTL, NOW)[0] is not None)

    print("\nALL PASSED" if ok else "\nSOME CHECKS FAILED")
    return ok
