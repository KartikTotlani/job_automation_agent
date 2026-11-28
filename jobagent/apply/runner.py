import json
from datetime import datetime, timezone
from pathlib import Path

from .. import db, kb as kbmod
from ..discovery.pipeline import load_config
from ..tailor.answers import match_question
from . import adapters
from .fields import _norm, build_context


def _answers_for(conn, aid: int) -> dict:
    out = {}
    for r in conn.execute("SELECT question, answer FROM application_answers WHERE application_id=?", (aid,)).fetchall():
        key = match_question(r["question"])
        if key and key != "PROTECTED" and (r["answer"] or "").strip():
            out[key] = r["answer"].strip()
    return out


def _labels_for(conn, aid: int) -> dict:
    """Answers you saved per exact form question (normalised label -> answer)."""
    out = {}
    for r in conn.execute("SELECT question, answer FROM application_answers WHERE application_id=?", (aid,)).fetchall():
        if (r["answer"] or "").strip():
            out[_norm((r["question"] or "")[:90])] = r["answer"].strip()
    return out


def _save_blockers(aid: int, labels: list[str]) -> None:
    """Required questions the filler could not answer become blank rows, so the dashboard asks YOU for them."""
    now = datetime.now(timezone.utc).isoformat()
    with db.session() as conn:
        have = {_norm((r["question"] or "")[:90]) for r in conn.execute(
            "SELECT question FROM application_answers WHERE application_id=?", (aid,)).fetchall()}
        for lab in labels:
            k = _norm(lab[:90])
            if k and k not in have:
                conn.execute("INSERT INTO application_answers(application_id, question, answer, needs_human, needs_review, created_at) "
                             "VALUES (?,?,?,?,?,?)", (aid, lab[:90], "", 1, 0, now))
                have.add(k)


def fill_applications(limit: int = 5, job_id: str | None = None, force: bool = False,
                      headed: bool = False, slow_mo: int = 0) -> list[dict]:
    """Fill application forms (never submits). Statuses: READY_TO_SUBMIT when the form is complete,
    NEEDS_HUMAN when something needs you (unknown required field, protected question, failed field, closed job...)."""
    db.init_db()
    kb = kbmod.load_yaml()
    companies = load_config()["companies"]

    q = """SELECT a.application_id AS aid, a.status AS astatus, j.*, t.file_path
           FROM applications a JOIN jobs j ON j.job_id = a.job_id
           JOIN tailored_resumes t ON t.tailored_id = a.tailored_id WHERE """
    args: list = []
    if job_id:
        q += "j.job_id=?"
        args.append(job_id)
    else:
        q += "a.status IN ('TAILORED','NEEDS_HUMAN','READY_TO_SUBMIT')" if force else "a.status IN ('TAILORED','NEEDS_HUMAN')"
    q += " ORDER BY j.match_score DESC LIMIT ?"
    args.append(limit)
    with db.session() as conn:
        rows = [dict(r) for r in conn.execute(q, args).fetchall()]
    if not rows:
        print("Nothing to fill. Run: python run.py tailor")
        return []

    try:
        from playwright.sync_api import sync_playwright
        from .driver import fill_one
    except ImportError:
        print("Playwright is not installed. Run: python -m pip install -r requirements.txt")
        return []

    results = []
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=not headed, slow_mo=slow_mo)
        except Exception as e:
            print(f"Could not start Chromium: {str(e)[:200]}\nRun once:  python -m playwright install chromium")
            return []
        for job in rows:
            label = f"{job['company']} — {job['title']}"
            res = adapters.resolve(job, companies)
            if not res:
                print(f"  - {label}: unsupported ATS or URL ({job['source']}); apply manually")
                continue
            ats, apply_url = res
            folder = Path(job["file_path"]).parent
            with db.session() as conn:
                answers = _answers_for(conn, job["aid"])
                labels = _labels_for(conn, job["aid"])
            ctx = build_context(job, kb["identity"], answers, job["file_path"])
            ctx["answers_by_label"] = labels
            print(f"  … {label} [{ats}]", flush=True)
            report = fill_one(browser, apply_url, ctx, folder / "form_filled.png")
            report.update({"job_id": job["job_id"], "ats": ats})

            problems = [f"{b['label']}: {b['reason']}" for b in report["blockers"]]
            problems += report["failed"] + report["issues"]
            problems += [f"still empty: {x}" for x in report["empty_required"]]
            notes = list(report["notes"])
            if report["captcha"]:
                notes.append("CAPTCHA widget detected: you may need to complete it yourself when submitting")
            if not report["submit_button"] and not report["issues"]:
                problems.append("no Submit button found on the page")
            closed = any(i == "job_closed" for i in report["issues"])
            status = "WITHDRAWN" if closed else ("NEEDS_HUMAN" if problems else "READY_TO_SUBMIT")
            report["status"], report["problems"], report["all_notes"] = status, problems, notes
            _save_blockers(job["aid"], [b["label"] for b in report["blockers"]])
            (folder / "fill_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

            now = datetime.now(timezone.utc).isoformat()
            with db.session() as conn:
                conn.execute("UPDATE applications SET status=?, needs_human_reason=?, updated_at=? WHERE application_id=?",
                             (status, ("; ".join(problems))[:900] or None, now, job["aid"]))
                if closed:
                    conn.execute("UPDATE jobs SET status='REJECTED', reject_reason='job_closed' WHERE job_id=?", (job["job_id"],))
                conn.execute("INSERT INTO events(job_id, event_type, detail, created_at) VALUES (?,?,?,?)",
                             (job["job_id"], "FILL", json.dumps({"status": status, "problems": problems[:8]}), now))

            mark = "✓" if status == "READY_TO_SUBMIT" else ("✗" if closed else "!")
            print(f"  {mark} {status}: {len(report['filled'])} fields filled, {len(problems)} need you")
            for f in report["filled"]:
                print(f"       ✓ {f['label'][:48]} = {f['value']}")
            for pr in problems[:6]:
                print(f"       - {pr}")
            results.append({"job_id": job["job_id"], "status": status, "folder": str(folder)})
        browser.close()
    return results
