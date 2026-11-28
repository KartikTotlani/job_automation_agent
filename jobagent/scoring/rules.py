"""Deterministic rules: hard filters, role tiers, experience parsing, sponsorship evidence, skill vocab.
Pure logic (no I/O). Everything personal (target roles, skills you have, experience level, home city, bonuses) comes from the
user's PROFILE via configure(kb). A profile with no preferences matches nothing (and `profile check` says why): it never
falls back to another person's settings."""
import re


def _rx(p: str) -> re.Pattern:
    return re.compile(p, re.I)


# ---------------- title rules (generic) ----------------
SENIOR_TITLE = _rx(r"\b(senior|sr\.?|staff|principal|lead|head|director|manager|vp|vice president|architect|distinguished|fellow|iii|iv)\b")
INTERN_TITLE = _rx(r"\b(intern|interns|internship|apprentice|apprenticeship|working student|werkstudent|co-?op)\b")
# 'Software Engineer 3', 'Engineer III' etc. are senior levels; level 2 and below are allowed.
LEVEL_TITLE = _rx(r"\b(engineer|developer|sde|analyst|scientist)\s*(iii|iv|v|3|4|5|6)\b")
ENTRY_TITLE = _rx(r"\b(junior|jr\.?|graduate|entry[- ]level|early[- ]career|new grad|fresher|associate)\b")
ENTRY_TEXT = _rx(r"entry[- ]level|early[- ]career|new grads?|recent graduates?|0\s*[-–]\s*2\s+years|fresher")
GENERIC_SWE = _rx(r"\b(software\s+(engineer|developer)|sde|full[- ]?stack|python\s+developer|platform\s+engineer)\b")

SIG_AI = _rx(r"\b(ai|llms?|genai|machine learning|ml|rag|nlp|agents?|agentic)\b")
SIG_DATA = _rx(r"\b(data|etl|elt|snowflake|databricks|spark|pipelines?|warehouse|analytics|sql)\b")
SIG_SEC = _rx(r"(security|cyber|threat|vulnerab|owasp|siem|intrusion|prompt injection)")


# ---------------- per-user configuration ----------------
_STATE: dict = {"kb_id": None, "configured": False}


def _compile(patterns) -> list:
    out = []
    for p in patterns or []:
        try:
            out.append(_rx(p))
        except re.error:
            continue
    return out


def _apply_prefs(prefs: dict, home_country: str | None) -> None:
    roles = prefs.get("roles") or {}
    _STATE.update(
        t1=_compile(roles.get("tier1")), t2=_compile(roles.get("tier2")), t3=_compile(roles.get("tier3")),
        offtarget=_compile(roles.get("offtarget")), generic_swe=bool(roles.get("generic_swe")),
        experience={"user_years": 1, "max_required_years": 4, "reject_senior_titles": True, **(prefs.get("experience") or {})},
        skills_have=set(prefs.get("skills_have") or []),
        location=prefs.get("location") or {}, bonuses=prefs.get("bonuses") or {},
        home_country=home_country, configured=True)


def configure(kb: dict) -> None:
    """Loads THIS user's role/skill/location/experience preferences from their profile (cached per profile object)."""
    if _STATE["configured"] and _STATE["kb_id"] == id(kb):
        return
    _apply_prefs(kb.get("preferences") or {}, (kb.get("identity") or {}).get("home_country"))
    _STATE["kb_id"] = id(kb)


def _ensure() -> None:
    if not _STATE["configured"]:
        # Nothing configured yet (an old caller): behave as the original single-user setup always did.
        from ..profile.legacy_defaults import PREFERENCES
        _apply_prefs(PREFERENCES, "India")


def experience_prefs() -> dict:
    _ensure()
    return _STATE["experience"]


def bonus_enabled(name: str) -> bool:
    _ensure()
    return bool(_STATE["bonuses"].get(name))


def signals(text: str) -> dict:
    return {"ai": len(SIG_AI.findall(text)), "data": len(SIG_DATA.findall(text)), "sec": len(SIG_SEC.findall(text))}


def role_tier(title: str, text: str):
    """Returns (tier_label, points) or (None, 0) when the role is not one the user wants.
    Titles saying 'Analyst' are not auto-rejected: it depends entirely on the user's own role lists."""
    _ensure()
    s = _STATE
    if any(r.search(title) for r in s["t1"]):
        return "TIER1", 25
    if any(r.search(title) for r in s["t2"]):
        return "TIER2", 17
    if s["generic_swe"] and GENERIC_SWE.search(title):
        if any(r.search(title) for r in s["offtarget"]):
            return None, 0
        sg = signals(text)
        return ("TIER2", 14) if (sg["ai"] >= 2 or sg["data"] >= 3 or sg["sec"] >= 2) else ("TIER3", 8)
    if any(r.search(title) for r in s["t3"]):
        return "TIER3", 9
    return None, 0


def title_passes(title: str) -> bool:
    """Cheap title-only pre-check, used before downloading job descriptions."""
    _ensure()
    if INTERN_TITLE.search(title):
        return False
    if _STATE["experience"]["reject_senior_titles"] and (SENIOR_TITLE.search(title) or LEVEL_TITLE.search(title)):
        return False
    return role_tier(title, "")[0] is not None


# ---------------- experience ----------------
_YEARS = re.compile(r"(\d{1,2})(?:\s*(?:-|–|to)\s*(\d{1,2}))?\s*\+?\s*(?:years?|yrs?)", re.I)


def min_years(text: str):
    """First 'N years' mention that is clearly about experience. None if unspecified."""
    for m in _YEARS.finditer(text):
        ctx = text[max(0, m.start() - 40): m.end() + 60].lower()
        if "experience" in ctx:
            return int(m.group(1))
    return None


def is_entry_friendly(title: str, text: str) -> bool:
    return bool(ENTRY_TITLE.search(title) or ENTRY_TEXT.search(text))


# ---------------- blockers ----------------
CITIZEN = _rx(r"(u\.?s\.?\s+citizen|citizenship\s+(is\s+)?required|must\s+be\s+a\s+(u\.?s\.?\s+)?(citizen|national)|security\s+clearance|(secret|ts/sci)\s+clearance|eligible\s+for\s+(a\s+)?\w*\s*clearance)")


def snippet(text: str, m: re.Match, w: int = 70) -> str:
    return " ".join(text[max(0, m.start() - w): m.end() + w].split())


def degree_blocker(text: str):
    for m in re.finditer(r"(ph\.?d|doctorate|master'?s|m\.?tech)", text, re.I):
        ctx = text[max(0, m.start() - 50): m.end() + 50]
        if re.search(r"\b(required|must|mandatory|minimum)\b", ctx, re.I) and not re.search(
                r"(preferred|plus|bonus|nice to have|or equivalent|or bachelor|bachelor)", ctx, re.I):
            return " ".join(ctx.split())
    return None


# ---------------- sponsorship evidence ----------------
NO_SPONSOR = [_rx(p) for p in [
    r"\bno\s+(visa\s+)?sponsorship",
    r"(do|does)\s+not\s+(offer|provide|support)\s+(visa\s+)?sponsorship",
    r"unable\s+to\s+(offer|provide|support)\s+(visa\s+)?sponsorship",
    r"not\s+(be\s+)?able\s+to\s+sponsor", r"(will|can)\s*not\s+sponsor", r"cannot\s+sponsor",
    r"sponsorship\s+(is\s+)?not\s+(available|offered|provided)",
    r"without\s+(requiring\s+)?(visa\s+)?sponsorship",
    r"(must|should)\s+(already\s+)?(have|hold)\s+(the\s+)?(existing\s+)?right\s+to\s+work",
    r"not\s+eligible\s+for\s+(visa\s+)?sponsorship",
]]
YES_SPONSOR = [_rx(p) for p in [
    r"visa\s+sponsorship\s+(is\s+|are\s+)?(available|provided|offered|supported)",
    r"(offer|offers|provide|provides|support|supports|sponsor|sponsors)\s+(skilled\s+worker\s+|work\s+|employment\s+)?(visas?|work permits?)",
    r"(we|will)\s+(can\s+|will\s+)?sponsor\s+(a\s+|your\s+)?(work\s+)?(visa|permit)",
    r"(relocation|relocate)[^.]{0,40}visa|visa[^.]{0,40}relocation",
    r"sponsorship\s+(is\s+)?(available|offered|provided)",
]]


def _first(patterns, text):
    for p in patterns:
        m = p.search(text)
        if m:
            return m
    return None


_NEGATION = re.compile(r"\b(no|not|unable|cannot|never|without)\b|n't", re.I)


def _valid_yes(text: str):
    """First positive-sponsorship phrase that is not itself negated (e.g. 'unable to offer visa ...')."""
    for p in YES_SPONSOR:
        for m in p.finditer(text):
            if not _NEGATION.search(text[max(0, m.start() - 30): m.start() + 12]):
                return m
    return None


def detect_sponsorship(text: str):
    """Returns (status, evidence). Never upgrades a country-level possibility to VERIFIED."""
    no = _first(NO_SPONSOR, text)
    yes = _valid_yes(text)
    if no and yes:
        return "UNCLEAR", f"Conflicting: {snippet(text, no)} || {snippet(text, yes)}"
    if no:
        return "NO", snippet(text, no)
    if yes:
        return "VERIFIED", snippet(text, yes)
    return "UNCLEAR", ""


# Points when sponsorship is UNCLEAR: the country makes employer sponsorship feasible, but it is NOT verified for this vacancy.
COUNTRY_UNCLEAR_PTS = {"UAE": 12, "Ireland": 12, "Germany": 12, "Netherlands": 10, "UK": 8,
                       "Singapore": 8, "Australia": 6, "Canada": 6, "USA": 3}


def location_points(country: str, location: str) -> int:
    """Home market: points by the user's preferred cities. Elsewhere: points by the user's country ranking."""
    _ensure()
    loc = _STATE["location"]
    home = _STATE.get("home_country")
    if home and country == home:
        low = (location or "").lower()
        hits = [pts for city, pts in (loc.get("home_cities") or {}).items() if city.lower() in low]
        return max(hits) if hits else loc.get("home_default", 3)
    return (loc.get("abroad") or {}).get(country, loc.get("abroad_default", 2))


# ---------------- company ----------------
TYPE_PTS = {"AI": 8, "CYBER": 8, "FINTECH": 7, "SAAS": 7, "PRODUCT": 7, "CONSULTING": 6, "STARTUP": 6, "SERVICES": 3}
BRANDS = {"stripe", "databricks", "atlassian", "cloudflare", "datadog", "mongodb", "okta", "twilio", "confluent",
          "gitlab", "snyk", "anthropic", "openai", "palantir", "postman", "razorpay", "cred", "intercom",
          "monzo", "wise", "notion", "ramp", "cohere", "mistral", "elastic", "fivetran"}

# ---------------- skills ----------------
# One shared vocabulary. Which of these the USER has comes from their profile (preferences.skills_have).
CANDIDATE_TERMS = {
    "python": r"\bpython\b", "c++": r"c\+\+", "sql": r"\bsql\b", "golang": r"\bgolang\b",
    "java": r"\bjava\b(?!script)", "javascript": r"\bjavascript\b", "typescript": r"\btypescript\b",
    "azure data factory": r"data factory|\badf\b", "databricks": r"databricks", "pyspark/spark": r"pyspark|\bspark\b",
    "snowflake": r"snowflake", "power bi": r"power\s?bi", "streamlit": r"streamlit", "pandas": r"\bpandas\b",
    "numpy": r"\bnumpy\b", "node.js": r"node\.?js", "mongodb": r"mongo\s?db", "mysql": r"\bmysql\b",
    "scylladb": r"scylla", "rest apis": r"rest(ful)?\s+apis?|\bapis?\b", "azure": r"\bazure\b", "aws": r"\baws\b",
    "oci": r"\boci\b|oracle cloud", "git": r"\bgit\b", "scikit-learn": r"scikit|sklearn", "tensorflow": r"tensorflow",
    "rag": r"\brag\b|retrieval[- ]augmented", "llms": r"\bllms?\b|large language", "hugging face": r"hugging\s?face",
    "machine learning": r"machine learning|\bml\b", "deep learning": r"deep learning",
    "ai agents": r"\bagents?\b|agentic", "llm evaluation": r"\bevals?\b|llm evaluation",
    "prompt injection": r"prompt injection", "threat intelligence": r"threat intel",
    "network security": r"network security|intrusion", "etl/data pipelines": r"\betl\b|\belt\b|data pipelines?",
    "medallion": r"medallion", "cdc": r"\bcdc\b|change data capture",
}
GAP_TERMS = {
    "kubernetes": r"kubernetes|\bk8s\b", "docker": r"\bdocker\b", "terraform": r"terraform", "kafka": r"\bkafka\b",
    "airflow": r"airflow", "dbt": r"\bdbt\b", "scala": r"\bscala\b", "rust": r"\brust\b", "react": r"\breact\b",
    "gcp": r"\bgcp\b|google cloud", "bigquery": r"bigquery", "redshift": r"redshift", "pytorch": r"pytorch",
    "langchain": r"langchain", "mlops": r"mlops", "ci/cd": r"ci/cd|\bcicd\b", "microservices": r"microservices?",
    "graphql": r"graphql", "elasticsearch": r"elasticsearch", "redis": r"\bredis\b", "postgresql": r"postgres(ql)?",
    "c#/.net": r"\bc#|\.net\b", "spring": r"spring boot|\bspring\b", "tableau": r"tableau", "hadoop": r"hadoop",
    "flink": r"\bflink\b", "cassandra": r"cassandra", "vector database": r"vector (db|database)|pinecone|weaviate|faiss",
}
_VOCAB_RX = {k: re.compile(v, re.I) for k, v in {**CANDIDATE_TERMS, **GAP_TERMS}.items()}


def derive_skills_have(skills: dict) -> list[str]:
    """Vocabulary terms that appear in the skill names a user listed. Used when a profile is created (and is editable)."""
    text = " ; ".join(s for items in (skills or {}).values() for s in items)
    return [k for k, rx in _VOCAB_RX.items() if rx.search(text)]


def skill_match(text: str):
    """(matches, gaps): vocabulary terms the posting mentions that the user HAS / does NOT have."""
    _ensure()
    have = _STATE["skills_have"]
    found = [k for k, rx in _VOCAB_RX.items() if rx.search(text)]
    return [k for k in found if k in have], [k for k in found if k not in have]


# ---------------- CV variant / fact evidence ----------------
TAG_PATTERNS = {
    "ai-agents": r"\bagent(s|ic)?\b", "llm": r"\bllms?\b|large language", "rag": r"\brag\b|retrieval",
    "ai-security": r"ai security|llm security|prompt injection|model security", "llm-evaluation": r"\bevals?\b|evaluation",
    "ml": r"machine learning|\bml\b", "python": r"\bpython\b", "enterprise-ai": r"enterprise", "snowflake": r"snowflake",
    "databricks": r"databricks", "pyspark": r"pyspark|\bspark\b", "adf": r"data factory|\badf\b",
    "etl": r"\betl\b|\belt\b|data pipelines?", "cdc": r"\bcdc\b|change data capture", "power-bi": r"power\s?bi",
    "cloud": r"\b(azure|aws|gcp|cloud)\b", "prompt-injection": r"prompt injection", "hallucination": r"hallucinat",
    "threat-intelligence": r"threat intel", "ids": r"intrusion|\bids\b", "security": r"security|cyber", "ctf": r"\bctf\b",
    "golang": r"\bgolang\b", "api": r"\bapis?\b|\brest\b", "database": r"database|\bsql\b|nosql", "backend": r"backend|back-end",
    "oci": r"\boci\b|oracle cloud", "scylladb": r"scylla", "ey": r"consult", "reporting": r"reporting|dashboard|\bbi\b",
    "workflow-automation": r"workflow|automation", "leadership": r"\blead|mentor", "data-engineering": r"data engineer",
    "medallion": r"medallion", "streamlit": r"streamlit", "research": r"research|publication",
}
_TAG = {k: re.compile(v, re.I) for k, v in TAG_PATTERNS.items()}


# Tags too generic to count as evidence of fit (they appear in almost every job description).
GENERIC_TAGS = {"enterprise-ai", "workflow-automation", "leadership", "ey", "reporting", "cloud", "api", "python",
                "security", "database", "backend", "research", "award", "dsa", "community", "ml", "integration",
                "project-management", "workflow-orchestration", "automation", "ey", "fintech", "platform", "scoring",
                "hackathon", "dashboard", "fullstack", "rest-api", "debugging", "migration"}


def tag_hits(tag: str, text: str) -> int:
    rx = _TAG.get(tag) or re.compile(re.escape(tag.replace("-", " ")), re.I)
    return len(rx.findall(text))


def label_for(score: int) -> str:
    if score >= 90:
        return "APPLY IMMEDIATELY"
    if score >= 80:
        return "HIGH PRIORITY"
    if score >= 70:
        return "APPLY IF LOW FRICTION"
    if score >= 60:
        return "WATCHLIST"
    return "DO NOT APPLY"
