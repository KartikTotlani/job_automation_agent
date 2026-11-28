"""Offline self-test of filters and scoring. Run via: python run.py selftest"""
from datetime import datetime, timedelta, timezone

from .. import kb as kbmod
from . import rules as R
from .engine import score_job

NOW = datetime.now(timezone.utc)


def _check(name: str, cond: bool) -> bool:
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    return cond


def _job(title, desc, campaign="INDIA_PRODUCT", country="India", visa="NOT_REQUIRED", days=1, loc="Pune", ctype="SAAS", company="TestCo"):
    return {"title": title, "description": desc, "campaign": campaign, "country": country, "visa_status": visa,
            "posted_at": (NOW - timedelta(days=days)).isoformat(), "location": loc, "company_type": ctype, "company": company}


def run() -> bool:
    kb = kbmod.load_yaml()
    ok = True
    good = score_job(_job("Data Engineer", "2 years of experience with Python, SQL, Snowflake, Databricks, PySpark, "
                          "Azure and ETL pipelines. Build data pipelines and dashboards for enterprise clients."), kb, NOW)
    ok &= _check("good India data engineer role is scored", good["decision"] == "SCORE")
    ok &= _check("good role >= 80", good.get("score", 0) >= 80)
    ok &= _check("data engineer picks DATA_ENGINEER CV", good.get("recommended_cv") == "DATA_ENGINEER_V1")
    ok &= _check("why cites verified fact ids", any(fid in good.get("why", "") for fid in ("EY-001", "EY-002")))

    ok &= _check("senior title rejected", score_job(_job("Senior Data Engineer", "x"), kb, NOW)["reject_reason"] == "seniority_title")
    ok &= _check("internship rejected", score_job(_job("AI Engineer, Internship", "x"), kb, NOW)["reject_reason"] == "internship")
    ok &= _check("'Software Engineer 3' treated as senior", score_job(_job("Software Engineer 3, Server", "Python"), kb, NOW)["reject_reason"] == "seniority_title")
    ok &= _check("'Software Engineer II' still allowed", score_job(_job("Software Engineer II", "Python data pipelines, SQL, Spark, ETL"), kb, NOW)["decision"] == "SCORE")
    ok &= _check("frontend engineer is off-target", score_job(_job("Frontend Software Engineer", "TypeScript React AI agents"), kb, NOW)["reject_reason"] == "unrelated_role")
    ok &= _check("DevOps Engineer is accepted as a cloud-adjacent role", score_job(_job("DevOps Engineer", "Azure, AWS, Python, Git. 1 year of experience."), kb, NOW)["decision"] == "SCORE")
    ok &= _check("no empty pattern: random title still unrelated", score_job(_job("Pastry Chef", "x"), kb, NOW)["reject_reason"] == "unrelated_role")
    ok &= _check("sales role unrelated", score_job(_job("Account Executive", "x"), kb, NOW)["reject_reason"] == "unrelated_role")
    ok &= _check("Sales Compensation Analyst is NOT mistaken for analyst tier", score_job(_job("Sales Compensation Analyst", "x"), kb, NOW)["reject_reason"] == "unrelated_role")
    ok &= _check("5+ years rejected", score_job(_job("Data Engineer", "5+ years of experience required"), kb, NOW)["reject_reason"] == "experience_4plus")
    ok &= _check("3 years still scored (selective)", score_job(_job("Data Engineer", "3+ years of experience with Python and SQL"), kb, NOW)["decision"] == "SCORE")
    ok &= _check("Data Analyst not auto-rejected", score_job(_job("Data Analyst", "SQL and Power BI dashboards, 1 year experience"), kb, NOW)["decision"] == "SCORE")
    ok &= _check("PhD required rejected", score_job(_job("AI Engineer", "PhD required in machine learning"), kb, NOW)["reject_reason"] == "degree_required")
    ok &= _check("PhD preferred NOT rejected", score_job(_job("AI Engineer", "PhD preferred. Python and LLM experience, 1 year"), kb, NOW)["decision"] == "SCORE")
    ok &= _check("clearance rejected", score_job(_job("Data Engineer", "Must hold active security clearance"), kb, NOW)["reject_reason"] == "citizenship_or_clearance")

    intl = dict(campaign="INTERNATIONAL", country="Ireland", visa="UNCLEAR", loc="Dublin")
    ok &= _check("'no sponsorship' rejected abroad", score_job(_job("Data Engineer", "We are unable to offer visa sponsorship.", **intl), kb, NOW)["reject_reason"] == "no_sponsorship")
    v = score_job(_job("Data Engineer", "Python, SQL, Snowflake. Visa sponsorship is available for the right candidate.", **intl), kb, NOW)
    ok &= _check("explicit sponsorship -> VERIFIED", v.get("visa_status") == "VERIFIED")
    u = score_job(_job("Data Engineer", "Python, SQL, Snowflake.", **intl), kb, NOW)
    ok &= _check("silent posting -> UNCLEAR (never VERIFIED)", u.get("visa_status") == "UNCLEAR")
    ok &= _check("verified scores higher than unclear", v["score"] > u["score"])
    ok &= _check("weakness flags unclear sponsorship", "Sponsorship not stated" in u["weakness"])

    ok &= _check("min_years parses ranges", R.min_years("2-4 years of professional experience") == 2)
    ok &= _check("min_years ignores non-experience", R.min_years("founded 12 years ago") is None)
    ok &= _check("label thresholds", [R.label_for(x) for x in (95, 85, 75, 65, 40)] ==
                 ["APPLY IMMEDIATELY", "HIGH PRIORITY", "APPLY IF LOW FRICTION", "WATCHLIST", "DO NOT APPLY"])
    # ---- a different person: roles, skills, experience level and city come from HER profile ----
    from ..profile.sample import sample_profile
    from ..profile.validate import validate_profile
    sp = sample_profile()
    a = score_job(_job("Analytics Engineer", "SQL and Tableau dashboards. 2 years of experience.", loc="Bengaluru"), sp, NOW)
    ok &= _check("another user's own roles are used (analytics engineer is scored)", a["decision"] == "SCORE")
    ok &= _check("her skills count as matches", {"sql", "tableau"} <= set(a.get("key_matches", [])))
    ok &= _check("experience is judged against HER level (2 yrs asked, 2 yrs held = full points)", a["points"]["experience"] == 20)
    ok &= _check("her home city earns her location points", a["points"]["location"] == 5)
    b = score_job(_job("Analytics Engineer", "SQL, Tableau and Kubernetes. 2 years of experience.", loc="Bengaluru"), sp, NOW)
    ok &= _check("a skill she lacks shows as a gap", "kubernetes" in b.get("key_gaps", []))
    ok &= _check("a role outside HER list is unrelated (AI engineer)", score_job(_job("AI Engineer", "Python and LLMs"), sp, NOW)["reject_reason"] == "unrelated_role")
    ok &= _check("her bonuses are switched off (no consulting/research bonus)", a["bonuses"] == {})
    noprefs = sample_profile()
    noprefs.pop("preferences")
    ok &= _check("a profile with no preferences matches nothing instead of borrowing someone else's",
                 score_job(_job("Data Engineer", "Python SQL"), noprefs, NOW)["reject_reason"] == "unrelated_role")
    ok &= _check("and profile validation says why", any("preferences.roles.tier1" in e for e in validate_profile(noprefs)[0]))
    kb2 = kbmod.load_yaml()
    again = score_job(_job("Data Engineer", "2 years of experience with Python, SQL, Snowflake, Databricks, PySpark, Azure and ETL pipelines."), kb2, NOW)
    ok &= _check("switching back to the original user restores their rules", again["decision"] == "SCORE" and again["points"]["experience"] == 17)
    print("\nSCORING: ALL PASSED" if ok else "\nSCORING: SOME CHECKS FAILED")
    return ok
