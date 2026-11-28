"""Builds a complete profile from the setup wizard's answers. Pure functions (no UI, no I/O), so they are tested offline.

No-invention rule: every resume bullet becomes a FACT with exactly the user's own wording, and the resume may only reuse
those facts. Nothing is written for the user at this stage; the generator can only select and reorder what they typed."""
import re

from ..scoring import rules as R
from .presets import FRONTEND, MOBILE, ROLE_PRESETS

SKILL_GROUPS = ["programming", "data", "backend", "cloud", "ai_ml", "security"]
_HEADER = re.compile(r"^(EXPERIENCE|PROJECT|LEADERSHIP)\s*\|\s*([^|]+?)\s*(?:\|\s*(.*?))?\s*$", re.I)
_BULLET = re.compile(r"^\s*[-•*]\s+(.*\S)\s*$")
_MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def parse_entries(text: str) -> tuple[list[dict], list[str]]:
    """Reads the wizard's plain-text format:
         EXPERIENCE | Role, Company | Jan 2024 – Present
         - bullet
         PROJECT | Name | tech
         - bullet
         LEADERSHIP | Role, Organisation | dates
       Returns (entries, problems)."""
    entries, problems, cur = [], [], None
    for i, line in enumerate((text or "").splitlines(), 1):
        if not line.strip():
            continue
        m = _HEADER.match(line.strip())
        if m:
            cur = {"kind": m.group(1).lower(), "title": m.group(2).strip(), "meta": (m.group(3) or "").strip(), "bullets": []}
            entries.append(cur)
            continue
        b = _BULLET.match(line)
        if b:
            if cur is None:
                problems.append(f"line {i}: a bullet appears before any EXPERIENCE / PROJECT / LEADERSHIP line")
            else:
                cur["bullets"].append(b.group(1))
            continue
        problems.append(f"line {i}: not understood (start an entry with EXPERIENCE | ... and each bullet with '- '): {line.strip()[:50]}")
    for e in entries:
        if not e["bullets"]:
            problems.append(f"{e['kind'].upper()} '{e['title']}' has no bullets")
    return entries, problems


def _tags_for(text: str, skills_flat: list[str]) -> list[str]:
    tags = [t for t, rx in R._TAG.items() if rx.search(text)]
    low = text.lower()
    for s in skills_flat:
        if s.lower() in low:
            t = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
            if t and t not in tags:
                tags.append(t)
    return tags


def _lines(text: str) -> list[str]:
    return [ln.strip(" -•*\t") for ln in (text or "").splitlines() if ln.strip(" -•*\t")]


def build_profile(f: dict) -> dict:
    """f keys: name, email, phone, location, home_country, years, experience_wording, presets_primary, skills{group: 'a, b'},
    entries_text. Optional: linkedin, github, current_employer, current_role, employment_start (YYYY-MM), seniority_label,
    role_title, summary_sentence, presets_secondary, target_countries, extra_authorized, education_text, achievements_text,
    salary_home, notice_period."""
    skills = {g: [s.strip() for s in re.split(r"[,;\n]", (f.get("skills") or {}).get(g, "")) if s.strip()] for g in SKILL_GROUPS}
    skills = {g: v for g, v in skills.items() if v}
    flat = [s for v in skills.values() for s in v]
    entries, _problems = parse_entries(f.get("entries_text", ""))

    facts: list[dict] = []

    def add_fact(category: str, employer, text: str) -> str:
        fid = f"F-{len(facts) + 1:03d}"
        facts.append({"id": fid, "category": category, "employer": employer, "statement": text, "metric": None,
                      "tags": _tags_for(text, flat)})
        return fid

    bullet_entries, counts = [], {"experience": 0, "project": 0, "leadership": 0}
    for e in entries:
        kind = e["kind"]
        counts[kind] += 1
        n = counts[kind]
        employer = e["title"].split(",")[-1].strip() if "," in e["title"] else e["title"]
        category = "project" if kind == "project" else "experience"
        bl = [{"fact": add_fact(category, employer, b), "text": b} for b in e["bullets"]]
        if kind == "experience":
            bullet_entries.append({"key": f"E{n}", "kind": "experience", "heading": e["title"], "dates": e["meta"] or None,
                                   "bias": max(2, 7 - n), "max_bullets": 5 if n == 1 else 3, "bullets": bl})
        elif kind == "project":
            heading = f"{e['title']} | {e['meta']}" if e["meta"] else e["title"]
            bullet_entries.append({"key": f"P{n}", "kind": "project", "heading": heading, "bias": 0, "max_bullets": 2, "bullets": bl})
        else:
            bullet_entries.append({"key": f"L{n}", "kind": "leadership", "heading": e["title"], "dates": e["meta"] or None,
                                   "bias": -4, "max_bullets": 1, "bullets": bl})
    ach = _lines(f.get("achievements_text", ""))
    if ach:
        bullet_entries.append({"key": "ACH", "kind": "achievements", "bias": -2, "max_bullets": 6,
                               "bullets": [{"fact": add_fact("achievement", None, a), "text": a} for a in ach]})

    primary = [p for p in (f.get("presets_primary") or []) if p in ROLE_PRESETS]
    secondary = [p for p in (f.get("presets_secondary") or []) if p in ROLE_PRESETS and p not in primary]
    chosen = primary + secondary
    first = ROLE_PRESETS[chosen[0]] if chosen else {"label": "", "tags": [], "patterns": []}

    order = [g for g in SKILL_GROUPS if g in skills]
    top = ", ".join(flat[:6])
    sentence = (f.get("summary_sentence") or "").strip() or (f"Works with {top}." if top else "")
    variants, meta = {}, {}
    for pid in chosen:
        pr = ROLE_PRESETS[pid]
        vid = pid.upper()
        variants[vid] = list(pr["tags"])
        meta[vid] = {"headline": f"{pr['label']}  |  {' · '.join(flat[:3])}" if flat else pr["label"],
                     "summary_tail": sentence, "skill_order": order}

    def patterns(ids):
        return [p for i in ids for p in ROLE_PRESETS[i]["patterns"]]

    generic = any(ROLE_PRESETS[i].get("generic_swe") for i in chosen)
    offtarget = []
    if generic:
        for pid, pat in (("frontend", FRONTEND), ("mobile", MOBILE)):
            if pid not in chosen:
                offtarget += pat
    years = float(f.get("years") or 0)
    home = (f.get("home_country") or "").strip()
    city = (f.get("location") or "").split(",")[0].strip().lower()
    targets = [c for c in (f.get("target_countries") or []) if c != home]
    campaigns = [{"name": "HOME", "kind": "home", "countries": [home], "max_age_days": 3, "visa": "NOT_REQUIRED"}]
    if targets:
        campaigns.append({"name": "ABROAD", "kind": "abroad", "countries": targets, "max_age_days": 5, "visa": "UNCLEAR"})
    prefs = {
        "roles": {"tier1": patterns(primary), "tier2": patterns(secondary), "tier3": [], "generic_swe": generic, "offtarget": offtarget},
        "experience": {"user_years": years, "max_required_years": int(years) + 3, "reject_senior_titles": years < 6},
        "skills_have": R.derive_skills_have(skills),
        "location": {"home_cities": {city: 5} if city else {}, "home_default": 3,
                     "abroad": {c: 5 for c in targets}, "abroad_default": 2},
        "bonuses": {"ai_data_security": False, "consulting": False, "research": False},
        "campaigns": campaigns,
    }

    wording = (f.get("experience_wording") or "").strip()
    extra = [c for c in (f.get("extra_authorized") or []) if c and c != home]
    ident = {"name": (f.get("name") or "").strip(), "email": (f.get("email") or "").strip(), "phone": (f.get("phone") or "").strip(),
             "location": (f.get("location") or "").strip(), "home_country": home,
             "linkedin": (f.get("linkedin") or "").strip(), "github": (f.get("github") or "").strip(),
             "allowed_experience_wording": wording,
             "work_authorization": {home: f"Authorized to work in {home}", **{c: f"Authorized to work in {c}" for c in extra},
                                    "other": "Sponsorship required elsewhere"}}
    if (f.get("current_employer") or "").strip() and (f.get("current_role") or "").strip():
        ident["current_employer"] = f["current_employer"].strip()
        ident["current_role"] = f["current_role"].strip()
        if _MONTH.match((f.get("employment_start") or "").strip()):
            ident["employment_start"] = f["employment_start"].strip()

    answers = {}
    if (f.get("salary_home") or "").strip():
        answers["salary_home"] = f["salary_home"].strip()
    if (f.get("notice_period") or "").strip():
        answers["notice_period"] = f["notice_period"].strip()
    if wording:
        answers["years_experience"] = wording[:1].upper() + wording[1:] + "."

    return {
        "schema_version": 1, "identity": ident,
        "positioning": {"seniority": (f.get("seniority_label") or "").strip(),
                        "role": (f.get("role_title") or "").strip() or first["label"],
                        "focus_phrase": first["label"].lower() or "engineering",
                        "default_variant": chosen[0].upper() if chosen else ""},
        "education": [{"id": f"EDU-{i + 1:03d}", "statement": s} for i, s in enumerate(_lines(f.get("education_text", "")))],
        "facts": facts, "skills": skills, "resume_variants": variants, "variants_meta": meta,
        "resume_bullets": {"entries": bullet_entries}, "preferences": prefs, "links": {}, "standing_answers": [],
        "needs_human_input": ["salary expectation for other countries", "citizenship and residency questions",
                              "gender, race, disability and similar questions"],
        "forbidden_patterns": [], "prep_notes": [f"Experience: {wording}."] if wording else [], "default_answers": answers,
    }
