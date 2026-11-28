import json
from datetime import datetime, timezone

from .. import db, kb as kbmod
from ..feedback import load_adjuster
from .rules import label_for
from .engine import score_job


def score_all(campaign: str | None = None, rescore: bool = False) -> dict:
    kb = kbmod.load_yaml()
    now = datetime.now(timezone.utc)
    stats = {"scored": 0, "shortlisted": 0, "watchlist": 0, "rejected": 0}
    reasons: dict[str, int] = {}
    with db.session() as conn:
        q = """SELECT j.*, c.company_type AS company_type FROM jobs j
               LEFT JOIN companies c ON c.company_id = j.company_id WHERE """
        q += "j.status IN ('DISCOVERED','SHORTLISTED','REJECTED')" if rescore else "j.status='DISCOVERED' AND j.match_score IS NULL"
        args = []
        if campaign:
            q += " AND j.campaign=?"
            args.append(campaign)
        q += " ORDER BY j.posted_at DESC"
        rows = [dict(r) for r in conn.execute(q, args).fetchall()]
        seen_keys = set()
        fb = load_adjuster(conn)   # +/-5 points from YOUR outcomes; 0 until there is enough data
        for job in rows:
            # already applied?
            applied = conn.execute("SELECT 1 FROM applications WHERE job_id=? AND status NOT IN ('DISCOVERED','SHORTLISTED','TAILORED','READY_TO_SUBMIT','NEEDS_HUMAN')",
                                   (job["job_id"],)).fetchone()
            dup_key = (job["company"].lower(), job["title"].lower(), job["country"])
            if applied:
                res = {"decision": "REJECT", "reject_reason": "already_applied", "detail": ""}
            elif dup_key in seen_keys:
                res = {"decision": "REJECT", "reject_reason": "duplicate", "detail": ""}
            else:
                res = score_job(job, kb, now)
                if res["decision"] == "SCORE":
                    seen_keys.add(dup_key)
                    adj = fb(job)
                    if adj:
                        res["score"] = max(0, min(100, res["score"] + adj))
                        res["label"] = label_for(res["score"])
                        res["feedback_adjustment"] = adj
            if res["decision"] == "REJECT":
                conn.execute("UPDATE jobs SET status='REJECTED', reject_reason=?, match_score=NULL WHERE job_id=?",
                             (f"{res['reject_reason']}: {res['detail']}"[:300], job["job_id"]))
                stats["rejected"] += 1
                reasons[res["reject_reason"]] = reasons.get(res["reject_reason"], 0) + 1
                continue
            s = res["score"]
            if s >= 70:
                status = "SHORTLISTED"
                stats["shortlisted"] += 1
            elif s >= 60:
                status = "DISCOVERED"   # WATCHLIST: kept, not queued
                stats["watchlist"] += 1
            else:
                status = "REJECTED"
                stats["rejected"] += 1
                reasons["below_threshold"] = reasons.get("below_threshold", 0) + 1
            conn.execute(
                """UPDATE jobs SET match_score=?, score_breakdown=?, recommended_cv=?, status=?, reject_reason=?,
                          visa_status=?, visa_confidence=?, visa_source_url=?, visa_evidence_text=?, visa_checked_at=?,
                          experience_requirement=? WHERE job_id=?""",
                (s, json.dumps(res), res["recommended_cv"], status, "below_threshold" if status == "REJECTED" else None,
                 res["visa_status"], res["visa_status"], job["url"], res["visa_evidence"], now.isoformat(),
                 f"{res['min_years']}+ years" if res["min_years"] is not None else None, job["job_id"]),
            )
            stats["scored"] += 1
    stats["reject_reasons"] = reasons
    return stats


def show_rejects(reason: str | None = None, limit: int = 60, campaign: str | None = None) -> None:
    """Audit view: what the hard filters rejected and why, so wrongly rejected good jobs are easy to spot."""
    with db.session() as conn:
        counts = conn.execute(
            "SELECT substr(reject_reason, 1, instr(reject_reason || ':', ':') - 1) AS r, COUNT(*) AS n FROM jobs "
            "WHERE status='REJECTED' AND reject_reason IS NOT NULL GROUP BY r ORDER BY n DESC").fetchall()
        print("Rejected by reason:", {r["r"]: r["n"] for r in counts})
        q = "SELECT company, title, country, reject_reason FROM jobs WHERE status='REJECTED' AND reject_reason IS NOT NULL"
        args: list = []
        if reason:
            q += " AND reject_reason LIKE ?"
            args.append(f"{reason}%")
        if campaign:
            q += " AND campaign=?"
            args.append(campaign)
        q += " ORDER BY posted_at DESC LIMIT ?"
        args.append(limit)
        rows = conn.execute(q, args).fetchall()
    print()
    for r in rows:
        print(f"{r['reject_reason'].split(':')[0]:<20} {r['company']:<12} {r['title'][:62]}  ({r['country']})")


def show_top(limit: int = 10, campaign: str | None = None) -> None:
    with db.session() as conn:
        q = "SELECT * FROM jobs WHERE match_score IS NOT NULL AND status IN ('SHORTLISTED','DISCOVERED')"
        args = []
        if campaign:
            q += " AND campaign=?"
            args.append(campaign)
        q += " ORDER BY match_score DESC, posted_at DESC LIMIT ?"
        args.append(limit)
        rows = conn.execute(q, args).fetchall()
    if not rows:
        print("No scored jobs yet. Run: python run.py discover  then  python run.py score")
        return
    for r in rows:
        b = json.loads(r["score_breakdown"])
        print("=" * 78)
        print(f"{r['match_score']}/100 — {b['label']}")
        print(f"{r['company']} — {r['title']} ({r['location']}, {r['country']})  [{r['campaign']}]")
        print(f"\nWhy:\n{b['why']}")
        print(f"\nWeakness:\n{b['weakness']}")
        print(f"\nSponsorship:\n{r['visa_status']}" + (f"  ({r['visa_evidence_text'][:120]})" if r["visa_evidence_text"] and r["visa_status"] != "NOT_REQUIRED" else ""))
        print(f"\nRecommended CV:\n{r['recommended_cv']}")
        print(f"\nRisk: {b['risk']}")
        print(f"Link: {r['url']}")
    print("=" * 78)
