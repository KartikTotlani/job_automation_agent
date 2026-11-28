"""Decides what to do with each application-form field. Pure logic (no browser), so it is fully unit-testable.

Rules (from the master spec):
 - Fill only from verified facts and the candidate's own saved answers. Never invent.
 - Protected characteristics (gender, race, disability, veteran status ...) are NEVER inferred or filled.
 - Consent / privacy checkboxes are left for the human to tick at submit time.
 - Unknown REQUIRED questions block the application (NEEDS_HUMAN) and are saved so the dashboard can ask you.
 - Nothing here submits anything."""
import re

from ..discovery.pipeline import load_config
from ..kb import is_protected_question
from ..tailor.answers import match_question


def norm(s: str | None) -> str:
    s = (s or "").lower().replace("✱", " ").replace("*", " ")
    s = re.sub(r"\((required|optional)\)", " ", s)
    s = re.sub(r"[^a-z0-9+#&/ ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _rx(p: str) -> re.Pattern:
    return re.compile(p, re.I)


ID_RULES = [
    ("preferred_name", _rx(r"preferred (first )?name")),
    ("first_name", _rx(r"^(legal )?(first|given) name")),
    ("last_name", _rx(r"^(legal )?(last|family|sur) ?name")),
    ("full_name", _rx(r"^(legal |your |candidate )?(full )?name$|^full name")),
    ("email", _rx(r"e ?mail")),
    ("phone", _rx(r"phone|mobile|telephone|contact number")),
    ("linkedin", _rx(r"linkedin")),
    ("github", _rx(r"github")),
    ("twitter", _rx(r"twitter|x handle")),
    ("website", _rx(r"portfolio|website|personal site|personal url|other url")),
    ("location", _rx(r"current location|^location|current city|city of residence|where are you (currently )?(based|located)|^city$")),
    ("country", _rx(r"^country( region| of residence)?$")),
    ("current_company", _rx(r"current (company|employer)|^employer$")),
    ("current_title", _rx(r"current (job )?(title|role|position)")),
    ("referral_source", _rx(r"how did you (hear|find)|where did you (hear|find)|referral source")),
]
RESUME_RX = _rx(r"resume|cv\b|curriculum")
COVER_RX = _rx(r"cover letter")
CONSENT_RX = _rx(r"privacy|consent|agree|acknowledge|terms|gdpr|data processing|i have read|i understand|i confirm|i certify")
EEO_RX = _rx(r"gender identity|race|ethnic|veteran|disabilit|hispanic|latino|sexual orientation|self[- ]identif|pronoun|transgender|protected class")
CAPTCHA_SELECTOR = ('iframe[src*="recaptcha"], iframe[src*="hcaptcha"], iframe[title*="captcha" i], '
                    '.h-captcha, .g-recaptcha, [data-sitekey]')


def split_name(full: str) -> tuple[str, str]:
    parts = full.split()
    return (parts[0], " ".join(parts[1:])) if len(parts) > 1 else (full, "")


def build_ctx(kb: dict, answers_by_key: dict, answers_by_label: dict, resume_path: str | None, india: bool) -> dict:
    ident = kb["identity"]
    first, last = split_name(ident["name"])
    return {
        "first_name": first, "last_name": last, "full_name": ident["name"], "preferred_name": first,
        "email": ident["email"], "phone": re.sub(r"[^\d+]", "", ident["phone"]),
        "linkedin": ident["linkedin"], "github": ident["github"],
        "location": ident["location"], "country": "India",
        "current_company": "Ernst & Young GDS", "current_title": ident["current_role"],
        "referral_source": "Company careers page",
        "answers_by_key": answers_by_key, "answers_by_label": answers_by_label,
        "resume_path": resume_path, "india": india,
    }


def choose_option(options: list[str], answer: str, key: str | None = None) -> str | None:
    opts = [o for o in options if norm(o) and not re.match(r"^(select|choose|please select|-+)", norm(o))]
    if not opts:
        return None
    a = norm(answer)
    first = a.split(" ")[0] if a else ""
    if first in ("yes", "no"):
        for o in opts:
            if norm(o).split(" ")[0] == first:
                return o
        return None
    if key == "referral_source":
        for pat in ("career", "company website", "website", "job board", "other"):
            for o in opts:
                if pat in norm(o):
                    return o
        return None
    for o in opts:
        if norm(o) == a:
            return o
    for o in opts:
        no = norm(o)
        if len(no) > 2 and (no in a or a in no):
            return o
    return None


def _human(reason: str, blocking: bool, at_submit: bool = False) -> dict:
    return {"action": "human", "value": None, "key": None, "reason": reason, "blocking": blocking, "at_submit": at_submit}


def _skip(reason: str) -> dict:
    return {"action": "skip", "value": None, "key": None, "reason": reason, "blocking": False, "at_submit": False}


def _value(value: str, key: str | None, reason: str) -> dict:
    return {"action": "value", "value": value, "key": key, "reason": reason, "blocking": False, "at_submit": False}


def decide(label: str, kind: str, input_type: str, required: bool, ctx: dict) -> dict:
    n = norm(label)

    if kind == "file":
        if RESUME_RX.search(n) and ctx.get("resume_path"):
            return {"action": "upload", "value": ctx["resume_path"], "key": "resume", "reason": "tailored resume",
                    "blocking": False, "at_submit": False}
        if COVER_RX.search(n):
            return _human("cover letter upload", required) if required else _skip("cover letter optional")
        return _human(f"file upload: {label}", required) if required else _skip("optional upload")

    if kind == "checkbox":
        if CONSENT_RX.search(n):
            return _human("consent / privacy checkbox: you tick this when you submit", False, at_submit=True)
        return _skip("checkbox left untouched")

    # An answer you saved yourself for this exact question always wins.
    saved = ctx["answers_by_label"].get(n)
    if saved:
        return _value(saved, None, "your saved answer")

    # Protected characteristics: never inferred, never filled.
    if is_protected_question(label) or EEO_RX.search(n):
        return _human("protected characteristic: needs your own input", required)

    for key, rx in ID_RULES:
        if rx.search(n):
            if key == "twitter":
                return _skip("twitter not provided")
            if key == "website":
                return _value(ctx["github"], key, "GitHub as portfolio (required)") if required else _skip("portfolio optional")
            return _value(ctx[key], key, "identity")

    key = match_question(label)
    if key == "PROTECTED":
        return _human("protected characteristic: needs your own input", required)
    if key:
        ans = ctx["answers_by_key"].get(key)
        if not ans:
            return _human(f"{key.replace('_', ' ')}: no answer saved yet", required)
        if input_type == "number" and key in ("years_experience", "salary"):
            return _human("numeric field: decide how to count experience/salary yourself", required)
        return _value(ans, key, f"answer: {key}")

    return _human("unknown question: no saved answer", required) if required else _skip("unknown optional question")


def resolve_apply_url(job: dict) -> str | None:
    """Direct application page for the three supported ATSs. Greenhouse jobs hosted on a company site are opened via
    Greenhouse's own standalone form (the company page only embeds it)."""
    url = job.get("url") or ""
    src = job.get("source")
    if src == "greenhouse":
        m = re.search(r"gh_jid=(\d+)", url) or re.search(r"/jobs/(\d+)", url)
        token = job.get("ats_token")
        if not token:
            token = next((c["token"] for c in load_config()["companies"]
                          if c["ats"] == "greenhouse" and c["name"] == job.get("company")), None)
        if m and token:
            return f"https://boards.greenhouse.io/embed/job_app?for={token}&token={m.group(1)}"
        return None
    if src == "lever":
        return url if url.rstrip("/").endswith("/apply") else url.rstrip("/") + "/apply"
    if src == "ashby":
        return url if url.rstrip("/").endswith("/application") else url.rstrip("/") + "/application"
    return None
