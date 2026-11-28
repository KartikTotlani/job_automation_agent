"""Offline self-test of the tailoring engine. Run via: python run.py selftest"""
import copy
import tempfile
from pathlib import Path

from .. import kb as kbmod
from .answers import build_answers, match_question
from .builder import build_resume, load_bullets, used_fact_ids
from .guard import audit_resume
from .pdf import fit_and_render


def _check(name: str, cond: bool) -> bool:
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    return cond


JOB = {"title": "Data Engineer", "company": "TestCo", "country": "India", "location": "Pune", "campaign": "INDIA_PRODUCT",
       "visa_status": "NOT_REQUIRED", "recommended_cv": "DATA_ENGINEER_V1", "url": "https://example.com/j", "match_score": 88,
       "description": "Snowflake, Databricks, PySpark, Azure Data Factory, ETL, CDC and Power BI. 2 years of experience."}
BD = {"key_matches": ["snowflake", "databricks", "pyspark/spark"], "key_gaps": ["kafka"], "label": "HIGH PRIORITY",
      "why": "x", "weakness": "y", "risk": "Low", "evidence_fact_ids": ["EY-001"]}


def run() -> bool:
    ok = True
    kb = kbmod.load_yaml()
    cfg = load_bullets()

    r = build_resume(JOB, BD, kb, cfg)
    ok &= _check("resume audit passes on untouched bullets", audit_resume(r, kb) == [])
    ok &= _check("EY-001 (Snowflake/ADF/Databricks) is used for a data engineer job", "EY-001" in used_fact_ids(r))
    ok &= _check("summary uses the allowed experience wording",
                 kb["identity"]["allowed_experience_wording"] in r["summary"])
    ok &= _check("summary never claims 2+ years full-time", "full-time" not in r["summary"].lower())
    ok &= _check("data engineer skills lead with Data Engineering", r["skills"][0][0].startswith("Data Engineering"))

    sec_job = dict(JOB, title="AI Security Engineer", recommended_cv="AI_SECURITY_V1",
                   description="Prompt injection, LLM security, threat intelligence.")
    r2 = build_resume(sec_job, BD, kb, cfg)
    ok &= _check("AI security variant leads skills with Cybersecurity", r2["skills"][0][0] == "Cybersecurity")
    ok &= _check("AI security variant uses GenSec (DAN-001)", "DAN-001" in used_fact_ids(r2))

    bad = copy.deepcopy(r)
    bad["sections"][0]["entries"][0]["bullets"][0]["text"] += " Saved the company 99% of costs."
    ok &= _check("audit catches an invented metric", len(audit_resume(bad, kb)) > 0)
    bad2 = copy.deepcopy(r)
    bad2["sections"][0]["entries"][0]["bullets"][0]["fact_id"] = "NOPE-999"
    ok &= _check("audit catches a bullet with no valid fact", len(audit_resume(bad2, kb)) > 0)
    bad3 = copy.deepcopy(r)
    bad3["summary"] = "Data Analyst with 2+ years full-time experience."
    ok &= _check("audit catches forbidden positioning/claims", len(audit_resume(bad3, kb)) > 0)

    try:
        with tempfile.TemporaryDirectory() as d:
            final, pages, fs, trimmed = fit_and_render(r, Path(d) / "t.pdf")
            ok &= _check(f"PDF fits on one page ({fs}pt, {trimmed} trimmed)", pages == 1)
            ok &= _check("PDF re-audits clean after trimming", audit_resume(final, kb) == [])
            ok &= _check("every EXPERIENCE entry still has a bullet",
                         all(e["bullets"] for s in final["sections"] if s["kind"] == "experience" for e in s["entries"]))
            data = (Path(d) / "t.pdf").read_bytes()
            ok &= _check("PDF has clickable LinkedIn link", b"https://www.linkedin.com/in/kartik-totlani" in data)
            ok &= _check("PDF has clickable GitHub link", b"https://github.com/KartikTotlani" in data)
            ok &= _check("PDF has clickable email link", b"mailto:totlanikartik@gmail.com" in data)
            ok &= _check("PDF has clickable DOI link", b"https://doi.org/10.1109/ICICI68773.2026.11580778" in data)
    except ImportError:
        ok &= _check("reportlab installed (run: python -m pip install -r requirements.txt)", False)

    ans = {a["key"]: a for a in build_answers(JOB, BD, kb, r)}
    ok &= _check("India salary answered from your fact", "12 LPA" in ans["salary"]["answer"] and not ans["salary"]["needs_human"])
    ok &= _check("India: no sponsorship needed", ans["sponsorship"]["answer"].startswith("No"))
    ok &= _check("notice period is one month", "month" in ans["notice_period"]["answer"].lower())
    ok &= _check("technical challenge always needs your input", ans["technical_challenge"]["needs_human"])
    intl = dict(JOB, country="Ireland", location="Dublin", campaign="INTERNATIONAL", visa_status="UNCLEAR")
    ia = {a["key"]: a for a in build_answers(intl, BD, kb, r)}
    ok &= _check("international salary needs your input (never guessed)", ia["salary"]["needs_human"])
    ok &= _check("international: sponsorship required", ia["sponsorship"]["answer"].startswith("Yes"))
    ok &= _check("international: not authorized to work", ia["work_authorization"]["answer"].startswith("No"))

    ok &= _check("protected question flagged", match_question("What is your gender?") == "PROTECTED")
    ok &= _check("'language'/'manage' not mistaken for protected", match_question("Which programming language do you manage?") != "PROTECTED")
    ok &= _check("form question mapped", match_question("What is your notice period?") == "notice_period")
    print("\nTAILOR: ALL PASSED" if ok else "\nTAILOR: SOME CHECKS FAILED")
    return ok
