"""Profile checks. Run via: python run.py selftest"""
import tempfile
from pathlib import Path

from .loader import load_profile, normalize, save_profile
from .sample import sample_profile
from .validate import validate_profile

JOB = {"title": "Analytics Engineer", "company": "TestCo", "country": "India", "location": "Bengaluru, India",
       "campaign": "INDIA_PRODUCT", "visa_status": "NOT_REQUIRED", "recommended_cv": "ANALYTICS_V1", "url": "https://example.com/j",
       "match_score": 80, "description": "SQL, Python and Tableau dashboards for a retail team. 2 years of experience."}
BD = {"key_matches": ["sql", "python"], "key_gaps": [], "label": "HIGH PRIORITY", "why": "x", "weakness": "y", "risk": "Low"}
LEAK = ("Kartik", "Totlani", "Ernst", "EY GDS", "Pune", "GDGC", "Quick Heal", "Danalitic", "Snowflake", "Databricks")


def _check(name: str, cond: bool) -> bool:
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    return cond


def _texts(resume: dict) -> str:
    parts = [resume["summary"], *resume["education"], *(str(v) for v in resume["header"].values())]
    for sec in resume["sections"]:
        for ent in sec["entries"]:
            parts.append(ent.get("heading") or "")
            parts += [b["text"] for b in ent["bullets"]]
    for label, items in resume["skills"]:
        parts.append(label + " " + " ".join(items))
    return "\n".join(parts)


def run() -> bool:
    from ..tailor.answers import build_answers
    from ..tailor.builder import build_resume, used_fact_ids
    from ..tailor.guard import audit_resume

    ok = True
    kp = load_profile()
    errs, _warns = validate_profile(kp)
    ok &= _check("the current profile loads and validates with no errors", errs == [])
    for e in errs[:8]:
        print(f"      - {e}")
    ok &= _check("home country is derived from work authorization", kp["identity"].get("home_country") == "India")
    ok &= _check("resume variants carry their own headline and summary", all(
        kp["variants_meta"].get(f, {}).get("headline") for f in kp["resume_variants"]))

    sp = sample_profile()
    errs, _ = validate_profile(sp)
    ok &= _check("the second (fictional) user's profile validates", errs == [])
    for e in errs[:8]:
        print(f"      - {e}")

    r = build_resume(JOB, BD, sp)
    ok &= _check("a resume builds from a different person's profile", r["header"]["name"] == "Asha Rao" and "S-001" in used_fact_ids(r))
    ok &= _check("that resume passes the no-invention audit", audit_resume(r, sp) == [])
    text = _texts(r)
    leaks = [w for w in LEAK if w.lower() in text.lower()]
    ok &= _check("nothing of the original user leaks into it" + (f" (found: {leaks})" if leaks else ""), not leaks)
    ok &= _check("summary uses her own employer and role", "Brightleaf Retail" in r["summary"] and "a Data Analyst" in r["summary"])
    ok &= _check("her variant headline and skill order are used", r["header"]["tagline"].startswith("Data Analyst") and r["skills"][0][0].startswith("Data"))

    ans = {a["key"]: a for a in build_answers(JOB, BD, sp, r)}
    alltext = " ".join(a["answer"] + " " + a["note"] for a in ans.values())
    leaks = [w for w in LEAK if w.lower() in alltext.lower()]
    ok &= _check("answers use her salary and notice period", "INR 9 LPA" in ans["salary"]["answer"] and "Two months" in ans["notice_period"]["answer"])
    ok &= _check("a missing default (leadership) asks her instead of reusing someone else's", ans["leadership"]["needs_human"])
    ok &= _check("nothing of the original user leaks into her answers" + (f" (found: {leaks})" if leaks else ""), not leaks)
    abroad = dict(JOB, country="Germany", location="Berlin", campaign="INTERNATIONAL", visa_status="UNCLEAR")
    ab = {a["key"]: a for a in build_answers(abroad, BD, sp, r)}
    ok &= _check("abroad: sponsorship needed, salary asks her", ab["sponsorship"]["answer"].startswith("Yes") and ab["salary"]["needs_human"])

    bad = sample_profile()
    bad["resume_bullets"]["entries"][0]["bullets"][0]["text"] += " Saved the company 99% of costs."
    ok &= _check("validation blocks an invented metric", any("numbers" in e for e in validate_profile(bad)[0]))
    bad = sample_profile()
    bad["resume_bullets"]["entries"][0]["bullets"][0]["fact"] = "NOPE"
    ok &= _check("validation blocks a bullet with no fact", any("unknown fact" in e for e in validate_profile(bad)[0]))
    bad = sample_profile()
    del bad["positioning"]["role"]
    ok &= _check("validation requires positioning.role", any("positioning.role" in e for e in validate_profile(bad)[0]))
    bad = sample_profile()
    bad["variants_meta"].pop("ML")
    ok &= _check("validation requires per-variant headline/summary", any("variants_meta" in e for e in validate_profile(bad)[0]))
    bad = sample_profile()
    bad["variants_meta"]["ML"]["summary_tail"] += " Increased revenue by 300%."
    ok &= _check("validation blocks invented numbers in summaries", any("summary_tail" in e for e in validate_profile(bad)[0]))

    from ..discovery.pipeline import apply_profile_campaigns
    cfg = {"campaigns": {"OLD": {}}, "companies": [{"name": "X", "campaigns": ["INDIA_PRODUCT", "INTERNATIONAL"]},
                                                 {"name": "Y", "campaigns": ["INTERNATIONAL"]}, {"name": "Z", "campaigns": ["INDIA_PRODUCT"]}]}
    apply_profile_campaigns(cfg, sp["preferences"]["campaigns"])
    ok &= _check("her campaigns replace the default India/international ones",
                 set(cfg["campaigns"]) == {"HOME", "ABROAD"} and cfg["campaigns"]["ABROAD"]["countries"] == ["Germany"]
                 and cfg["campaigns"]["HOME"]["visa"] == "NOT_REQUIRED")
    ok &= _check("starter-list companies map onto her home/abroad campaigns",
                 [c["campaigns"] for c in cfg["companies"]] == [["HOME", "ABROAD"], ["ABROAD"], ["HOME"]])
    bad = sample_profile()
    bad["preferences"]["campaigns"][0]["kind"] = "somewhere"
    ok &= _check("validation checks campaign definitions", any("preferences.campaigns" in e for e in validate_profile(bad)[0]))
    n = normalize({"identity": {"name": "X"}})
    ok &= _check("normalize never injects anyone's personal text", n["positioning"] == {} and n["forbidden_patterns"] == [] and n["default_answers"] == {})
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "profile.yaml"
        save_profile(sp, f)
        back = load_profile(f)
        ok &= _check("profile saves and reloads without loss", back["facts"] == sp["facts"] and back["identity"]["name"] == "Asha Rao")
    try:
        from ..tailor.pdf import fit_and_render
        with tempfile.TemporaryDirectory() as d:
            _final, pages, _fs, _t = fit_and_render(r, Path(d) / "t.pdf")
            ok &= _check("her resume renders as a one-page PDF", pages == 1)
    except ImportError:
        ok &= _check("reportlab installed", False)
    print("\nPROFILE: ALL PASSED" if ok else "\nPROFILE: SOME CHECKS FAILED")
    return ok
