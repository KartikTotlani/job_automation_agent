import json
import re
from datetime import datetime, timezone
from pathlib import Path

from .. import db, kb as kbmod
from .engine import detect_blockers, fill_form, find_scope
from .fields import build_ctx, norm, resolve_apply_url

SUPPORTED = ("greenhouse", "lever", "ashby")


def _load_answers(app_id: int, folder: Path):
    with db.session() as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT question, answer FROM application_answers WHERE application_id=?", (app_id,)).fetchall()]
    q2k = {}
    meta = folder / "answers.json"
    if meta.exists():
        q2k = {m["question"]: m["key"] for m in json.loads(meta.read_text(encoding="utf-8"))}
    by_key, by_label = {}, {}
    for r in rows:
        ans = (r["answer"] or "").strip()
        if not ans:
            continue
        if r["question"] in q2k:
            by_key[q2k[r["question"]]] = ans
        by_label[norm(r["question"])] = ans
    return by_key, by_label


def _save_unknown_questions(app_id: int, labels: list[str]) -> None:
    """Required questions we could not answer become blank rows, so the dashboard asks you for them."""
    now = datetime.now(timezone.utc).isoformat()
    with db.session() as conn:
        have = {norm(r["question"]) for r in conn.execute(
            "SELECT question FROM application_answers WHERE application_id=?", (app_id,)).fetchall()}
        for lab in labels:
            if norm(lab) and norm(lab) not in have:
                conn.execute("INSERT INTO application_answers(application_id, question, answer, needs_human, needs_review, created_at) "
                             "VALUES (?,?,?,?,?,?)", (app_id, lab, "", 1, 0, now))


def fill_jobs(limit: int = 5, job_id: str | None = None, headless: bool = False, keep_open: bool = False,
              force: bool = False) -> list[dict]:
    from playwright.sync_api import sync_playwright

    db.init_db()
    kb = kbmod.load_yaml()
    q = """SELECT a.application_id, a.status AS astatus, j.*, t.file_path
           FROM applications a JOIN jobs j ON j.job_id = a.job_id
           LEFT JOIN tailored_resumes t ON t.tailored_id = a.tailored_id WHERE """
    args: list = []
    if job_id:
        q += "j.job_id=?"
        args.append(job_id)
    else:
        q += "a.status IN ('TAILORED','READY_TO_SUBMIT','NEEDS_HUMAN')" if force else "a.status='TAILORED'"
        q += " AND j.source IN ('greenhouse','lever','ashby')"
    q += " ORDER BY j.match_score DESC LIMIT ?"
    args.append(limit)
    with db.session() as conn:
        jobs = [dict(r) for r in conn.execute(q, args).fetchall()]
    if not jobs:
        print("No tailored applications on a supported ATS. Run: python run.py tailor")
        return []

    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        for job in jobs:
            label = f"{job['company']} — {job['title']}"
            if job["source"] not in SUPPORTED:
                print(f"  - {label}: {job['source']} is not supported yet; apply manually from the dashboard")
                continue
            url = resolve_apply_url(job)
            resume = job.get("file_path")
            if not url or not resume or not Path(resume).exists():
                print(f"  ✗ {label}: missing apply URL or resume file")
                continue
            folder = Path(resume).parent
            by_key, by_label = _load_answers(job["application_id"], folder)
            ctx = build_ctx(kb, by_key, by_label, resume, job.get("visa_status") == "NOT_REQUIRED")
            page = browser.new_page(viewport={"width": 1280, "height": 1800})
            report = {"job_id": job["job_id"], "apply_url": url, "captcha": False, "login": False, "fields": [],
                      "blocking": [], "human_at_submit": [], "status": "NEEDS_HUMAN", "note": ""}
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=45000)
                try:
                    page.wait_for_selector("input, textarea, select", timeout=15000)
                except Exception:
                    pass
                page.wait_for_timeout(1500)
                scope, n = find_scope(page)
                if n < 3:  # some pages need an 'Apply' click before the form appears
                    for sel in ('a:has-text("Apply")', 'button:has-text("Apply")'):
                        try:
                            page.locator(sel).first.click(timeout=3000)
                            page.wait_for_timeout(2500)
                            break
                        except Exception:
                            continue
                    scope, n = find_scope(page)
                blockers = detect_blockers(page, scope)
                report.update(captcha=blockers["captcha"], login=blockers["login"])
                if blockers["login"]:
                    report["note"] = "login required"
                elif n < 3:
                    report["note"] = "application form not found on page"
                else:
                    report.update(fill_form(page, scope, ctx))
                    if not report["blocking"]:
                        report["status"] = "READY_TO_SUBMIT"
                shot = folder / "form_filled.png"
                page.screenshot(path=str(shot), full_page=True)
            except Exception as e:
                report["note"] = f"{type(e).__name__}: {str(e)[:120]}"
            finally:
                (folder / "fill_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
                page.close() if not keep_open else None

            reasons = []
            if report["note"]:
                reasons.append(report["note"])
            if report["blocking"]:
                reasons.append("Needs your input: " + "; ".join(report["blocking"][:6]))
            if report["captcha"]:
                reasons.append("CAPTCHA present: you solve it when you submit")
            if report["human_at_submit"]:
                reasons.append("Tick at submit: " + "; ".join(report["human_at_submit"][:3]))
            now = datetime.now(timezone.utc).isoformat()
            _save_unknown_questions(job["application_id"], report["blocking"])
            with db.session() as conn:
                conn.execute("UPDATE applications SET status=?, needs_human_reason=?, updated_at=? WHERE application_id=?",
                             (report["status"], " | ".join(reasons) or None, now, job["application_id"]))
                conn.execute("INSERT INTO events(job_id, event_type, detail, created_at) VALUES (?,?,?,?)",
                             (job["job_id"], "FILL", json.dumps({"status": report["status"], "blocking": report["blocking"]}), now))
            filled = sum(1 for f in report["fields"] if f["status"] == "FILLED")
            mark = "✓" if report["status"] == "READY_TO_SUBMIT" else "!"
            print(f"  {mark} {label}: {report['status']}  ({filled} fields filled"
                  f"{', CAPTCHA present' if report['captcha'] else ''})")
            for r in reasons:
                print(f"        {r}")
            print(f"        {folder}")
            results.append(report)
        if keep_open:
            input("\nBrowser left open for review. Press Enter here to close it...")
        browser.close()
    return results
