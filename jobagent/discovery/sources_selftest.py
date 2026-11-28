"""Offline tests for company sources and Workday parsing. Run via: python run.py selftest"""
from .ats import _wd_age, parse_workday_detail
from .sources import detect_boards, parse_source_url, slug_guesses


def _check(name: str, cond: bool) -> bool:
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    return cond


def run() -> bool:
    ok = True
    ok &= _check("workday link -> tenant/wd/site",
                 parse_source_url("https://mastercard.wd1.myworkdayjobs.com/en-US/CorporateCareers/job/Pune/x_R1") ==
                 ("workday", "mastercard/wd1/CorporateCareers"))
    ok &= _check("workday link without locale", parse_source_url("https://acme.wd5.myworkdayjobs.com/Careers") == ("workday", "acme/wd5/Careers"))
    ok &= _check("greenhouse board link", parse_source_url("https://boards.greenhouse.io/feedzai") == ("greenhouse", "feedzai"))
    ok &= _check("greenhouse job link", parse_source_url("https://job-boards.greenhouse.io/elastic/jobs/8247206") == ("greenhouse", "elastic"))
    ok &= _check("lever link", parse_source_url("https://jobs.lever.co/cred/abc") == ("lever", "cred"))
    ok &= _check("ashby link", parse_source_url("https://jobs.ashbyhq.com/elevenlabs") == ("ashby", "elevenlabs"))
    ok &= _check("unknown link -> None", parse_source_url("https://example.com/careers") is None)
    ok &= _check("name -> board-token guesses", slug_guesses("Feedzai")[0] == "feedzai" and "feedzaiinc" in slug_guesses("Feedzai"))
    ok &= _check("workday 'Posted Today/Yesterday/3 Days Ago/30+ Days Ago'",
                 [_wd_age(x) for x in ("Posted Today", "Posted Yesterday", "Posted 3 Days Ago", "Posted 30+ Days Ago")] == [0, 1, 3, 60])
    d = {"jobPostingInfo": {"title": "Software Engineer I", "jobReqId": "R123", "location": "Pune, India",
                            "additionalLocations": ["Dublin, Ireland"], "startDate": "2026-10-09",
                            "jobDescription": "<p>Python and SQL</p>", "externalUrl": "https://m.wd1.myworkdayjobs.com/x/job/R123",
                            "country": {"descriptor": "India"}}}
    jp = parse_workday_detail(d, "m", "wd1", "x", "Mastercard")
    ok &= _check("workday detail parsed with exact start date", jp and jp.posted_at.date().isoformat() == "2026-10-09")
    ok &= _check("workday multi-location -> India and Ireland", jp and {"India", "Ireland"} <= set(jp.countries))
    ok &= _check("workday description html stripped", jp and jp.description == "Python and SQL")
    ok &= _check("finds a Greenhouse embed inside a company page",
                 detect_boards('<script src="https://boards.greenhouse.io/embed/job_board/js?for=feedzai"></script>') == [("greenhouse", "feedzai")])
    ok &= _check("finds a Lever link", ("lever", "acme") in detect_boards('<a href="https://jobs.lever.co/acme">Jobs</a>'))
    ok &= _check("finds a Workday board in JSON-escaped HTML",
                 ("workday", "qualys/wd5/Careers") in detect_boards('{"u":"https:\\/\\/qualys.wd5.myworkdayjobs.com\\/en-US\\/Careers"}'))
    ok &= _check("reserved words are not mistaken for company names", detect_boards('x https://boards.greenhouse.io/embed/job_app y') == [])
    print("\nSOURCES: ALL PASSED" if ok else "\nSOURCES: SOME CHECKS FAILED")
    return ok
