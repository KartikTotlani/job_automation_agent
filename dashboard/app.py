"""Streamlit dashboard (Phase 6).  Start with:  python run.py dashboard

Human-in-the-loop by design: nothing is ever submitted from here automatically. "Mark as submitted" only
records that YOU applied. Automatic form filling and the one-click submit gate arrive in Phases 7-8."""
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jobagent import db  # noqa: E402
from jobagent.config import settings  # noqa: E402

st.set_page_config(page_title="Kartik Job Agent", layout="wide")
db.init_db()


# ---------------------------------------------------------------- helpers
def q(sql: str, args: tuple = ()) -> list[dict]:
    conn = db.connect()
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


def ex(sql: str, args: tuple = ()) -> None:
    with db.session() as conn:
        conn.execute(sql, args)


def count(sql: str, args: tuple = ()) -> int:
    return q(sql, args)[0]["n"]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def today_start_utc() -> str:
    m = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    return m.astimezone(timezone.utc).isoformat()


def pct(a: int, b: int) -> float:
    return round(100 * a / b, 1) if b else 0.0


def role_family(title: str) -> str:
    t = (title or "").lower()
    for name, rx in [("AI/ML", r"\b(ai|ml|llm|genai|machine learning)\b"), ("Data", r"\bdata\b|analytics"),
                     ("Security", r"security|cyber"), ("Backend/Cloud", r"backend|cloud|devops|sre|infrastructure|software"),
                     ("Analyst/Consulting", r"analyst|consult")]:
        if re.search(rx, t):
            return name
    return "Other"


def run_cmd(args: list[str]) -> str:
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    p = subprocess.run([sys.executable, str(ROOT / "run.py"), *args], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env, timeout=3000)
    return (p.stdout or "") + (p.stderr or "")


# ---------------------------------------------------------------- sidebar
st.sidebar.title("Kartik Job Agent")
from jobagent.discovery.pipeline import load_config as _load_cfg  # noqa: E402

camp = st.sidebar.radio("Campaign", ["ALL"] + list(_load_cfg()["campaigns"]))   # the user's own campaigns
CW = "" if camp == "ALL" else " AND j.campaign=?"
CA: tuple = () if camp == "ALL" else (camp,)
CARGS = [] if camp == "ALL" else ["--campaign", camp]
st.sidebar.caption(f"dry_run = {settings.dry_run}. Nothing is submitted automatically.")

st.sidebar.divider()
st.sidebar.subheader("Run pipeline")
steps = {"Discover": [["discover", *CARGS]], "Score": [["score", "--show", "0", *CARGS]],
         "Tailor top 10": [["tailor", "--limit", "10", *CARGS]]}
log = ""
for label, cmds in steps.items():
    if st.sidebar.button(label, key=f"run_{label}"):
        with st.spinner(f"{label}..."):
            log = "\n".join(run_cmd(c) for c in cmds)
if st.sidebar.button("Run all three", key="run_all"):
    with st.spinner("Discover, score, tailor (this can take a few minutes)..."):
        log = "\n".join(run_cmd(c) for cmds in steps.values() for c in cmds)
if log:
    st.session_state["log"] = log
if st.session_state.get("log"):
    with st.sidebar.expander("Last run output", expanded=True):
        st.code(st.session_state["log"][-6000:])

tab_today, tab_ready, tab_intel, tab_hist, tab_out, tab_an = st.tabs(
    ["TODAY", "READY TO SUBMIT", "JOB INTELLIGENCE", "APPLICATION HISTORY", "OUTCOMES", "ANALYTICS"])

# ---------------------------------------------------------------- TODAY
with tab_today:
    t0 = today_start_utc()
    discovered = count(f"SELECT COUNT(*) n FROM jobs j WHERE j.discovered_at >= ?{CW}", (t0, *CA))
    qualified = count(f"SELECT COUNT(*) n FROM jobs j WHERE j.status IN ('SHORTLISTED','TAILORED'){CW}", CA)
    ready_n = count(f"SELECT COUNT(*) n FROM applications a JOIN jobs j ON j.job_id=a.job_id "
                    f"WHERE a.status IN ('TAILORED','READY_TO_SUBMIT','NEEDS_HUMAN'){CW}", CA)
    sub_today = count(f"SELECT COUNT(*) n FROM applications a JOIN jobs j ON j.job_id=a.job_id "
                      f"WHERE a.submitted_at >= ?{CW}", (t0, *CA))
    sub_total = count(f"SELECT COUNT(*) n FROM applications a JOIN jobs j ON j.job_id=a.job_id "
                      f"WHERE a.submitted_at IS NOT NULL{CW}", CA)
    interviews = count(f"SELECT COUNT(DISTINCT o.application_id) n FROM outcomes o JOIN applications a "
                       f"ON a.application_id=o.application_id JOIN jobs j ON j.job_id=a.job_id "
                       f"WHERE o.outcome IN ('INTERVIEW','FINAL_ROUND','OFFER'){CW}", CA)
    responses = count(f"SELECT COUNT(DISTINCT o.application_id) n FROM outcomes o JOIN applications a "
                      f"ON a.application_id=o.application_id JOIN jobs j ON j.job_id=a.job_id WHERE 1=1{CW}", CA)
    cols = st.columns(6)
    cols[0].metric("Jobs discovered today", discovered)
    cols[1].metric("Qualified (score 70+)", qualified)
    cols[2].metric("Applications ready", ready_n)
    cols[3].metric("Submitted today", sub_today)
    cols[4].metric("Interviews", interviews)
    cols[5].metric("Response rate", f"{pct(responses, sub_total)}%")
    if ready_n < 10:
        st.info(f"Only {ready_n} qualified application(s) available today. The system never pads the list to reach 10.")
    st.caption("Tip: use the sidebar to run Discover, Score and Tailor. Review in READY TO SUBMIT.")


# ---------------------------------------------------------------- READY TO SUBMIT
def pdf_preview(path: str, aid: int) -> None:
    p = Path(path or "")
    if not p.exists():
        st.warning("Resume file not found. Re-run tailoring for this job.")
        return
    data = p.read_bytes()
    c1, c2, c3 = st.columns(3)
    c1.download_button("Download resume PDF", data, file_name=p.name, mime="application/pdf", key=f"dl_{aid}")
    if hasattr(os, "startfile"):
        if c2.button("Open PDF", key=f"openpdf_{aid}"):
            os.startfile(str(p))
        if c3.button("Open folder", key=f"openfolder_{aid}"):
            os.startfile(str(p.parent))
    try:
        st.pdf(data, height=650)
    except Exception:
        st.caption("Inline preview needs:  python -m pip install \"streamlit[pdf]\"   (use Open PDF meanwhile)")


with tab_ready:
    approved = q(f"SELECT COUNT(*) n FROM applications a JOIN jobs j ON j.job_id=a.job_id "
                 f"WHERE a.status='READY_TO_SUBMIT' AND a.approved_by_human_at IS NOT NULL{CW}", CA)[0]["n"]
    with st.expander(f"SUBMIT ALL APPROVED ({approved})"):
        st.caption("Submits only applications you individually approved after a clean dry run, one at a time, once each.")
        confirm = st.text_input("Type SUBMIT to confirm", key="submit_all_confirm")
        if st.button("Submit all approved", disabled=(approved == 0 or confirm != "SUBMIT" or settings.dry_run),
                     key="submit_all_btn"):
            with st.spinner("Submitting approved applications one by one (a browser window opens)..."):
                st.session_state["log"] = run_cmd(["submit", "--all-approved"])
            st.rerun()
        if settings.dry_run:
            st.caption("Disabled: DRY_RUN=true in .env.")
    rows = q(f"""SELECT a.application_id AS aid, a.status AS astatus, a.needs_human_reason, a.fill_report,
                        a.approved_by_human_at, j.job_id, j.company, j.title,
                        j.location, j.country, j.campaign, j.url, j.match_score, j.visa_status, j.visa_evidence_text,
                        j.score_breakdown, t.file_path, t.variant_id
                 FROM applications a JOIN jobs j ON j.job_id = a.job_id
                 LEFT JOIN tailored_resumes t ON t.tailored_id = a.tailored_id
                 WHERE a.status IN ('TAILORED','READY_TO_SUBMIT','NEEDS_HUMAN'){CW}
                 ORDER BY j.match_score DESC LIMIT 10""", CA)
    if not rows:
        st.info("Nothing ready yet. Run Discover, Score and Tailor from the sidebar.")
    for r in rows:
        aid = r["aid"]
        b = json.loads(r["score_breakdown"] or "{}")
        with st.container(border=True):
            st.subheader(f"{r['match_score']}/100 — {b.get('label', '')}")
            st.markdown(f"**{r['company']} — {r['title']}**  \n{r['location']} · {r['country']} · {r['campaign']}")
            m = st.columns(4)
            m[0].metric("Country", r["country"])
            m[1].metric("Match score", r["match_score"])
            m[2].metric("Sponsorship", r["visa_status"])
            m[3].metric("Resume variant", (r["variant_id"] or "").replace("_V1", ""))
            st.markdown(f"**Why:** {b.get('why', '')}")
            st.markdown(f"**Weakness:** {b.get('weakness', '')}")
            st.markdown(f"**Risk:** {b.get('risk', '')}")
            if r["visa_evidence_text"] and r["visa_status"] not in ("NOT_REQUIRED", "UNCLEAR", None):
                st.caption(f"Sponsorship evidence: {r['visa_evidence_text']}")

            with st.expander("Resume preview"):
                pdf_preview(r["file_path"], aid)

            with st.expander("Application preview (answers you can edit)", expanded=bool(r["needs_human_reason"])):
                answers = q("SELECT * FROM application_answers WHERE application_id=? ORDER BY answer_id", (aid,))
                values, unresolved = {}, 0
                for a in answers:
                    flag = ""
                    if a["needs_human"] and not (a["answer"] or "").strip():
                        flag = "  — NEEDS YOUR INPUT"
                    elif a["needs_review"]:
                        flag = "  — review"
                    values[a["answer_id"]] = st.text_area(a["question"] + flag, value=a["answer"] or "",
                                                          key=f"ans_{a['answer_id']}", height=90)
                    # once the real form has been filled and verified, unused 'needs input' answers no longer block
                    if a["needs_human"] and not values[a["answer_id"]].strip() and r["astatus"] != "READY_TO_SUBMIT":
                        unresolved += 1
                if st.button("Save my answers", key=f"save_{aid}"):
                    for a in answers:
                        v = values[a["answer_id"]]
                        if v != (a["answer"] or ""):
                            ex("UPDATE application_answers SET answer=?, needs_human=?, needs_review=0 WHERE answer_id=?",
                               (v, 0 if v.strip() else a["needs_human"], a["answer_id"]))
                    st.success("Saved.")
                    st.rerun()

            rep_path = Path(r["file_path"] or "").parent / "fill_report.json"
            if rep_path.exists():
                with st.expander("Form fill report (what the browser filled)", expanded=(r["astatus"] == "NEEDS_HUMAN")):
                    rep = json.loads(rep_path.read_text(encoding="utf-8"))
                    st.markdown(f"**Status:** {rep.get('status')}  ·  **Fields filled:** {len(rep.get('filled', []))}")
                    for p_ in rep.get("problems", []):
                        st.warning(p_)
                    for n_ in rep.get("all_notes", []):
                        st.caption(n_)
                    shot = rep.get("screenshot")
                    if shot and Path(shot).exists():
                        st.image(shot, caption="Form as filled (not submitted)")

            c1, c2 = st.columns([2, 1])
            c1.link_button("Open application page", r["url"])
            reviewed = c1.checkbox("I reviewed the resume and every answer", key=f"rev_{aid}")
            if unresolved:
                c1.warning(f"{unresolved} answer(s) still need your input before this can be marked submitted.")
            fr = json.loads(r["fill_report"]) if r.get("fill_report") else None
            if st.button("Dry-run form fill (fills the form, never submits)", key=f"fill_{aid}"):
                with st.spinner("Opening the application form and filling it..."):
                    st.session_state["log"] = run_cmd(["fill", "--job", r["job_id"]])
                st.rerun()
            if fr:
                n_filled = sum(1 for f in fr.get("fields", []) if f.get("action") == "fill")
                st.caption(f"Last dry run: {fr.get('status')} · {n_filled} fields filled · "
                           f"{len(fr.get('consents', []))} consent(s) ticked: {'; '.join(fr.get('consents', []))[:200]}")
                for u in fr.get("unresolved_required", []):
                    st.warning(f"Needs you: {u['label']} — {u['why']}")
                shot = fr.get("screenshot")
                if shot and Path(shot).exists():
                    st.image(shot, caption="Filled form (nothing submitted)")
            ready_for_auto = r["astatus"] == "READY_TO_SUBMIT"
            if settings.dry_run:
                st.caption("Automatic submit is OFF: DRY_RUN=true in .env.")
            elif not ready_for_auto:
                st.caption("Run the dry-run form fill first. Submit unlocks only when the form is filled and nothing is left for you.")
            if st.button("SUBMIT APPLICATION", type="primary", key=f"auto_{aid}",
                         disabled=settings.dry_run or not ready_for_auto or not reviewed):
                ts = now_iso()
                ex("UPDATE applications SET approved_by_human_at=?, updated_at=? WHERE application_id=?", (ts, ts, aid))
                with st.spinner("Submitting this one application (a browser window opens)..."):
                    st.session_state["log"] = run_cmd(["submit", "--application", str(aid)])
                st.rerun()
            if st.button("Approve for batch (don't submit yet)", key=f"appr_{aid}",
                         disabled=settings.dry_run or not ready_for_auto or not reviewed):
                ex("UPDATE applications SET approved_by_human_at=?, updated_at=? WHERE application_id=?", (now_iso(), now_iso(), aid))
                st.rerun()
            if r.get("approved_by_human_at") and ready_for_auto:
                st.success("Approved for submission.")
            if c1.button("I submitted this application", disabled=not reviewed or unresolved > 0, key=f"done_{aid}"):
                ts = now_iso()
                ex("UPDATE applications SET status='SUBMITTED', submitted_at=?, approved_by_human_at=?, updated_at=? "
                   "WHERE application_id=?", (ts, ts, ts, aid))
                ex("UPDATE jobs SET status='SUBMITTED' WHERE job_id=?", (r["job_id"],))
                st.rerun()
            if c2.button("Skip this job", key=f"skip_{aid}"):
                ex("UPDATE applications SET status='WITHDRAWN', updated_at=? WHERE application_id=?", (now_iso(), aid))
                ex("UPDATE jobs SET status='REJECTED', reject_reason='skipped_by_user' WHERE job_id=?", (r["job_id"],))
                st.rerun()

# ---------------------------------------------------------------- JOB INTELLIGENCE
with tab_intel:
    rows = q(f"""SELECT j.job_id, j.match_score, j.company, j.title, j.location, j.country, j.posted_at, j.visa_status,
                        j.status, j.recommended_cv, j.source, j.campaign, j.url, c.company_type
                 FROM jobs j LEFT JOIN companies c ON c.company_id = j.company_id
                 WHERE 1=1{CW} ORDER BY j.posted_at DESC LIMIT 5000""", CA)
    df = pd.DataFrame(rows)
    if df.empty:
        st.info("No jobs stored yet.")
    else:
        df["age_days"] = ((pd.Timestamp.now(tz="UTC") - pd.to_datetime(df["posted_at"], utc=True, format="ISO8601")).dt.total_seconds() / 86400).round(1)
        f1, f2, f3, f4 = st.columns(4)
        countries = f1.multiselect("Country", sorted(df["country"].dropna().unique()))
        text = f2.text_input("Role / company contains")
        min_score = f3.slider("Min score", 0, 100, 0)
        max_age = f4.slider("Max posting age (days)", 0, 30, 30)
        g1, g2, g3 = st.columns(3)
        sponsor = g1.multiselect("Sponsorship", sorted(df["visa_status"].dropna().unique()))
        ctype = g2.multiselect("Company type", sorted(df["company_type"].dropna().unique()))
        show_rej = g3.checkbox("Include rejected jobs", value=False)
        v = df
        if countries:
            v = v[v["country"].isin(countries)]
        if text:
            v = v[v["title"].str.contains(text, case=False, na=False) | v["company"].str.contains(text, case=False, na=False)]
        if min_score:
            v = v[v["match_score"].fillna(0) >= min_score]
        v = v[v["age_days"] <= max_age]
        if sponsor:
            v = v[v["visa_status"].isin(sponsor)]
        if ctype:
            v = v[v["company_type"].isin(ctype)]
        if not show_rej:
            v = v[v["status"] != "REJECTED"]
        st.caption(f"{len(v)} jobs")
        cols = ["match_score", "company", "title", "location", "country", "age_days", "visa_status", "status",
                "recommended_cv", "source", "company_type", "url"]
        st.dataframe(v[cols], hide_index=True, width="stretch",
                     column_config={"url": st.column_config.LinkColumn("Link")})

# ---------------------------------------------------------------- APPLICATION HISTORY
with tab_hist:
    rows = q(f"""SELECT a.application_id, j.company, j.title, j.country, j.campaign, a.status, a.submitted_at,
                        t.variant_id, j.url FROM applications a JOIN jobs j ON j.job_id=a.job_id
                 LEFT JOIN tailored_resumes t ON t.tailored_id=a.tailored_id
                 WHERE 1=1{CW} ORDER BY COALESCE(a.submitted_at, a.updated_at) DESC""", CA)
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                     column_config={"url": st.column_config.LinkColumn("Link")})
    else:
        st.info("No applications yet.")

# ---------------------------------------------------------------- OUTCOMES
with tab_out:
    apps = q(f"""SELECT a.application_id, j.company, j.title, a.status FROM applications a JOIN jobs j ON j.job_id=a.job_id
                 WHERE a.submitted_at IS NOT NULL{CW} ORDER BY a.submitted_at DESC""", CA)
    if not apps:
        st.info("Submitted applications appear here so you can log recruiter responses, interviews and offers.")
    else:
        labels = {f"#{a['application_id']}  {a['company']} — {a['title']}  [{a['status']}]": a["application_id"] for a in apps}
        pick = st.selectbox("Application", list(labels))
        outcome = st.selectbox("Outcome", ["RESPONSE", "SCREEN", "INTERVIEW", "FINAL_ROUND", "OFFER", "REJECTED"])
        notes = st.text_input("Notes (optional)")
        if st.button("Record outcome"):
            aid = labels[pick]
            ts = now_iso()
            ex("INSERT INTO outcomes(application_id, outcome, occurred_at, notes) VALUES (?,?,?,?)", (aid, outcome, ts, notes))
            if outcome != "RESPONSE":
                ex("UPDATE applications SET status=?, updated_at=? WHERE application_id=?", (outcome, ts, aid))
            st.success("Recorded.")
            st.rerun()
        out_rows = q(f"""SELECT o.occurred_at, j.company, j.title, o.outcome, o.notes FROM outcomes o
                         JOIN applications a ON a.application_id=o.application_id JOIN jobs j ON j.job_id=a.job_id
                         WHERE 1=1{CW} ORDER BY o.occurred_at DESC""", CA)
        if out_rows:
            st.dataframe(pd.DataFrame(out_rows), hide_index=True, width="stretch")

# ---------------------------------------------------------------- ANALYTICS
with tab_an:
    apps = pd.DataFrame(q(f"""SELECT a.application_id, j.country, j.title, j.company, j.source, j.recommended_cv, j.campaign
                              FROM applications a JOIN jobs j ON j.job_id=a.job_id
                              WHERE a.submitted_at IS NOT NULL{CW}""", CA))
    outs = pd.DataFrame(q("SELECT application_id, outcome FROM outcomes"))
    if apps.empty:
        st.info("No submitted applications yet. Analytics appear once you log submissions and outcomes.")
    else:
        def flag(stage: set) -> pd.Series:
            ids = set(outs[outs["outcome"].isin(stage)]["application_id"]) if not outs.empty else set()
            return apps["application_id"].isin(ids)

        apps["response"] = flag({"RESPONSE", "SCREEN", "INTERVIEW", "FINAL_ROUND", "OFFER", "REJECTED"})
        apps["screen"] = flag({"SCREEN", "INTERVIEW", "FINAL_ROUND", "OFFER"})
        apps["interview"] = flag({"INTERVIEW", "FINAL_ROUND", "OFFER"})
        apps["final"] = flag({"FINAL_ROUND", "OFFER"})
        apps["offer"] = flag({"OFFER"})
        apps["role_family"] = apps["title"].map(role_family)
        n, rs, sc, iv, fr, of = (len(apps), int(apps.response.sum()), int(apps.screen.sum()), int(apps.interview.sum()),
                                 int(apps.final.sum()), int(apps.offer.sum()))
        c = st.columns(6)
        for col, (lab, val) in zip(c, [("Applications", n), ("Responses", rs), ("Screens", sc), ("Interviews", iv),
                                       ("Final rounds", fr), ("Offers", of)]):
            col.metric(lab, val)
        r = st.columns(4)
        r[0].metric("Application → screen", f"{pct(sc, n)}%")
        r[1].metric("Screen → interview", f"{pct(iv, sc)}%")
        r[2].metric("Interview → offer", f"{pct(of, iv)}%")
        r[3].metric("Application → interview", f"{pct(iv, n)}%")
        if n >= 150:
            verdict = ("rework strategy" if iv == 0 else "weak but promising" if iv == 1
                       else "healthy" if iv <= 3 else "strong")
            st.info(f"Against the 150-application experiment: {iv} interview(s) = {verdict}.")
        else:
            st.caption(f"{n}/150 applications. The 2% application→interview benchmark is only meaningful at about 150.")

        def table(col: str, title: str) -> None:
            g = apps.groupby(col).agg(applications=("application_id", "count"), screens=("screen", "sum"),
                                      interviews=("interview", "sum"), offers=("offer", "sum")).reset_index()
            g["screen_rate_pct"] = (100 * g["screens"] / g["applications"]).round(1)
            g["interview_rate_pct"] = (100 * g["interviews"] / g["applications"]).round(1)
            st.subheader(title)
            st.dataframe(g.sort_values("applications", ascending=False), hide_index=True, width="stretch")

        table("country", "By country")
        table("role_family", "By role family")
        table("company", "By company")
        table("source", "By source")
        table("recommended_cv", "By resume variant")
