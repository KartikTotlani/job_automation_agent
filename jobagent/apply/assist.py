"""Assisted apply. The tool opens the application in a VISIBLE browser and fills what it safely can; YOU finish
anything left (dropdowns, CAPTCHA, consent) and click Submit yourself. This module never clicks Submit.
Afterwards it asks whether you submitted and records it, so the dashboard counts and the analytics stay correct.
Works from any status (TAILORED / NEEDS_HUMAN / READY_TO_SUBMIT) and does not need DRY_RUN to be changed."""
from datetime import datetime, timezone
from pathlib import Path

from .. import db, kb as kbmod
from ..discovery.pipeline import load_config
from . import adapters
from .fields import build_context
from .runner import _answers_for, _labels_for, _save_blockers


def _pick(company: str) -> dict | None:
    with db.session() as conn:
        r = conn.execute(
            """SELECT a.application_id AS aid, a.status AS astatus, j.*, t.file_path
               FROM applications a JOIN jobs j ON j.job_id = a.job_id
               JOIN tailored_resumes t ON t.tailored_id = a.tailored_id
               WHERE LOWER(j.company) LIKE ? AND a.status IN ('TAILORED','NEEDS_HUMAN','READY_TO_SUBMIT')
               ORDER BY j.match_score DESC LIMIT 1""", (f"%{company.lower()}%",)).fetchone()
    return dict(r) if r else None


def _mark_submitted(row: dict) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with db.session() as conn:
        conn.execute("UPDATE applications SET status='SUBMITTED', submitted_at=?, "
                     "approved_by_human_at=COALESCE(approved_by_human_at, ?), needs_human_reason=NULL, updated_at=? "
                     "WHERE application_id=?", (now, now, now, row["aid"]))
        conn.execute("UPDATE jobs SET status='SUBMITTED' WHERE job_id=?", (row["job_id"],))
        conn.execute("INSERT INTO events(job_id, event_type, detail, created_at) VALUES (?,?,?,?)",
                     (row["job_id"], "SUBMIT", "submitted by you (assisted mode)", now))


def _ask_and_record(row: dict) -> None:
    ans = input("\nDid you submit this application yourself? Type y if you did, n if not: ").strip().lower()
    if ans.startswith("y"):
        _mark_submitted(row)
        print(f"Recorded as SUBMITTED: {row['company']} — {row['title']}. The dashboard count will update.")
    else:
        print("Not recorded. Run this command again whenever you are ready.")


def assist_application(company: str) -> None:
    db.init_db()
    row = _pick(company)
    if not row:
        print(f"No tailored application found for '{company}'. Run `python run.py tailor` first, "
              "or check the company name.")
        return
    label = f"{row['company']} — {row['title']}"
    folder = Path(row["file_path"]).parent
    res = adapters.resolve(row, load_config()["companies"])
    print(f"\n{label}\n  resume : {row['file_path']}\n  answers: {folder / 'answers.md'}")
    if not res:
        print(f"\nThis site ({row['source']}) can't be auto-filled. Open the job page and apply yourself:\n  {row['url']}\n"
              "Upload the resume above and copy answers from the dashboard.")
        _ask_and_record(row)
        return

    try:
        from playwright.sync_api import sync_playwright

        from .driver import open_and_fill
    except ImportError:
        print("Playwright is not installed. Run: python -m pip install -r requirements.txt")
        return
    kb = kbmod.load_yaml()
    ats, apply_url = res
    with db.session() as conn:
        answers = _answers_for(conn, row["aid"])
        labels = _labels_for(conn, row["aid"])
    ctx = build_context(row, kb["identity"], answers, row["file_path"])
    ctx["answers_by_label"] = labels

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=False)
        except Exception as e:
            print(f"Could not start Chromium: {str(e)[:150]}\nRun once:  python -m playwright install chromium")
            return
        context = None
        try:
            print(f"\nOpening the form ({ats}) and filling what it can...", flush=True)
            context, page, rep = open_and_fill(browser, apply_url, ctx, folder / "form_filled.png")
            for f in rep["filled"]:
                print(f"   filled : {f['label'][:48]} = {f['value']}")
            todo = [f"{b['label']}: {b['reason']}" for b in rep["blockers"]] + rep["failed"] + rep["issues"]
            todo += [f"still empty: {x}" for x in rep["empty_required"]]
            _save_blockers(row["aid"], [b["label"] for b in rep["blockers"]])
            if todo:
                print("\n   STILL FOR YOU in the browser window:")
                for t in todo[:12]:
                    print(f"   - {t[:140]}")
            if rep["captcha"]:
                print("   - a CAPTCHA may appear: solve it yourself when you submit")
            print("\nThe browser stays open. Finish any remaining fields, check everything, and click Submit yourself.")
            _ask_and_record(row)
        finally:
            try:
                if context is not None:
                    context.close()
            except Exception:
                pass
            browser.close()
