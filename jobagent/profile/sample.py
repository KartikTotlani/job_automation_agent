"""A fictional second user ('Asha Rao'). Used by tests to prove nothing of the original user leaks into someone else's
resume or answers, and as a template for what the onboarding wizard must produce."""


def sample_profile() -> dict:
    return {
        "schema_version": 1,
        "identity": {
            "name": "Asha Rao", "email": "asha.rao@example.com", "phone": "+91 90000 00000",
            "location": "Bengaluru, Karnataka, India", "home_country": "India",
            "linkedin": "https://www.linkedin.com/in/asha-rao-example", "github": "",
            "current_employer": "Brightleaf Retail", "current_role": "Data Analyst", "employment_start": "2022-07",
            "allowed_experience_wording": "2+ years of professional data and analytics experience",
            "work_authorization": {"India": "Authorized to work in India", "other": "Sponsorship required elsewhere"},
        },
        "positioning": {"seniority": "Early-career", "role": "Data Analyst", "focus_phrase": "data and analytics",
                        "default_variant": "ANALYTICS"},
        "education": [{"id": "EDU-001", "statement": "B.Sc. Statistics, Mysore University (2019-2022)"}],
        "facts": [
            {"id": "S-001", "category": "experience", "employer": "Brightleaf Retail",
             "statement": "Built SQL and Python pipelines that load daily sales data into a warehouse and reconcile it against store reports.",
             "metric": "~20% faster daily load", "tags": ["sql", "python", "etl", "data-engineering"]},
            {"id": "S-002", "category": "experience", "employer": "Brightleaf Retail",
             "statement": "Built weekly sales dashboards in Tableau for regional managers.",
             "metric": None, "tags": ["tableau", "dashboards", "reporting"]},
            {"id": "S-003", "category": "project",
             "statement": "Built a churn-prediction model with scikit-learn on public telecom data.",
             "metric": "0.81 AUC", "tags": ["ml", "python", "scikit-learn"]},
            {"id": "S-004", "category": "achievement",
             "statement": "Won first place in the college data hackathon 2024.", "metric": None, "tags": ["hackathon"]},
        ],
        "skills": {"programming": ["Python", "SQL"], "data": ["Tableau", "scikit-learn"]},
        "resume_variants": {"ANALYTICS": ["sql", "python", "etl", "dashboards", "tableau", "reporting"],
                            "ML": ["ml", "python", "scikit-learn"]},
        "variants_meta": {
            "ANALYTICS": {"headline": "Data Analyst  |  SQL · Python · Tableau",
                          "summary_tail": "Builds SQL and Python data pipelines and Tableau dashboards for retail teams.",
                          "skill_order": ["data", "programming"]},
            "ML": {"headline": "Data Analyst  |  Python · scikit-learn",
                   "summary_tail": "Builds Python data pipelines and a churn-prediction model with scikit-learn.",
                   "skill_order": ["programming", "data"]},
        },
        "resume_bullets": {"entries": [
            {"key": "BL", "kind": "experience", "heading": "Data Analyst — Brightleaf Retail, Bengaluru",
             "dates": "Jul 2022 – Present", "bias": 5, "max_bullets": 3, "bullets": [
                 {"fact": "S-001", "text": "Built SQL and Python pipelines that load daily sales data into a warehouse and reconcile it against store reports, cutting daily load time by ~20%."},
                 {"fact": "S-002", "text": "Built weekly sales dashboards in Tableau for regional managers."}]},
            {"key": "CHURN", "kind": "project", "heading": "Churn prediction | scikit-learn", "bias": 0, "max_bullets": 1,
             "bullets": [{"fact": "S-003", "text": "Built a churn-prediction model with scikit-learn on public telecom data (0.81 AUC)."}]},
            {"key": "ACH", "kind": "achievements", "bias": -2, "max_bullets": 3,
             "bullets": [{"fact": "S-004", "text": "First place – college data hackathon (2024)"}]},
        ]},
        "preferences": {
            "roles": {"tier1": [r"\banalytics\s+engineer", r"\bdata\s+analyst", r"\bbi\s+developer"],
                      "tier2": [r"\bdata\s+engineer"], "tier3": [r"\bbusiness\s+analyst"],
                      "generic_swe": False, "offtarget": []},
            "experience": {"user_years": 2, "max_required_years": 5, "reject_senior_titles": True},
            "skills_have": ["python", "sql", "tableau", "scikit-learn"],
            "location": {"home_cities": {"bengaluru": 5, "bangalore": 5}, "home_default": 3, "abroad": {"Germany": 4},
                         "abroad_default": 2},
            "bonuses": {"ai_data_security": False, "consulting": False, "research": False},
            "campaigns": [
                {"name": "HOME", "kind": "home", "countries": ["India"], "max_age_days": 3, "visa": "NOT_REQUIRED"},
                {"name": "ABROAD", "kind": "abroad", "countries": ["Germany"], "max_age_days": 5, "visa": "UNCLEAR"},
            ],
        },
        "links": {}, "standing_answers": [], "needs_human_input": [], "forbidden_patterns": [], "prep_notes": [],
        "default_answers": {"salary_home": "INR 9 LPA or above.", "notice_period": "Two months."},
    }
