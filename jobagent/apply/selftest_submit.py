"""Offline tests of the submit gate (no browser, no network). Run via: python run.py selftest"""
import re
from pathlib import Path

from .submit import SUCCESS_RX, gate


def _check(name: str, cond: bool) -> bool:
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    return cond


def run() -> bool:
    ok = True
    here = Path(__file__).resolve()          # any existing file works as a stand-in resume
    good = {"astatus": "READY_TO_SUBMIT", "approved_by_human_at": "2026-10-07T10:00:00+00:00",
            "submitted_at": None, "file_path": str(here)}
    ok &= _check("refused while DRY_RUN=true (the default)", gate(good, True) is not None)
    ok &= _check("allowed only when every condition holds", gate(good, False) is None)
    ok &= _check("refused without explicit human approval", gate({**good, "approved_by_human_at": None}, False) is not None)
    ok &= _check("refused unless a clean fill made it READY_TO_SUBMIT", gate({**good, "astatus": "NEEDS_HUMAN"}, False) is not None)
    ok &= _check("refused when still only TAILORED", gate({**good, "astatus": "TAILORED"}, False) is not None)
    ok &= _check("never submits twice (status)", gate({**good, "astatus": "SUBMITTED"}, False) is not None)
    ok &= _check("never submits twice (timestamp)", gate({**good, "submitted_at": "2026-10-07"}, False) is not None)
    ok &= _check("refused when the resume file is missing", gate({**good, "file_path": "C:/nope/missing.pdf"}, False) is not None)
    ok &= _check("confirmation text recognised", bool(SUCCESS_RX.search("Thank you for applying! We have received your application.")))
    ok &= _check("form text is NOT mistaken for success", not SUCCESS_RX.search("Submit your application below. Apply for this job."))

    pkg = here.parent
    driver_src = (pkg / "driver.py").read_text(encoding="utf-8")
    uses = re.findall(r"SUBMIT_SELECTOR[^\n]*", driver_src)
    ok &= _check("the fill-only driver only COUNTS the submit button, never clicks it",
                 all(".count()" in u for u in uses if "adapters." in u) and "btn.click" not in driver_src)
    sub_src = (pkg / "submit.py").read_text(encoding="utf-8")
    ok &= _check("exactly one Submit click exists in the whole package", sub_src.count("btn.click()") == 1)
    ok &= _check("runner (dry-run fill) cannot submit", "submit_application" not in (pkg / "runner.py").read_text(encoding="utf-8"))
    print("\nSUBMIT GATE: ALL PASSED" if ok else "\nSUBMIT GATE: SOME CHECKS FAILED")
    return ok
