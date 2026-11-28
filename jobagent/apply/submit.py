"""Phase 8: the human-approved submit.

An application is submitted ONLY when ALL of these hold (see gate()):
  1. DRY_RUN=false in .env (the default is true, so nothing can be submitted until you turn it off),
  2. the application is READY_TO_SUBMIT (a clean dry-run fill exists),
  3. you approved THAT application (approved_by_human_at, set by the dashboard SUBMIT / Approve buttons),
  4. it has not been submitted before, and the tailored resume file exists.
Then the form is re-filled from scratch, re-checked (any blocker or empty required field aborts WITHOUT clicking),
and Submit is clicked exactly once. There is no automatic retry: an unconfirmed submit is left for you to check.
No CAPTCHA solving or verification-code bypass: in a visible browser a human completes those."""
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from .. import db, kb as kbmod
from ..config import settings
from ..discovery.pipeline import load_config
from . import adapters
from .fields import build_context
from .runner import _answers_for, _labels_for

SUCCESS_RX = re.compile(r"thank you for (applying|your application|your interest)|application (has been )?(submitted|received)|"
                        r"we('ve| have) received your application|successfully submitted|thanks for applying", re.I)
CODE_RX = re.compile(r"security code|verification code|enter the code|one[- ]time (code|passcode)", re.I)
SUCCESS_URL_RX = re.compile(r"/(confirmation|thanks|thank-you|submitted)\b", re.I)


def gate(row: dict, dry_run: bool) -> str | None:
    """Returns the reason submission is refused, or None when it is allowed. Pure, so it is unit-tested."""
    if dry_run:
        return "DRY_RUN=true in .env: automatic submission is OFF"
    if row.get("submitted_at") or row.get("astatus") == "SUBMITTED":
        return "already submitted"
    if row.get("astatus") != "READY_TO_SUBMIT":
        return f"status is {row.get('astatus')}, not READY_TO_SUBMIT: run a clean dry-run fill first"
    if not row.get("approved_by_human_at"):
        return "no explicit human approval recorded for this application"
    if not row.get("file_path") or not Path(row["file_path"]).exists():
        return "tailored resume file is missing"
    return None


def _load(app_id: int) -> dict | None:
    with db.session() as conn:
        r = conn.execute(
            """SELECT a.application_id AS aid, a.status AS astatus, a.submitted_at, a.approved_by_human_at, j.*, t.file_path
               FROM applications a JOIN jobs j ON j.job_id = a.job_id
               LEFT JOIN tailored_resumes t ON t.tailored_id = a.tailored_id WHERE a.application_id=?""",
            (app_id,)).fetchone()
    return dict(r) if r else None


def _still_approved(app_id: int) -> bool:
    with db.session() as conn:
        r = conn.execute("SELECT approved_by_human_at, submitted_at FROM applications WHERE application_id=?", (app_id,)).fetchone()
    return bool(r and r["approved_by_human_at"] and not r["submitted_at"])


def _record(row: dict, status: str, reason: str, submitted: bool = False) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with db.session() as conn:
        if submitted:
            conn.execute("UPDATE applications SET status='SUBMITTED', submitted_at=?, dry_run=0, needs_human_reason=NULL, "
                         "updated_at=? WHERE application_id=?", (now, now, row["aid"]))
            conn.execute("UPDATE jobs SET status='SUBMITTED' WHERE job_id=?", (row["job_id"],))
        else:
            conn.execute("UPDATE applications SET status=?, needs_human_reason=?, updated_at=? WHERE application_id=?",
                         (status, reason[:900] or None, now, row["aid"]))
        conn.execute("INSERT INTO events(job_id, event_type, detail, created_at) VALUES (?,?,?,?)",
                     (row["job_id"], "SUBMIT", f"{status}: {reason}"[:500], now))


def _find_submit(page):
    btn = page.get_by_role("button", name=re.compile(r"submit|send application", re.I))
    if btn.count():
        return btn.last
    loc = page.locator(adapters.SUBMIT_SELECTOR)
    return loc.last if loc.count() else None


def _wait_for_result(page, headed: bool, body_before: str) -> tuple[str, str]:
    """After the single click: wait for a confirmation. A headed browser gives a human time to solve a CAPTCHA/code."""
    already = bool(SUCCESS_RX.search(body_before))
    start_url = page.url
    deadline = time.time() + (300 if headed else 60)
    saw_code = False
    while time.time() < deadline:
        page.wait_for_timeout(1500)
        try:
            body = page.inner_text("body")
        except Exception:
            continue
        if (SUCCESS_RX.search(body) and not already) or (page.url != start_url and SUCCESS_URL_RX.search(page.url)):
            return "SUBMITTED", ""
        if CODE_RX.search(body):
            saw_code = True
            if not headed:
                return "NEEDS_HUMAN", "an emailed verification code is required"
    bad = page.locator('[aria-invalid="true"]').count()
    if bad:
        return "NEEDS_HUMAN", f"{bad} field(s) failed validation after clicking Submit"
    if saw_code:
        return "NEEDS_HUMAN", "a verification code was requested and not completed"
    return "NEEDS_HUMAN", ("no confirmation page detected. Check your email and the company's site BEFORE trying again: "
                           "the application may have gone through (never retried automatically)")


def submit_application(app_id: int, headed: bool = True) -> dict:
    db.init_db()
    row = _load(app_id)
    if not row:
        return {"ok": False, "status": "REFUSED", "reason": "no such application"}
    label = f"{row['company']} — {row['title']}"
    reason = gate(row, settings.dry_run)
    if reason:
        print(f"  ✗ {label}: REFUSED. {reason}")
        return {"ok": False, "status": "REFUSED", "reason": reason}
    companies = load_config()["companies"]
    res = adapters.resolve(row, companies)
    if not res:
        reason = "unsupported ATS or URL: apply manually"
        print(f"  ✗ {label}: REFUSED. {reason}")
        return {"ok": False, "status": "REFUSED", "reason": reason}
    _ats, apply_url = res
    try:
        from playwright.sync_api import sync_playwright

        from .driver import open_and_fill
    except ImportError:
        return {"ok": False, "status": "REFUSED", "reason": "Playwright not installed: python -m pip install -r requirements.txt"}

    kb = kbmod.load_yaml()
    folder = Path(row["file_path"]).parent
    with db.session() as conn:
        answers = _answers_for(conn, app_id)
        labels = _labels_for(conn, app_id)
    ctx = build_context(row, kb["identity"], answers, row["file_path"])
    ctx["answers_by_label"] = labels

    print(f"  … {label}: re-filling the form, then submitting once", flush=True)
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=not headed)
        except Exception as e:
            return {"ok": False, "status": "REFUSED",
                    "reason": f"could not start Chromium ({str(e)[:100]}). Run: python -m playwright install chromium"}
        context = None
        try:
            context, page, rep = open_and_fill(browser, apply_url, ctx, folder / "form_filled.png")
            problems = [f"{b['label']}: {b['reason']}" for b in rep["blockers"]] + rep["failed"] + rep["issues"]
            problems += [f"still empty: {x}" for x in rep["empty_required"]]
            if problems:
                why = "; ".join(problems)
                _record(row, "NEEDS_HUMAN", "Aborted before submitting: " + why)
                print(f"  ! {label}: ABORTED before clicking Submit. {why[:200]}")
                return {"ok": False, "status": "NEEDS_HUMAN", "reason": why}
            btn = _find_submit(page)
            if btn is None:
                _record(row, "NEEDS_HUMAN", "Aborted before submitting: no Submit button found")
                return {"ok": False, "status": "NEEDS_HUMAN", "reason": "no Submit button found"}
            if not _still_approved(app_id):
                return {"ok": False, "status": "REFUSED", "reason": "approval was withdrawn or it was already submitted"}
            try:
                before = page.inner_text("body")
            except Exception:
                before = ""
            btn.click()          # exactly once. There is no retry path anywhere in this module.
            status, detail = _wait_for_result(page, headed, before)
            try:
                page.screenshot(path=str(folder / "submitted.png"), full_page=True)
            except Exception:
                pass
            if status == "SUBMITTED":
                _record(row, "SUBMITTED", "", submitted=True)
                print(f"  ✓ {label}: SUBMITTED")
                return {"ok": True, "status": "SUBMITTED", "reason": ""}
            _record(row, status, detail)
            print(f"  ! {label}: {status}. {detail}")
            return {"ok": False, "status": status, "reason": detail}
        except Exception as e:
            msg = f"{type(e).__name__}: {str(e)[:150]}"
            _record(row, "NEEDS_HUMAN", "Submit error. Check whether it went through before retrying: " + msg)
            return {"ok": False, "status": "NEEDS_HUMAN", "reason": msg}
        finally:
            if context is not None:
                try:
                    context.close()
                except Exception:
                    pass
            browser.close()


def submit_all_approved(headed: bool = True) -> list[dict]:
    """Batch: every application you approved. Requires typing an exact confirmation phrase."""
    db.init_db()
    if settings.dry_run:
        print("DRY_RUN=true in .env: automatic submission is OFF. Nothing was submitted.")
        return []
    with db.session() as conn:
        rows = [dict(r) for r in conn.execute(
            """SELECT a.application_id AS aid, j.company, j.title FROM applications a JOIN jobs j ON j.job_id=a.job_id
               WHERE a.status='READY_TO_SUBMIT' AND a.approved_by_human_at IS NOT NULL AND a.submitted_at IS NULL
               ORDER BY j.match_score DESC""").fetchall()]
    if not rows:
        print("No approved, ready applications. Approve them in the dashboard first.")
        return []
    print("About to submit these applications:")
    for r in rows:
        print(f"   #{r['aid']}  {r['company']} — {r['title']}")
    phrase = f"SUBMIT {len(rows)}"
    typed = input(f"Type exactly '{phrase}' to submit all {len(rows)}. Anything else cancels: ").strip()
    if typed != phrase:
        print("Cancelled. Nothing was submitted.")
        return []
    results = []
    for r in rows:
        results.append(submit_application(r["aid"], headed=headed))
        time.sleep(5)
    return results
