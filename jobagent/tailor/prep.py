"""Interview preparation and the 'why this job' note. Questions come from the skills the posting mentions that match the
user's profile; evidence ids are looked up in THEIR facts by tag (nothing is tied to one person)."""
from ..profile.helpers import home_country, is_authorized_here

# matched skill name -> (technology-specific question, fact tags that count as evidence)
TECH_Q = {
    "snowflake": ("Walk through your Snowflake work: how did it fit into the pipeline, and how did you tune queries?", ["snowflake"]),
    "databricks": ("How did you structure your Databricks work (layers, jobs, notebooks) and how did you validate the output?", ["databricks", "medallion"]),
    "pyspark/spark": ("Explain a Spark/PySpark transformation you wrote and how you checked its output.", ["pyspark"]),
    "azure data factory": ("How did you orchestrate pipelines with Azure Data Factory?", ["adf"]),
    "cdc": ("How did your CDC / streaming pipeline detect and reconcile changes?", ["cdc"]),
    "etl/data pipelines": ("How do you validate transformations and monitor data quality in a pipeline?", ["etl"]),
    "medallion": ("What belongs in bronze, silver and gold layers, and what did you do at each?", ["medallion"]),
    "power bi": ("How did you design your Power BI dashboards and who used them?", ["power-bi"]),
    "streamlit": ("What did your Streamlit app do, and what data did it sit on?", ["streamlit"]),
    "ai agents": ("Describe an AI agent you built: what it does, how it calls other systems, and what happens when a step fails?", ["ai-agents"]),
    "llms": ("How did you evaluate or constrain LLM behaviour in your work?", ["llm"]),
    "llm evaluation": ("How did you benchmark models and which metrics did you track?", ["llm-evaluation"]),
    "rag": ("Explain your RAG work: chunking, retrieval, and how you measured quality.", ["rag"]),
    "prompt injection": ("How does your prompt-injection detection work, and how did you measure it?", ["prompt-injection"]),
    "threat intelligence": ("What threat-intelligence data did you work with and how did you clean it?", ["threat-intelligence"]),
    "network security": ("How does your intrusion-detection work analyze traffic, and which ML approach did you use?", ["ids"]),
    "golang": ("Why use Go for your project and what did it improve?", ["golang"]),
    "scylladb": ("How did you optimize your ScyllaDB usage?", ["scylladb"]),
    "oci": ("Which OCI services did you manage and why?", ["oci"]),
    "python": ("Tell us about a Python project end to end: risks, testing, and what you would change.", ["python"]),
    "sql": ("Describe a tricky SQL query or optimisation you did.", ["sql", "database"]),
    "machine learning": ("Walk through an ML model you built: data, model choice, evaluation.", ["ml"]),
    "scikit-learn": ("Why did you choose that scikit-learn model and how did you evaluate it?", ["scikit-learn", "ml"]),
    "rest apis": ("How did you design, test and debug REST APIs?", ["api"]),
    "mongodb": ("How did you model data in MongoDB?", ["mongodb", "database"]),
    "aws": ("Which AWS services did you use and why?", ["cloud"]),
    "azure": ("Which Azure services did you use and why?", ["cloud"]),
}


def _evidence_ids(kb: dict, tags: list[str], limit: int = 2) -> list[str]:
    scored = []
    for f in kb.get("facts") or []:
        hit = len(set(f.get("tags", [])) & set(tags))
        if hit:
            scored.append((hit, f["id"]))
    scored.sort(key=lambda x: -x[0])
    return [i for _, i in scored[:limit]]


def build_prep(job: dict, breakdown: dict, kb: dict) -> str:
    company, title = job["company"], job["title"]
    country = job.get("country") or ""
    ident = kb["identity"]
    da = kb.get("default_answers") or {}
    facts = {f["id"]: f for f in kb.get("facts") or []}
    lines = [f"# Interview prep: {title} at {company}", ""]
    lines.append("## Technical (from skills the posting mentions that match your profile)")
    n = 0
    for m in breakdown.get("key_matches") or []:
        if m in TECH_Q and n < 7:
            q, tags = TECH_Q[m]
            ids = _evidence_ids(kb, tags)
            ev = f"_(be ready with: {', '.join(ids)})_" if ids else "_(no matching fact on your profile: add one if you have real experience here)_"
            lines.append(f"- {q}  {ev}")
            n += 1
    if n == 0:
        lines.append("- The posting lists few skills that map to your profile; prepare your two strongest projects end to end.")
    gaps = (breakdown.get("key_gaps") or [])[:4]
    if gaps:
        lines += ["", "## Gaps to be honest about (not on your profile)"]
        for g in gaps:
            lines.append(f"- The posting mentions **{g}**. How would you ramp up, and what is the closest thing you have actually used?")

    lead = da.get("leadership") if isinstance(da.get("leadership"), dict) else {}
    lf = facts.get(lead.get("fact")) if lead else None
    lines += ["", "## Behavioural",
              (f"- Tell me about your leadership experience: {lf['statement'][:110]}... _({lf['id']})_" if lf
               else "- Tell me about a time you led or influenced others."),
              "- Describe a technical challenge you solved. Pick a real one from your own work and prepare the story.",
              f"- Why {company}, and why this role?"]
    if not is_authorized_here(job, kb):
        home = home_country(kb)
        lines.append(f"- Why {country}, and how will you handle relocation? Sponsorship: you will need it"
                     + (f" (not authorized outside {home})." if home else "."))
    notes = kb.get("prep_notes") or ([f"Experience: {ident['allowed_experience_wording']}."]
                                     if ident.get("allowed_experience_wording") else [])
    if notes:
        lines += ["", "## Say this plainly"] + [f"- {x}" for x in notes]
    return "\n".join(lines) + "\n"


def build_why(job: dict, breakdown: dict, resume: dict, pages: int, font: float, trimmed: int) -> str:
    sp = job.get("visa_status", "")
    lines = [f"{job.get('match_score')}/100 — {breakdown.get('label')}", "",
             f"{job['company']} — {job['title']} ({job.get('location')}, {job.get('country')})",
             f"Link: {job['url']}", "",
             "Why:", breakdown.get("why", ""), "",
             "Weakness:", breakdown.get("weakness", ""), "",
             f"Sponsorship: {sp}"]
    ev = job.get("visa_evidence_text")
    if ev and sp not in ("NOT_REQUIRED", ""):
        lines.append(f"Evidence: {ev}")
    lines += ["", f"Recommended CV: {resume['variant_id']}", f"Risk: {breakdown.get('risk')}", "",
              f"Resume: {pages} page, {font}pt, {trimmed} lower-priority bullet(s) trimmed to fit.", "",
              "Bullets used (each maps to a verified fact):"]
    for sec in resume["sections"]:
        for ent in sec["entries"]:
            for b in ent["bullets"]:
                lines.append(f"- [{b['fact_id']}] {b['text'][:110]}")
    return "\n".join(lines) + "\n"
