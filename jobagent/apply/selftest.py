"""Offline test of the form-planning logic (no browser). Run via: python run.py selftest"""
from .. import kb as kbmod
from .adapters import resolve
from .fields import build_context, choose_option, classify, empty_required, plan, yes_no


def _check(name: str, cond: bool) -> bool:
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    return cond


def _c(idx, typ="text", label="", name="", required=False, options=None, group="", role="", popup="", checked=False, value=""):
    tag = "select" if typ == "select" else "textarea" if typ == "textarea" else "input"
    return {"idx": idx, "tag": tag, "type": typ, "name": name, "id": "", "label": label, "group": group,
            "required": required, "options": options or [], "role": role, "popup": popup, "placeholder": "",
            "value": value, "checked": checked, "hasFile": False}


def _controls():
    return [
        _c(0, "file", "Resume/CV *", "resume", True),
        _c(1, "text", "First Name *", "first_name", True),
        _c(2, "text", "Last Name *", "last_name", True),
        _c(3, "email", "Email *", "email", True),
        _c(4, "tel", "Phone", "phone"),
        _c(5, "text", "LinkedIn Profile", "urls[LinkedIn]"),
        _c(6, "radio", "Yes", "auth", True, group="Are you legally authorized to work in India? *"),
        _c(7, "radio", "No", "auth", True, group="Are you legally authorized to work in India? *"),
        _c(8, "select", "Will you now or in the future require visa sponsorship? *", "sponsor", True, options=["Select...", "Yes", "No"]),
        _c(9, "select", "Gender", "gender", False, options=["Select...", "Male", "Female", "Decline to self-identify"]),
        _c(10, "textarea", "Tell us about a project you are proud of *", "q1", True),
        _c(11, "checkbox", "I agree to the privacy policy *", "consent", True),
        _c(12, "text", "What are your salary expectations?", "salary"),
        _c(13, "text", "Current location", "location", role="combobox"),
        _c(14, "select", "How did you hear about us?", "src", False, options=["Select...", "LinkedIn", "Other"]),
    ]


def run() -> bool:
    ok = True
    kb = kbmod.load_yaml()
    ident = kb["identity"]
    india_job = {"visa_status": "NOT_REQUIRED", "country": "India"}
    ans = {"work_authorization": "Yes, I am authorized to work in India.", "sponsorship": "No.",
           "salary": "INR 12 LPA or above.", "notice_period": "One month (standard)."}
    ctx = build_context(india_job, ident, ans, "C:/x/resume.pdf")
    p = plan(_controls(), ctx)
    acts = {a["idx"]: a for a in p["actions"]}

    ok &= _check("resume upload planned", acts[0]["kind"] == "file" and acts[0]["value"].endswith("resume.pdf"))
    ok &= _check("first/last name split from identity", acts[1]["value"] == "Kartik" and acts[2]["value"] == "Totlani")
    ok &= _check("email and phone from identity", acts[3]["value"] == ident["email"] and acts[4]["value"] == ident["phone"])
    ok &= _check("LinkedIn filled from identity", acts[5]["value"] == ident["linkedin"])
    ok &= _check("work-authorization radio -> Yes (India)", acts[6]["kind"] == "radio" and 7 not in acts)
    ok &= _check("sponsorship select -> No (India)", acts[8]["kind"] == "select" and acts[8]["value"] == "No")
    ok &= _check("optional gender question left untouched", 9 not in acts and not any("gender" in b["label"].lower() for b in p["blockers"]))
    ok &= _check("unknown REQUIRED free-text becomes a blocker", any("project" in b["label"].lower() for b in p["blockers"]))
    ok &= _check("required privacy consent is ticked and noted", acts[11]["kind"] == "check" and any("consent" in n for n in p["notes"]))
    ok &= _check("India salary text filled from your fact", "12 LPA" in acts[12]["value"])
    ok &= _check("location autocomplete handled as typeahead", acts[13]["kind"] == "combobox" and acts[13]["mode"] == "typeahead")
    ok &= _check("optional 'how did you hear' not guessed", 14 not in acts)

    intl = build_context({"visa_status": "UNCLEAR", "country": "Ireland"}, ident,
                         {"work_authorization": "No, I am not currently authorized to work in Ireland.", "sponsorship": "Yes, I would require employer sponsorship."},
                         "C:/x/resume.pdf")
    pi = plan(_controls(), intl)
    ai = {a["idx"]: a for a in pi["actions"]}
    ok &= _check("international: sponsorship select -> Yes", ai[8]["value"] == "Yes")
    ok &= _check("international: salary field blocks (never guessed)",
                 12 not in ai and any("salary" in (b["label"] + b["reason"]).lower() for b in pi["blockers"]))
    ok &= _check("international: work-authorization radio -> No", ai[7]["kind"] == "radio" and 6 not in ai)

    prot = [_c(0, "select", "Are you a protected veteran? *", "vet", True, options=["Select...", "Yes", "No"])]
    pp = plan(prot, ctx)
    ok &= _check("required protected question is a blocker, not answered", pp["actions"] == [] and len(pp["blockers"]) == 1)

    ok &= _check("classify: Full name", classify(_c(0, "text", "Full name*", "name")) == "full_name")
    ok &= _check("classify: Lever 'Current company' (name=org)", classify(_c(0, "text", "Current company", "org")) == "current_company")
    ok &= _check("classify: years of experience", classify(_c(0, "text", "How many years of experience do you have?")) == "years_experience")
    ok &= _check("yes_no parses answers ('Not sure' is neither)",
                 yes_no("Yes, I am") == "yes" and yes_no("No.") == "no" and yes_no("Not sure") is None)
    ok &= _check("yes/no option choice avoids 'Not sure'", choose_option(["Select...", "Not sure", "No, I do not"], "No", yn=True) == "No, I do not")
    ok &= _check("notice period picks '30 days' style options", choose_option(["Immediate", "15 days", "30 days", "60 days"], "One month (standard)", ["30 days"]) == "30 days")
    ok &= _check("empty required detection", len(empty_required([_c(0, "text", "Email *", "email", True, value="")])) == 1)
    ok &= _check("combobox values are not flagged empty", empty_required([_c(0, "text", "Location *", "l", True, role="combobox")]) == [])

    companies = [{"ats": "greenhouse", "token": "elastic", "name": "Elastic"}]
    ok &= _check("greenhouse job resolves to hosted application page",
                 resolve({"source": "greenhouse", "company": "Elastic", "url": "https://jobs.elastic.co/jobs?gh_jid=8247206&gh_jid=8247206"}, companies)
                 == ("greenhouse", "https://job-boards.greenhouse.io/embed/job_app?for=elastic&token=8247206"))
    ok &= _check("ashby job resolves to /application",
                 resolve({"source": "ashby", "company": "x", "url": "https://jobs.ashbyhq.com/elevenlabs/2d0016e0-3cc2-4ec7-b164-bc2b83990fb6"}, [])[1].endswith("/application"))
    ok &= _check("lever job resolves to /apply",
                 resolve({"source": "lever", "company": "x", "url": "https://jobs.lever.co/cred/09022710-e79a-4cf0-8060-df0e1cd64263"}, [])[1].endswith("/apply"))
    from .fields import _norm
    q1 = "Are you located in a sanctioned country? *"
    sel = [_c(0, "select", q1, "q1", True, options=["Select...", "Yes", "No"])]
    ok &= _check("unknown required select blocks when you have not answered", len(plan(sel, ctx)["blockers"]) == 1)
    ctx_s = dict(ctx, answers_by_label={_norm(q1[:90]): "No"})
    ps = plan(sel, ctx_s)
    ok &= _check("your saved answer fills that select", ps["blockers"] == [] and ps["actions"][0]["value"] == "No")
    wa = plan([_c(0, "text", "In what countries do you have the unrestricted right to work? *", "q", True)], ctx)
    ok &= _check("'which countries right to work' (free text) answers India, not Yes", wa["actions"][0]["value"] == "India")
    g = "How should we communicate with you? *"
    cbs = [_c(0, "checkbox", "Email", "comm[]", True, group=g), _c(1, "checkbox", "Phone Call", "comm[]", True, group=g),
           _c(2, "checkbox", "Text Message", "comm[]", True, group=g)]
    ok &= _check("required checkbox group blocks until you answer", len(plan(cbs, ctx)["blockers"]) == 1)
    pg = plan(cbs, dict(ctx, answers_by_label={_norm(g[:90]): "Email"}))
    ok &= _check("saved answer ticks only the matching option", [a["idx"] for a in pg["actions"]] == [0] and pg["blockers"] == [])
    ok &= _check("checkbox group counts as filled when one option is ticked",
                 empty_required([{**cbs[0], "checked": True}, cbs[1], cbs[2]]) == [])
    ok &= _check("checkbox group flagged when nothing is ticked", len(empty_required(cbs)) == 1)
    q2 = "Is your most recent country of citizenship one of the following countries: Cuba, Iran? *"
    twin = [_c(0, "text", q2, "a", True, role="combobox"), _c(1, "text", q2, "b", True)]
    nostand = dict(ctx, standing=[])     # your real profile has a standing rule for this exact question; test without it
    ok &= _check("dropdown + hidden helper twin = ONE blocker", len(plan(twin, nostand)["blockers"]) == 1)
    pt = plan(twin, dict(ctx, answers_by_label={_norm(q2[:90]): "No"}))
    ok &= _check("saved answer goes to the dropdown only, never the hidden twin",
                 [a["idx"] for a in pt["actions"]] == [0] and pt["blockers"] == [])
    ok &= _check("hidden helper twin is not reported as an empty required field", empty_required(twin) == [])
    ok &= _check("'country of citizenship ...' is NOT treated as the country you live in", classify(twin[0]) == "citizenship")
    ok &= _check("a bare 'Country' field still is", classify(_c(0, "text", "Country *", "c", True)) == "country_residence")
    ok &= _check("citizenship question never gets an automatic answer", plan(twin[:1], nostand)["actions"] == [])
    pg2 = plan(cbs, dict(ctx, answers_by_label={_norm(g[:90]): "Through my official email address - me@example.com"}))
    ok &= _check("a sentence like 'Through my official email' ticks the 'Email' option", [a["idx"] for a in pg2["actions"]] == [0])
    import re as _re
    st = [(_re.compile(r"following countries.*\b(cuba|iran)\b", _re.I | _re.S), "No")]
    ps2 = plan(twin[:1], dict(ctx, standing=st))
    ok &= _check("your standing rule answers the sanctioned-countries question", [a["value"] for a in ps2["actions"]] == ["No"])
    ok &= _check("standing rules do not touch unrelated questions", plan([_c(0, "text", "Favorite meme? *", "m", True)], dict(ctx, standing=st))["actions"] == [])
    print("\nAPPLY: ALL PASSED" if ok else "\nAPPLY: SOME CHECKS FAILED")
    return ok
