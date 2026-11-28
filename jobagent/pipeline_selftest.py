"""Offline tests for the feedback loop and the unattended pipeline. Run via: python run.py selftest"""
from pathlib import Path

from .feedback import MIN_SEG, build_report, role_family, seg_adjustment
from .pipeline import schtasks_create_args


def _check(name: str, cond: bool) -> bool:
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    return cond


def run() -> bool:
    ok = True
    ok &= _check("feedback is inert with no successes yet", seg_adjustment(0, 20, 0.0) == 0)
    ok &= _check("feedback is inert for a tiny segment", seg_adjustment(3, MIN_SEG - 1, 0.1) == 0)
    ok &= _check("a strongly converting segment is boosted", seg_adjustment(4, 8, 0.10) > 0)
    ok &= _check("a segment with no replies after many tries is lowered", seg_adjustment(0, 12, 0.10) < 0)
    ok &= _check("adjustment is capped at +/-5", abs(seg_adjustment(10, 10, 0.05)) <= 5 and abs(seg_adjustment(0, 50, 0.9)) <= 5)
    ok &= _check("two lucky replies are smoothed, not trusted blindly", seg_adjustment(2, 5, 0.10) < 5)
    ok &= _check("role families", role_family("Data Engineer") == "Data" and role_family("Agentic AI Engineer") == "AI/ML"
                 and role_family("Security Engineer") == "Security" and role_family("Chef") == "Other")
    apps = [{"country": "India", "family": "AI/ML", "company": "X", "variant": "AI_ENGINEER_V1", "source": "greenhouse",
             "sponsorship": "NOT_REQUIRED", "screen": 1, "interview": 1, "final": 0, "offer": 0}] * 3
    rep = build_report(apps)
    ok &= _check("report renders with funnel and tables", "Application report (3 submitted)" in rep and "By country" in rep)
    args = schtasks_create_args("E:\\x\\run.bat", "08:00")
    ok &= _check("scheduler is every 2 days", "/MO" in args and args[args.index("/MO") + 1] == "2" and "DAILY" in args)
    src = (Path(__file__).parent / "pipeline.py").read_text(encoding="utf-8")
    ok &= _check("the unattended pipeline can never submit",
                 "submit_application" not in src and "submit_all_approved" not in src and "apply.submit" not in src)
    print("\nPIPELINE/FEEDBACK: ALL PASSED" if ok else "\nPIPELINE/FEEDBACK: SOME CHECKS FAILED")
    return ok
