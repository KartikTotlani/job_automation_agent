"""Builds a tailored resume MODEL (not a file) from the user's profile.
The engine only selects, orders and trims bullets that already exist in the profile (profile.resume_bullets),
each mapped to a fact id. It never writes new claims. Nothing here is specific to any one person: headline, summary,
skill order, bias and link hints all come from the profile."""
from ..profile import load_profile
from ..scoring import rules as R

DEFAULT_SKILL_LABELS = {"programming": "Languages", "data": "Data Engineering & BI", "backend": "Backend & Databases",
                        "cloud": "Cloud & DevOps", "ai_ml": "AI/ML", "security": "Cybersecurity"}

SECTION_ORDER = ["experience", "project", "research", "leadership", "achievements"]
SECTION_TITLES = {"experience": "EXPERIENCE", "project": "PROJECTS", "research": "PUBLICATION",
                  "leadership": "LEADERSHIP & COMMUNITY", "achievements": "ACHIEVEMENTS"}


def family_of(variant_id: str | None, kb: dict) -> str:
    """Which of THIS user's resume variants a job maps to (falls back to their default, then their first)."""
    fams = list((kb.get("resume_variants") or {}).keys())
    if variant_id:
        fam = variant_id.rsplit("_V", 1)[0]
        if fam in fams:
            return fam
    default = (kb.get("positioning") or {}).get("default_variant")
    return default if default in fams else fams[0]


def load_bullets() -> dict:
    return load_profile()["resume_bullets"]


def _score(fact: dict, prio: set, text: str) -> int:
    s = 0
    for t in fact.get("tags", []):
        if t in prio:
            s += 2
        if R.tag_hits(t, text) > 0:
            s += 3
    return s


def load_links(kb: dict) -> dict:
    """Only URLs the user supplied (identity + profile.links). Anything missing is simply not linked."""
    ident = kb["identity"]
    links = {"email": "mailto:" + ident["email"], "projects": {}}
    for k in ("linkedin", "github"):
        if ident.get(k):
            links[k] = ident[k]
    data = kb.get("links") or {}
    for k in ("linkedin", "github", "leetcode", "certifications", "doi"):
        v = data.get(k)
        if isinstance(v, str) and v.startswith(("http://", "https://")):
            links[k] = v
    for k, v in (data.get("projects") or {}).items():
        if isinstance(v, str) and v.startswith(("http://", "https://")):
            links["projects"][k] = v
    if "doi" not in links:
        for f in kb["facts"]:
            doi = (f.get("publication_details") or {}).get("doi")
            if doi:
                links["doi"] = f"https://doi.org/{doi}"
                break
    return links


def _article(word: str) -> str:
    return "an" if word[:1].lower() in "aeiou" else "a"


def build_resume(job: dict, breakdown: dict, kb: dict, cfg: dict | None = None) -> dict:
    cfg = cfg or kb.get("resume_bullets") or load_bullets()
    fam = family_of(job.get("recommended_cv"), kb)
    facts = {f["id"]: f for f in kb["facts"]}
    prio = set(kb["resume_variants"][fam])
    meta = (kb.get("variants_meta") or {}).get(fam, {})
    text = f"{job.get('title', '')}\n{job.get('description') or ''}"
    low = text.lower()

    groups: dict[str, list] = {k: [] for k in SECTION_ORDER}
    for e in cfg["entries"]:
        kind = e["kind"]
        bias = (e.get("bias_by_variant") or {}).get(fam, e.get("bias", 0))
        bl = []
        for b in e["bullets"]:
            f = facts.get(b["fact"])
            if f is None:
                raise KeyError(f"profile references unknown fact {b['fact']}")
            sc = _score(f, prio, text)
            bl.append({"text": b["text"], "fact_id": b["fact"], "score": sc, "priority": sc + bias,
                       "link": b.get("link"), "link_text": b.get("link_text")})
        bl.sort(key=lambda x: -x["priority"])
        heading, dates, keep_heading = e.get("heading"), e.get("dates"), False
        if kind == "research":
            keep_heading = True
            pd = (facts.get(e["bullets"][0]["fact"]) or {}).get("publication_details") or {}
            if pd.get("title"):
                venue = f" — {pd['venue']}" if pd.get("venue") else ""
                pub = f", {pd['publisher']}" if pd.get("publisher") else ""
                doi = f" (DOI {pd['doi']})" if pd.get("doi") else ""
                heading = f"{pd['title']}{venue}{pub}{doi}"
                dates = pd.get("conference_dates") or dates
        groups[kind].append({"key": e["key"], "heading": heading, "dates": dates,
                             "bullets": bl[: e.get("max_bullets", 3)], "keep_heading": keep_heading,
                             "rank": max(x["priority"] for x in bl)})
    groups["project"] = sorted(groups["project"], key=lambda x: -x["rank"])[:3]

    sections = [{"title": SECTION_TITLES[k], "kind": k, "entries": groups[k]} for k in SECTION_ORDER if groups[k]]

    ident = kb["identity"]
    pos = kb.get("positioning") or {}
    exp = ident["allowed_experience_wording"]
    opener = " ".join(x for x in (pos.get("seniority"), pos.get("role")) if x) or "Professional"
    summary = f"{opener} with {exp}"
    employer, cur = ident.get("current_employer"), ident.get("current_role")
    if employer and cur:
        summary += f", currently {_article(cur)} {cur} at {employer}"
    summary += f". {meta.get('summary_tail', '')}".rstrip()

    labels = {**DEFAULT_SKILL_LABELS, **(kb.get("skill_labels") or {})}
    skills = []
    for key in (meta.get("skill_order") or list(kb["skills"].keys())):
        if key not in kb["skills"]:
            continue
        items = sorted(kb["skills"][key], key=lambda s: 0 if s.lower() in low else 1)
        skills.append((labels.get(key, key.replace("_", " ").title()), items))

    return {
        "family": fam, "variant_id": f"{fam}_V1",
        "header": {"name": ident["name"], "tagline": meta.get("headline", pos.get("role", "")),
                   "location": ident["location"], "email": ident["email"], "phone": ident["phone"],
                   "linkedin": ident.get("linkedin", ""), "github": ident.get("github", "")},
        "summary": summary,
        "education": [e["statement"] for e in kb["education"]],
        "sections": sections,
        "skills": skills,
        "links": load_links(kb),
    }


def trim_once(resume: dict) -> bool:
    """Remove the single lowest-priority removable bullet. The top bullet of each experience entry is protected.
    Returns False when nothing more can be removed."""
    cands = []
    for si, sec in enumerate(resume["sections"]):
        for ei, ent in enumerate(sec["entries"]):
            for bi, _b in enumerate(ent["bullets"]):
                if sec["kind"] == "experience" and bi == 0:
                    continue
                cands.append((ent["bullets"][bi]["priority"], -si, -bi, si, ei, bi))
    if not cands:
        return False
    _, _, _, si, ei, bi = min(cands)
    sec = resume["sections"][si]
    ent = sec["entries"][ei]
    del ent["bullets"][bi]
    if not ent["bullets"] and not ent.get("keep_heading"):
        del sec["entries"][ei]
    if not sec["entries"]:
        del resume["sections"][si]
    return True


def used_fact_ids(resume: dict) -> list[str]:
    seen, out = set(), []
    for sec in resume["sections"]:
        for ent in sec["entries"]:
            for b in ent["bullets"]:
                if b["fact_id"] not in seen:
                    seen.add(b["fact_id"])
                    out.append(b["fact_id"])
    return out
