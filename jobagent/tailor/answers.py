"""Standard application answers, built from the user's profile. Rules:
 - Facts only (the profile). Unknown facts and protected characteristics => needs_human, never guessed.
 - needs_review = a generated draft worth a quick read; needs_human = blocking, requires the user's own input.
 - A missing profile default (salary, notice period, leadership ...) means ASK the user. It is never filled from anyone else.
 - Optional LLM polish is guarded: it may not introduce any number that is not already in the draft/evidence."""
import re

from ..kb import is_protected_question
from ..profile.helpers import at_home as _at_home
from ..profile.helpers import is_authorized_here

NUM = re.compile(r"\d+(?:\.\d+)?")

POLISH_SYSTEM = ("Rewrite a job-application answer in the first person in at most 3 sentences. Use ONLY the facts in the "
                 "draft and the evidence. Do not add companies, projects, technologies, numbers, titles or claims that "
                 "are not present. Keep every number exactly as given. Return only the answer text.")

Q_PATTERNS = [
    ("work_authorization", r"authori[sz]ed to work|legally (authori[sz]ed|eligible)|right to work|work (permit|authori[sz]ation)"),
    ("sponsorship", r"sponsor|visa"),
    ("salary", r"salary|compensation|\bctc\b|pay expectation"),
    ("notice_period", r"notice period|when can you start|start date|earliest.*start"),
    ("years_experience", r"years of (professional |relevant |total |work )?experience|how many years"),
    ("why_interested", r"why .*(interested|apply|this role|this position)"),
    ("why_company", r"why .*(company|join)"),
    ("why_leaving", r"why .*(leaving|looking|change|move)"),
    ("relocate", r"relocat"),
    ("leadership", r"leadership|led a team|lead a team"),
    ("technical_challenge", r"challenge|difficult|hardest"),
    ("relevant_project", r"project"),
]
_Q = [(k, re.compile(p, re.I)) for k, p in Q_PATTERNS]


def match_question(q: str):
    """Maps a form question to an answer key. Returns 'PROTECTED' for protected characteristics, None if unknown."""
    if is_protected_question(q):
        return "PROTECTED"
    for key, rx in _Q:
        if rx.search(q):
            return key
    return None


def _nums(s: str) -> set:
    return set(NUM.findall(s or ""))


def polish(llm, draft: str, evidence: str) -> str:
    if llm is None:
        return draft
    try:
        out = llm.run("answer_polish", f"DRAFT:\n{draft}\n\nEVIDENCE:\n{evidence}", tier="strong",
                      system=POLISH_SYSTEM, max_tokens=250).text.strip()
    except Exception:
        return draft
    if not out or len(out) > 900 or not _nums(out) <= (_nums(draft) | _nums(evidence)):
        return draft
    return out


def _top_bullets(resume: dict, n: int = 2):
    items = []
    for sec in resume["sections"]:
        if sec["kind"] not in ("experience", "project", "research"):
            continue
        for ent in sec["entries"]:
            for b in ent["bullets"]:
                items.append((b["priority"], b["text"], b["fact_id"]))
    items.sort(key=lambda x: -x[0])
    return [(t, f) for _, t, f in items[:n]]


def build_answers(job: dict, breakdown: dict, kb: dict, resume: dict, llm=None) -> list[dict]:
    ident = kb["identity"]
    da = kb.get("default_answers") or {}
    pos = kb.get("positioning") or {}
    focus = pos.get("focus_phrase") or "engineering"
    company, title = job["company"], job["title"]
    country = job.get("country") or ""
    home = ident.get("home_country") or ""
    home_ok = _at_home(job, kb)               # in the user's home market
    authorized = is_authorized_here(job, kb)  # no sponsorship needed for this job's country
    location = job.get("location") or ""
    home_loc = ident.get("location") or ""
    home_city = (ident.get("home_city") or home_loc.split(",")[0]).strip().lower()
    emp = ident.get("employer_short") or ident.get("current_employer")
    themes = ", ".join((breakdown.get("key_matches") or [])[:4])
    top = _top_bullets(resume, 2)
    evidence = " ".join(t for t, _ in top)
    out: list[dict] = []

    def add(key, question, answer, human=False, review=False, facts=None, note=""):
        out.append({"key": key, "question": question, "answer": answer, "needs_human": human,
                    "needs_review": review, "facts": facts or [], "note": note})

    # Why interested
    draft = f"The {title} role at {company} matches the work I do day to day"
    draft += f" ({themes})." if themes else "."
    if top:
        draft += " For example: " + top[0][0].rstrip(".") + "."
    add("why_interested", "Why are you interested in this role?", polish(llm, draft, evidence), review=True,
        facts=[f for _, f in top[:1]])

    # Why this company (generic and truthful; polished only from the same evidence)
    draft = (f"I am interested in {company} because the {title} role focuses on "
             f"{themes or f'the kind of {focus} work I want to build my career in'}, "
             "and my recent work gives me a direct foundation for it.")
    add("why_company", "Why this company?", polish(llm, draft, evidence), review=True,
        note="Generic by design. Add one company-specific reason if you want a stronger answer.")

    at = f" at {emp}" if emp else ""
    add("why_leaving", "Why are you leaving your current role?",
        f"I am looking for a role focused on {themes or title} where I can build on what I have done{at} "
        "and keep growing as an engineer.", review=True,
        note="Draft assumes no negative reasons. Edit if your real reason differs.")

    # Location / relocation
    if home_ok:
        if (home_city and home_city in location.lower()) or "remote" in location.lower():
            add("relocate", "Are you willing to relocate?", f"I am based in {home_loc}." if home_loc else "I am based locally.")
        else:
            add("relocate", f"Are you willing to relocate to {location}?", "", human=True,
                note=f"Your willingness to relocate to {location} is not on record. Please confirm.")
    else:
        add("relocate", f"Why do you want to relocate to {country}?",
            f"I am keen to build my career in {country}, this role matches my background in {themes or focus}, "
            "and I am ready to relocate with employer-supported work authorization.", review=True)

    # Work authorization and sponsorship (from the user's own profile)
    wa = ident.get("work_authorization") or {}
    if authorized:
        where = home if home_ok else country
        add("work_authorization", "Are you legally authorized to work in this country?",
            f"Yes, I am authorized to work in {where}." if where else "Yes.")
        add("sponsorship", "Will you now or in the future require visa sponsorship?", "No.")
    else:
        add("work_authorization", f"Are you legally authorized to work in {country}?",
            f"No, I am not currently authorized to work in {country}.",
            note=wa.get("all_other_countries") or wa.get("other") or "")
        add("sponsorship", "Will you now or in the future require visa sponsorship?",
            "Yes, I would require employer sponsorship for a work permit or visa.")

    # Salary: only what the user has saved for this market; otherwise ask.
    sal = da.get("salary_home") if home_ok else (da.get("salary_by_country") or {}).get(country) or da.get("salary_abroad")
    if sal:
        add("salary", "What are your salary expectations?", sal)
    else:
        add("salary", "What are your salary expectations?", "", human=True,
            note=f"Your salary expectation for {country or 'this market'} is not saved in your profile. Please provide it.")

    if da.get("notice_period"):
        add("notice_period", "What is your notice period?", da["notice_period"])
    else:
        add("notice_period", "What is your notice period?", "", human=True, note="Not saved in your profile. Please provide it.")

    wording = ident["allowed_experience_wording"]
    yrs = da.get("years_experience") or (wording[:1].upper() + wording[1:] + ".")
    add("years_experience", "How many years of experience do you have?", yrs, facts=list(da.get("years_experience_facts") or []))

    if top:
        add("relevant_project", "Describe a relevant project.", top[0][0], facts=[top[0][1]])

    lead = da.get("leadership")
    if isinstance(lead, dict) and lead.get("text"):
        add("leadership", "Describe a leadership experience.", lead["text"], facts=[lead["fact"]] if lead.get("fact") else [])
    else:
        add("leadership", "Describe a leadership experience.", "", human=True,
            note="No leadership example is saved in your profile. Write one in your own words (or add it to your profile).")

    starters = " | ".join(f"[{f}] {t[:110]}" for t, f in top[:2])
    add("technical_challenge", "Describe a technical challenge you solved.", "", human=True,
        note="Write this in your own words. Real material to build on: " + starters)
    return out
