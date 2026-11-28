"""Scoring engine. Rubric (base 100): role 25, experience 20, sponsorship 20, skills 15, company 10,
freshness 5, location 5. Bonuses (each switchable in the profile): +5 AI/data/security, +3 consulting, +3 brand,
+3 verified sponsorship, +2 research. Cap 100.
Everything personal (roles, skills, experience level, cities, bonuses) comes from the user's profile via rules.configure().
Evidence for the 'why' comes only from the user's verified facts."""
from datetime import datetime

from ..profile.helpers import is_authorized_here
from . import rules as R


def _reject(reason: str, detail: str = "") -> dict:
    return {"decision": "REJECT", "reject_reason": reason, "detail": detail}


def fte_years(kb: dict, now: datetime) -> float:
    start = kb["identity"].get("employment_start")
    if not start:
        return 0.0          # students / people between jobs have no current full-time start date
    y, m = start.split("-")
    months = (now.year - int(y)) * 12 + (now.month - int(m))
    return max(0.0, round(months / 12, 2))


def _evidence(kb: dict, text: str, limit: int = 4):
    scored = []
    for f in kb["facts"]:
        hits = sum(1 for t in f.get("tags", []) if t not in R.GENERIC_TAGS and R.tag_hits(t, text) > 0)
        if hits:
            scored.append((hits, f))
    scored.sort(key=lambda x: -x[0])
    return [f for _, f in scored[:limit]]


def _pick_cv(kb: dict, title: str, text: str, tier: str | None) -> str:
    best, best_score = None, 0
    for fam, tags in kb["resume_variants"].items():
        s = sum(R.tag_hits(t, text) + 3 * R.tag_hits(t, title) for t in tags)
        if s > best_score:
            best, best_score = fam, s
    if best is None:
        best = (kb.get("positioning") or {}).get("default_variant") or next(iter(kb["resume_variants"]))
    return f"{best}_V1"


def score_job(job: dict, kb: dict, now: datetime) -> dict:
    R.configure(kb)
    ex = R.experience_prefs()
    title = job["title"] or ""
    desc = job.get("description") or ""
    text = f"{title}\n{desc}"
    country = job.get("country") or ""
    india = is_authorized_here(job, kb)     # no sponsorship needed here (name kept from the original single-user version)

    # ---- hard filters ----
    if R.INTERN_TITLE.search(title):
        return _reject("internship", title)
    if ex["reject_senior_titles"] and (R.SENIOR_TITLE.search(title) or R.LEVEL_TITLE.search(title)):
        return _reject("seniority_title", title)
    tier, role_pts = R.role_tier(title, text)
    if tier is None:
        return _reject("unrelated_role", title)
    m = R.CITIZEN.search(text)
    if m:
        return _reject("citizenship_or_clearance", R.snippet(text, m))
    if india:
        visa_status, visa_evidence = "NOT_REQUIRED", f"Candidate is authorized to work in {country or 'this country'}."
    else:
        visa_status, visa_evidence = R.detect_sponsorship(text)
        if visa_status == "NO":
            return _reject("no_sponsorship", visa_evidence)
    deg = R.degree_blocker(text)
    if deg:
        return _reject("degree_required", deg)
    yrs = R.min_years(text)
    entry = R.is_entry_friendly(title, text)
    if yrs is not None and yrs >= ex["max_required_years"] and not entry:
        return _reject("experience_4plus", f"{yrs}+ years requested")     # reason name kept for compatibility

    # ---- points ----
    u = ex["user_years"]
    if yrs is None:
        exp_pts = 14
    elif yrs <= u:
        exp_pts = 20
    elif yrs == u + 1:
        exp_pts = 17
    elif yrs == u + 2:
        exp_pts = 10
    else:
        exp_pts = 6  # well above your level but flagged entry-friendly

    if india or visa_status == "VERIFIED":
        spons_pts = 20
    elif visa_status == "LIKELY":
        spons_pts = 15
    else:
        spons_pts = R.COUNTRY_UNCLEAR_PTS.get(country, 4)

    matches, gaps = R.skill_match(text)
    mm, gg = len(matches), len(gaps)
    if mm + gg == 0:
        skill_pts = 7
    else:
        skill_pts = round(15 * mm / (mm + gg))
        if mm < 2:
            skill_pts = min(skill_pts, 5)

    ctype = job.get("company_type")
    brand = (job.get("company") or "").lower() in R.BRANDS
    comp_pts = min(10, R.TYPE_PTS.get(ctype, 5) + (2 if brand else 0))

    age = max(0.0, (now - datetime.fromisoformat(job["posted_at"])).total_seconds() / 86400)
    fresh_pts = 5 if age <= 1 else 4 if age <= 3 else 2
    loc_pts = R.location_points(country, job.get("location") or "")

    base = role_pts + exp_pts + spons_pts + skill_pts + comp_pts + fresh_pts + loc_pts

    sig = R.signals(text)
    bonuses = {}
    if R.bonus_enabled("ai_data_security") and sum(1 for v in sig.values() if v >= 2) >= 2:
        bonuses["ai_data_security"] = 5
    if R.bonus_enabled("consulting") and R._rx(r"consult|enterprise|stakeholder|client[- ]facing").search(text):
        bonuses["consulting"] = 3
    if brand:
        bonuses["brand"] = 3
    if not india and visa_status == "VERIFIED":
        bonuses["verified_sponsorship"] = 3
    if R.bonus_enabled("research") and R._rx(r"research|publication|\brag\b|retrieval|\bllms?\b").search(text):
        bonuses["research"] = 2
    score = min(100, base + sum(bonuses.values()))

    # ---- explanation (facts only) ----
    ev = _evidence(kb, text)
    why = []
    why.append(f"{mm}/{mm + gg} technical terms in the posting match your stack." if mm + gg
               else "No specific tech stack listed in the posting.")
    if matches:
        why.append("Matches: " + ", ".join(matches[:6]) + ".")
    for f in ev[:3]:
        who = f.get("employer") or f["category"].title()
        why.append(f"{who}: {f['statement'][:80].rstrip()}... [{f['id']}]")

    weak = []
    fte = fte_years(kb, now)
    if yrs is not None and yrs >= u + 1:
        ident = kb["identity"]
        emp = ident.get("employer_short") or ident.get("current_employer") or "your current employer"
        weak.append(f"Job requests {yrs}+ years; you have ~{fte:.1f} year full-time at {emp} "
                    f"({ident.get('allowed_experience_wording', 'see your profile')}).")
    if gaps:
        weak.append("Not on your CV: " + ", ".join(gaps[:5]) + ".")
    if not india and visa_status == "UNCLEAR":
        weak.append("Sponsorship not stated for this vacancy; verify before applying.")
    if tier == "TIER3":
        weak.append("Generic software role with no clear focus on your target areas." if R.GENERIC_SWE.search(title)
                    else "Role is analyst-leaning rather than engineering.")

    risk_n = (2 if yrs and yrs >= u + 2 else 1 if yrs == u + 1 else 0) + (1 if (not india and visa_status == "UNCLEAR") else 0) \
        + (1 if gg > mm else 0)
    risk = "Low" if risk_n == 0 else "Medium" if risk_n <= 2 else "High"

    return {
        "decision": "SCORE", "score": score, "label": R.label_for(score), "role_tier": tier,
        "points": {"role": role_pts, "experience": exp_pts, "sponsorship": spons_pts, "skills": skill_pts,
                   "company": comp_pts, "freshness": fresh_pts, "location": loc_pts},
        "bonuses": bonuses, "why": " ".join(why), "weakness": " ".join(weak) or "No major gaps detected.",
        "visa_status": visa_status, "visa_evidence": visa_evidence, "min_years": yrs, "risk": risk,
        "recommended_cv": _pick_cv(kb, title, text, tier), "key_matches": matches, "key_gaps": gaps,
        "evidence_fact_ids": [f["id"] for f in ev],
    }
