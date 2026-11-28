import json
import re
from datetime import datetime, timezone

from .. import db, kb as kbmod
from ..config import ROOT
from .answers import build_answers
from .builder import build_resume, load_bullets, used_fact_ids
from .guard import audit_resume
from .pdf import fit_and_render
from .prep import build_prep, build_why

OUT_ROOT = ROOT / "output"


def _slug(s: str, n: int = 40) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")[:n] or "x"


def _answers_md(answers: list[dict]) -> str:
    lines = ["# Application answers", ""]
    for a in answers:
        flag = "NEEDS YOUR INPUT" if a["needs_human"] else ("review before sending" if a["needs_review"] else "ready")
        lines += [f"### {a['question']}  _({flag})_", a["answer"] or "_(blank: you must provide this)_"]
        if a["note"]:
            lines.append(f"_Note: {a['note']}_")
        lines.append("")
    return "\n".join(lines)


def tailor_jobs(limit: int = 10, campaign: str | None = None, job_id: str | None = None,
                force: bool = False, use_llm: bool = False) -> list[dict]:
    db.init_db()
    kbmod.sync_facts()
    kb = kbmod.load_yaml()
    cfg = load_bullets()

    llm = None
    if use_llm:
        try:
            from ..llm import CachedLLM
            llm = CachedLLM()
        except Exception as e:  # missing key etc.
            print(f"  (LLM polish disabled: {e})")

    q = """SELECT j.*, c.company_type AS company_type FROM jobs j
           LEFT JOIN companies c ON c.company_id = j.company_id WHERE j.score_breakdown IS NOT NULL AND """
    args: list = []
    if job_id:
        q += "j.job_id=?"
        args.append(job_id)
    else:
        q += "j.status IN ('SHORTLISTED','TAILORED')" if force else "j.status='SHORTLISTED'"
        if campaign:
            q += " AND j.campaign=?"
            args.append(campaign)
    q += " ORDER BY j.match_score DESC, j.posted_at DESC LIMIT ?"
    args.append(limit)
    with db.session() as conn:
        jobs = [dict(r) for r in conn.execute(q, args).fetchall()]
    if not jobs:
        print("No shortlisted jobs to tailor. Run: python run.py discover && python run.py score")
        return []

    results = []
    for job in jobs:
        label = f"{job['company']} — {job['title']}"
        try:
            breakdown = json.loads(job["score_breakdown"])
            resume0 = build_resume(job, breakdown, kb, cfg)
            problems = audit_resume(resume0, kb)
            if problems:
                print(f"  ✗ {label}: audit failed, nothing written:")
                for p in problems:
                    print(f"      - {p}")
                continue

            folder = OUT_ROOT / job["campaign"] / f"{_slug(job['company'])}_{_slug(job['title'])}_{job['job_id']}"
            folder.mkdir(parents=True, exist_ok=True)
            pdf_path = folder / "Kartik_Totlani_Resume.pdf"
            resume, pages, font, trimmed = fit_and_render(resume0, pdf_path)
            problems = audit_resume(resume, kb)   # re-audit what was actually rendered
            if problems:
                print(f"  ✗ {label}: post-trim audit failed: {problems}")
                continue

            answers = build_answers(job, breakdown, kb, resume, llm)
            fact_ids = used_fact_ids(resume)
            (folder / "resume_audit.json").write_text(json.dumps({
                "job_id": job["job_id"], "variant": resume["variant_id"], "pages": pages, "font_size": font,
                "bullets_trimmed": trimmed, "fact_ids": fact_ids,
                "bullets": [{"fact_id": b["fact_id"], "text": b["text"]} for s in resume["sections"]
                            for e in s["entries"] for b in e["bullets"]],
            }, indent=2, ensure_ascii=False), encoding="utf-8")
            (folder / "answers.json").write_text(json.dumps(answers, indent=2, ensure_ascii=False), encoding="utf-8")
            (folder / "answers.md").write_text(_answers_md(answers), encoding="utf-8")
            (folder / "why_this_job.md").write_text(build_why(job, breakdown, resume, pages, font, trimmed), encoding="utf-8")
            (folder / "interview_prep.md").write_text(build_prep(job, breakdown, kb), encoding="utf-8")

            human = [a["question"] for a in answers if a["needs_human"]]
            now = datetime.now(timezone.utc).isoformat()
            with db.session() as conn:
                tid = conn.execute(
                    "INSERT INTO tailored_resumes(job_id, variant_id, file_path, fact_ids, created_at) VALUES (?,?,?,?,?)",
                    (job["job_id"], resume["variant_id"], str(pdf_path), json.dumps(fact_ids), now)).lastrowid
                reason = ("Needs input: " + "; ".join(human)) if human else None
                row = conn.execute("SELECT application_id FROM applications WHERE job_id=?", (job["job_id"],)).fetchone()
                if row:
                    aid = row["application_id"]
                    conn.execute("UPDATE applications SET tailored_id=?, status='TAILORED', needs_human_reason=?, updated_at=? "
                                 "WHERE application_id=?", (tid, reason, now, aid))
                else:
                    aid = conn.execute(
                        "INSERT INTO applications(job_id, tailored_id, status, needs_human_reason, dry_run, updated_at) "
                        "VALUES (?,?,'TAILORED',?,1,?)", (job["job_id"], tid, reason, now)).lastrowid
                # keep anything you already wrote or edited: only add questions that are not there yet
                have = {r["question"] for r in conn.execute(
                    "SELECT question FROM application_answers WHERE application_id=?", (aid,)).fetchall()}
                for a in answers:
                    if a["question"] in have:
                        continue
                    conn.execute(
                        "INSERT INTO application_answers(application_id, question, answer, needs_human, needs_review, created_at) "
                        "VALUES (?,?,?,?,?,?)",
                        (aid, a["question"], a["answer"], int(a["needs_human"]), int(a["needs_review"]), now))
                conn.execute("UPDATE jobs SET status='TAILORED' WHERE job_id=?", (job["job_id"],))

            ok = "✓" if pages == 1 else "!"
            print(f"  {ok} {job['match_score']:>3}  {label}  [{resume['variant_id']}, {pages} page, {trimmed} trimmed"
                  f"{', needs your input: ' + str(len(human)) if human else ''}]")
            print(f"        {folder}")
            results.append({"job_id": job["job_id"], "folder": str(folder), "pages": pages, "needs_human": human})
        except Exception as e:
            print(f"  ✗ {label}: {type(e).__name__}: {e}")
    return results
