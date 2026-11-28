"""Profile validation. Returns (errors, warnings). Errors block tailoring; warnings are advice.
The key rule (no invention): every resume bullet and summary sentence may only contain numbers that exist in the
facts it maps to. This runs at edit time, so a user cannot even save an invented metric."""
import re

NUM = re.compile(r"\d+(?:\.\d+)?")
FACT_CATEGORIES = {"experience", "project", "research", "achievement", "education", "skill"}
ENTRY_KINDS = {"experience", "project", "research", "leadership", "achievements"}


def _nums(s) -> set:
    return set(NUM.findall(str(s or "")))


def validate_profile(p: dict) -> tuple[list[str], list[str]]:
    errs: list[str] = []
    warns: list[str] = []
    ident = p.get("identity") or {}
    for k in ("name", "email", "phone", "location", "home_country", "allowed_experience_wording"):
        if not ident.get(k):
            errs.append(f"identity.{k} is required")
    pos = p.get("positioning") or {}
    if not pos.get("role"):
        errs.append("positioning.role is required (for example 'Data Engineer')")

    facts = p.get("facts") or []
    if not facts:
        errs.append("the profile has no facts")
    byid: dict = {}
    for f in facts:
        fid = f.get("id")
        if not fid:
            errs.append("a fact has no id")
            continue
        if fid in byid:
            errs.append(f"duplicate fact id {fid}")
        byid[fid] = f
        if not (f.get("statement") or "").strip():
            errs.append(f"fact {fid} has no statement")
        if f.get("category") not in FACT_CATEGORIES:
            errs.append(f"fact {fid}: unknown category {f.get('category')!r}")
        if not isinstance(f.get("tags", []), list):
            errs.append(f"fact {fid}: tags must be a list")

    ident_text = " ".join(str(v) for v in ident.values() if isinstance(v, (str, int, float)))
    all_text = ident_text + " " + " ".join(f"{f.get('statement', '')} {f.get('metric') or ''}" for f in facts)
    variants = p.get("resume_variants") or {}
    meta = p.get("variants_meta") or {}
    skills = p.get("skills") or {}
    if not variants:
        errs.append("no resume_variants defined")
    for fam, tags in variants.items():
        if not tags:
            errs.append(f"variant {fam} has no priority tags")
        m = meta.get(fam)
        if not m:
            errs.append(f"variant {fam} has no variants_meta (headline, summary_tail, skill_order)")
            continue
        for k in ("headline", "summary_tail"):
            if not (m.get(k) or "").strip():
                errs.append(f"variant {fam}: {k} is required")
        bad = [k for k in (m.get("skill_order") or []) if k not in skills]
        if bad:
            errs.append(f"variant {fam}: skill_order names unknown skill groups {bad}")
        extra = _nums(m.get("summary_tail")) - _nums(all_text)
        if extra:
            errs.append(f"variant {fam}: summary_tail contains numbers not found in your facts: {sorted(extra)}")
    dv = pos.get("default_variant")
    if dv and dv not in variants:
        errs.append(f"positioning.default_variant {dv!r} is not one of your resume_variants")

    seen = set()
    n_exp = 0
    for e in (p.get("resume_bullets") or {}).get("entries", []):
        key, kind = e.get("key"), e.get("kind")
        if not key:
            errs.append("a resume entry has no key")
        elif key in seen:
            errs.append(f"duplicate resume entry key {key}")
        seen.add(key)
        if kind not in ENTRY_KINDS:
            errs.append(f"entry {key}: unknown kind {kind!r}")
        if kind == "experience":
            n_exp += 1
        if kind not in ("research", "achievements") and not e.get("heading"):
            errs.append(f"entry {key}: heading is required")
        if not e.get("bullets"):
            errs.append(f"entry {key}: no bullets")
        for b in e.get("bullets", []):
            f = byid.get(b.get("fact"))
            if not f:
                errs.append(f"entry {key}: a bullet maps to an unknown fact {b.get('fact')!r}")
                continue
            if not (b.get("text") or "").strip():
                errs.append(f"entry {key}: the bullet for {b['fact']} is empty")
            allowed = _nums(f.get("statement")) | _nums(f.get("metric")) | _nums(ident_text)
            bad = _nums(b.get("text")) - allowed
            if bad:
                errs.append(f"entry {key}: the bullet for {b['fact']} contains numbers that are not in that fact: {sorted(bad)}")

    for rx in p.get("forbidden_patterns") or []:
        try:
            re.compile(rx)
        except re.error:
            errs.append(f"forbidden_patterns: invalid regex {rx!r}")
    for s in p.get("standing_answers") or []:
        try:
            re.compile(s.get("when", ""))
        except (re.error, AttributeError):
            errs.append(f"standing_answers: invalid rule {s!r}")

    prefs = p.get("preferences") or {}
    roles = prefs.get("roles") or {}
    if not roles.get("tier1"):
        errs.append("preferences.roles.tier1 is required: the roles you most want (without it no job will match)")
    for tier in ("tier1", "tier2", "tier3", "offtarget"):
        for rx in roles.get(tier) or []:
            try:
                re.compile(rx)
            except re.error:
                errs.append(f"preferences.roles.{tier}: invalid pattern {rx!r}")
    camps = prefs.get("campaigns") or []
    for c in camps:
        if not c.get("name") or c.get("kind") not in ("home", "abroad") or not c.get("countries"):
            errs.append(f"preferences.campaigns: each needs a name, a kind ('home' or 'abroad') and countries: {c!r}")
        if c.get("visa", "UNCLEAR") not in ("NOT_REQUIRED", "UNCLEAR"):
            errs.append(f"preferences.campaigns {c.get('name')}: visa must be NOT_REQUIRED or UNCLEAR")
    if not camps:
        warns.append("preferences.campaigns is empty: the default India + international campaigns from config/companies.yaml are used")
    if not isinstance((prefs.get("experience") or {}).get("user_years"), (int, float)):
        errs.append("preferences.experience.user_years is required (a number: your years of experience)")
    if not prefs.get("skills_have"):
        warns.append("preferences.skills_have is empty: every skill a posting mentions will be shown as a gap")
    if not ident.get("linkedin"):
        warns.append("no LinkedIn URL (it is shown on the resume if present)")
    da = p.get("default_answers") or {}
    for k in ("salary_home", "notice_period"):
        if not da.get(k):
            warns.append(f"default_answers.{k} is empty: that question will ask you each time")
    if n_exp == 0:
        warns.append("no experience entries: the resume will have no EXPERIENCE section (fine for a fresher with projects)")
    return errs, warns
