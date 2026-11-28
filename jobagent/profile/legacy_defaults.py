"""Kartik's pre-profile defaults.

These were hard-coded in the resume/answer code before the profile layer existed. They are used ONLY when
profile/profile.yaml does not exist yet ("legacy mode"), so nothing changes for the original user. After
`python run.py profile migrate` they live in profile/profile.yaml and this module is no longer consulted.
Nothing here may ever be applied to another user's profile."""

EMPLOYER_SHORT = "EY GDS"

POSITIONING = {
    "seniority": "Early-career",
    "role": "Data/AI Engineer",
    "focus_phrase": "data and AI engineering",
    "default_variant": "DATA_AI_CONSULTING",
}

VARIANTS_META = {
    "AI_ENGINEER": {
        "headline": "Data/AI Engineer  |  AI Agents · LLMs · RAG",
        "summary_tail": "Builds AI agents and LLM applications (EY agent-building platform, GenSec prompt-injection detection, "
                        "an LLM evaluation platform) and co-authored an IEEE-published paper on entropy-based chunking for RAG.",
        "skill_order": ["ai_ml", "programming", "data", "backend", "cloud", "security"],
    },
    "DATA_ENGINEER": {
        "headline": "Data/AI Engineer  |  Snowflake · Databricks · PySpark · Azure Data Factory",
        "summary_tail": "Builds Snowflake, Azure Data Factory and Azure Databricks (PySpark) pipelines in a medallion architecture "
                        "with CDC and reconciliation logic, plus Streamlit and Power BI reporting; also builds AI agents on EY's internal platform.",
        "skill_order": ["data", "programming", "cloud", "backend", "ai_ml", "security"],
    },
    "AI_SECURITY": {
        "headline": "Data/AI Engineer  |  AI Security · LLM Security · Threat Intelligence",
        "summary_tail": "Built GenSec, an LLM-assisted tool for prompt injection detection and content safety, and a real-time ML-based "
                        "network intrusion detection system (IEEE CodeClash 2025 1st Runner-Up); experience in threat intelligence, "
                        "attack surface management and CTFs; co-authored an IEEE paper on RAG for low-parameter LLMs.",
        "skill_order": ["security", "ai_ml", "programming", "backend", "cloud", "data"],
    },
    "BACKEND_CLOUD": {
        "headline": "Data/AI Engineer  |  Python · Golang · APIs · Cloud",
        "summary_tail": "Builds backend and cloud systems in Python and Golang (REST APIs, OCI, Azure, AWS, ScyllaDB, MongoDB, MySQL), "
                        "including an API adapter library translated to Golang (~25% faster API responses) and a Java-to-Python migration at Quick Heal.",
        "skill_order": ["programming", "backend", "cloud", "data", "ai_ml", "security"],
    },
    "DATA_AI_CONSULTING": {
        "headline": "Data/AI Engineer  |  Enterprise AI Agents · Data Pipelines · Power BI",
        "summary_tail": "Builds enterprise data and AI-agent solutions at EY GDS for tax and program-management workflows, with "
                        "Snowflake/Databricks pipelines and Power BI reporting; led a 51-member GDGC core team.",
        "skill_order": ["data", "ai_ml", "programming", "cloud", "backend", "security"],
    },
}

DEFAULT_ANSWERS = {
    "salary_home": "INR 12 LPA or above.",
    "notice_period": "One month (standard).",
    "years_experience": "2+ years of combined professional and internship engineering experience; "
                        "full-time at EY GDS since January 2026.",
    "years_experience_facts": ["EY-001"],
    "leadership": {
        "text": "As GDGC PCCOE Lead (Sept 2024 – Oct 2025), I led a core team of 51 to organize technical workshops (GCP, Unity) "
                "and events such as the AlphaByte 2.0 National Hackathon, and guided projects including the Google Solution "
                "Challenge, reaching 600+ students.",
        "fact": "LEAD-001",
    },
}

PREP_NOTES = [
    "For the EY AI agents, no scale, user or cost-saving numbers are on record. Describe what they do; do not invent impact.",
    "Experience: 2+ years of combined professional and internship engineering experience; full-time at EY GDS since January 2026.",
    "Research: you are 4th of 4 co-authors on the IEEE ICICI 2026 paper.",
]

FORBIDDEN_PATTERNS = [
    r"2\+\s*years[^.]*full[- ]?time",
    r"full[- ]?time[^.]*2\+\s*years",
    r"first[- ]author|lead author|principal author",
    r"\bdata analyst\b|\bbusiness analyst\b|\bfresher\b",
]

BIAS_BY_VARIANT = {
    "GDGC": {"DATA_AI_CONSULTING": 3},
    "OWASP": {"AI_SECURITY": 4},
    "RES": {"AI_ENGINEER": 8, "AI_SECURITY": 8, "DATA_AI_CONSULTING": 3, "DATA_ENGINEER": 1, "BACKEND_CLOUD": 0},
}

# Kartik's job-search preferences, exactly as they were hard-coded in scoring/rules.py.
PREFERENCES = {
    "roles": {
        "tier1": [
            r"\b(applied\s+)?ai\s+(engineer|platform|automation|developer)",
            r"\bgen\s?ai\b", r"\bgenerative\s+ai\b", r"\bllm\b",
            r"\bdata\s+engineer", r"\bcloud\s+data", r"\bdata\s+platform",
            r"\b(ai|ml|llm|genai|machine learning)\b.*\bsecurity\b", r"\bsecurity\b.*\b(ai|llm|ml|genai)\b",
        ],
        "tier2": [
            r"analytics\s+engineer", r"\b(ml|machine\s+learning)\s+(engineer|developer)",
            r"\b(data|ai|technology)\s*(&|and)?\s*(ai\s+)?consultant", r"\bai\s+consultant",
            r"\bcloud\s+engineer", r"\bbackend\s+(engineer|developer)|\bback-end\b",
            r"\b(devops|site reliability|sre)\b", r"\binfrastructure engineer", r"\bforward[- ]deployed",
            r"\b(ai|data)\s+(risk|governance)", r"\bcyber\s?security\s+engineer|\bsecurity\s+engineer",
        ],
        "tier3": [r"\b(data|business|technology|strategy|risk|financial)\s+analyst", r"analytics\s+consultant"],
        "generic_swe": True,
        "offtarget": [r"\b(front[- ]?end|ios|android|mobile|embedded|firmware|hardware|graphics|game|designer|ui engineer)\b"],
    },
    "experience": {"user_years": 1, "max_required_years": 4, "reject_senior_titles": True},
    "skills_have": [
        "python", "c++", "sql", "golang", "java", "javascript", "typescript", "azure data factory", "databricks",
        "pyspark/spark", "snowflake", "power bi", "streamlit", "pandas", "numpy", "node.js", "mongodb", "mysql", "scylladb",
        "rest apis", "azure", "aws", "oci", "git", "scikit-learn", "tensorflow", "rag", "llms", "hugging face",
        "machine learning", "deep learning", "ai agents", "llm evaluation", "prompt injection", "threat intelligence",
        "network security", "etl/data pipelines", "medallion", "cdc",
    ],
    "location": {
        "home_cities": {"pune": 5, "bengaluru": 4, "bangalore": 4, "hyderabad": 4}, "home_default": 3,
        "abroad": {"UAE": 5, "Ireland": 5, "UK": 5, "Germany": 5, "Netherlands": 5, "Singapore": 3, "Australia": 3,
                   "Canada": 3, "USA": 1},
        "abroad_default": 2,
    },
    "bonuses": {"ai_data_security": True, "consulting": True, "research": True},
}

# fact id -> (links key, visible word that becomes the hyperlink)
BULLET_LINKS = {
    "ACH-004": ("leetcode", "LeetCode"),
    "ACH-005": ("certifications", "Oracle Cloud Infrastructure 2025"),
}


def apply_bullet_defaults(bullets: dict) -> None:
    """Injects the per-variant bias and link hints that used to be hard-coded in the builder/PDF code."""
    for e in bullets.get("entries", []):
        if e.get("key") in BIAS_BY_VARIANT:
            e.setdefault("bias_by_variant", dict(BIAS_BY_VARIANT[e["key"]]))
        for b in e.get("bullets", []):
            if b.get("fact") in BULLET_LINKS:
                link, word = BULLET_LINKS[b["fact"]]
                b.setdefault("link", link)
                b.setdefault("link_text", word)
