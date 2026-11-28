"""Self-test of the form filler. Part 1 is pure logic. Part 2 drives a real headless Chromium against a LOCAL fixture
form (no website is contacted). If Chromium is not installed, part 2 is skipped with instructions."""
import tempfile
from pathlib import Path

from .. import kb as kbmod
from .fields import build_ctx, choose_option, decide, norm, resolve_apply_url


def _check(name: str, cond: bool) -> bool:
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    return cond


FIXTURE = """
<html><body><form>
 <label for="first_name">First Name *</label><input id="first_name" required>
 <label for="last_name">Last Name *</label><input id="last_name" required>
 <label for="email">Email *</label><input id="email" type="email" required>
 <label for="phone">Phone</label><input id="phone" type="tel">
 <label for="resume">Resume/CV *</label><input id="resume" type="file" required>
 <label for="linkedin">LinkedIn Profile</label><input id="linkedin">
 <label for="sponsor">Will you now or in the future require visa sponsorship? *</label>
 <select id="sponsor" required><option value="">Select...</option><option>Yes</option><option>No</option></select>
 <fieldset><legend>Are you legally authorized to work in this country? *</legend>
   <label><input type="radio" name="auth" value="y"> Yes</label>
   <label><input type="radio" name="auth" value="n"> No</label></fieldset>
 <label for="why">Why are you interested in this role? *</label><textarea id="why" required></textarea>
 <label for="notice">What is your notice period?</label><input id="notice">
 <label for="gender">Gender</label>
 <select id="gender"><option>Select</option><option>Male</option><option>Female</option><option>Decline to self-identify</option></select>
 <label for="mystery">Favorite programming meme? *</label><input id="mystery" required>
 <label><input type="checkbox" id="consent"> I agree to the privacy policy *</label>
 <button type="submit" id="submit">Submit Application</button>
</form>
<script>window.__submitted = false;
document.getElementById('submit').addEventListener('click', e => { e.preventDefault(); window.__submitted = true; });
document.querySelector('form').addEventListener('submit', e => { e.preventDefault(); window.__submitted = true; });</script>
</body></html>
"""


def run() -> bool:
    ok = True
    kb = kbmod.load_yaml()
    answers_key = {"sponsorship": "No.", "work_authorization": "Yes, I am authorized to work in India.",
                   "why_interested": "The Data Engineer role at TestCo matches the work I do day to day.",
                   "notice_period": "One month (standard).", "salary": "INR 12 LPA or above.",
                   "years_experience": "2+ years of combined professional and internship engineering experience."}
    ctx = build_ctx(kb, answers_key, {}, "C:/x/resume.pdf", True)

    # ---------- pure logic ----------
    ok &= _check("norm strips stars and punctuation", norm("Full name✱") == "full name" and norm("Email *") == "email")
    ok &= _check("first name -> Kartik", decide("First Name *", "text", "text", True, ctx)["value"] == "Kartik")
    ok &= _check("full name -> Kartik Totlani", decide("Full name✱", "text", "text", True, ctx)["value"] == "Kartik Totlani")
    ok &= _check("phone is E.164", decide("Phone", "text", "tel", False, ctx)["value"] == "+919665699568")
    ok &= _check("resume upload uses tailored PDF", decide("Resume/CV", "file", "file", True, ctx)["action"] == "upload")
    ok &= _check("gender is never filled (optional)", decide("Gender", "select", "select", False, ctx)["action"] == "human")
    ok &= _check("race/ethnicity required -> blocking human", decide("Race/Ethnicity *", "select", "select", True, ctx)["blocking"])
    ok &= _check("consent checkbox left for you at submit", decide("I agree to the privacy policy", "checkbox", "checkbox", True, ctx)["at_submit"])
    ok &= _check("unknown required question blocks", decide("Favorite meme?", "text", "text", True, ctx)["blocking"])
    ok &= _check("unknown optional question skipped", decide("Favorite meme?", "text", "text", False, ctx)["action"] == "skip")
    ok &= _check("numeric experience field goes to you", decide("Years of experience", "text", "number", True, ctx)["action"] == "human")
    ok &= _check("your saved answer for an exact question wins",
                 decide("Favorite meme?", "text", "text", True, build_ctx(kb, {}, {"favorite meme": "Segfault"}, None, True))["value"] == "Segfault")
    ok &= _check("choose Yes/No by first word", choose_option(["Select", "Yes, I do", "No, I do not"], "No.") == "No, I do not")
    ok &= _check("referral picks careers page", choose_option(["LinkedIn", "Company careers page", "Other"], "Company careers page", "referral_source") == "Company careers page")
    ok &= _check("no matching option -> None", choose_option(["Red", "Blue"], "Green") is None)
    ok &= _check("greenhouse gh_jid -> standalone embed form",
                 resolve_apply_url({"source": "greenhouse", "url": "https://jobs.elastic.co/jobs?gh_jid=8247206&gh_jid=8247206",
                                    "company": "Elastic", "ats_token": "elastic"}) ==
                 "https://boards.greenhouse.io/embed/job_app?for=elastic&token=8247206")
    ok &= _check("lever -> /apply", resolve_apply_url({"source": "lever", "url": "https://jobs.lever.co/x/abc"}).endswith("/abc/apply"))
    ok &= _check("ashby -> /application", resolve_apply_url({"source": "ashby", "url": "https://jobs.ashbyhq.com/x/abc"}).endswith("/abc/application"))

    # ---------- real browser on a local fixture ----------
    try:
        from playwright.sync_api import sync_playwright
        from .engine import fill_form, find_scope
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception:
                print("  SKIP  browser test: Chromium not installed. Run once:  python -m playwright install chromium")
                print("\nFILL: logic checks done" + (" (all passed)" if ok else " (SOME FAILED)"))
                return ok
            with tempfile.TemporaryDirectory() as d:
                pdf = Path(d) / "resume.pdf"
                pdf.write_bytes(b"%PDF-1.4\n%fixture\n")
                ctx = build_ctx(kb, answers_key, {}, str(pdf), True)
                page = browser.new_page()
                page.set_content(FIXTURE)
                scope, n = find_scope(page)
                rep = fill_form(page, scope, ctx)
                val = lambda sel: page.input_value(sel)
                ok &= _check("browser: found the form fields", n >= 10)
                ok &= _check("browser: first/last name filled", val("#first_name") == "Kartik" and val("#last_name") == "Totlani")
                ok &= _check("browser: email + phone filled", val("#email") == "totlanikartik@gmail.com" and val("#phone") == "+919665699568")
                ok &= _check("browser: resume uploaded", page.evaluate("document.getElementById('resume').files.length") == 1)
                ok &= _check("browser: sponsorship select = No", page.eval_on_selector("#sponsor", "e => e.options[e.selectedIndex].text") == "No")
                ok &= _check("browser: authorization radio = Yes", page.evaluate("document.querySelector('input[name=auth][value=y]').checked"))
                ok &= _check("browser: free-text answer filled", val("#why").startswith("The Data Engineer role"))
                ok &= _check("browser: notice period filled", "month" in val("#notice").lower())
                ok &= _check("browser: gender left untouched", page.eval_on_selector("#gender", "e => e.selectedIndex") == 0)
                ok &= _check("browser: unknown required field left blank and reported blocking",
                             val("#mystery") == "" and any("meme" in b.lower() for b in rep["blocking"]))
                ok &= _check("browser: consent NOT ticked, reported for submit time",
                             not page.evaluate("document.getElementById('consent').checked") and rep["human_at_submit"])
                ok &= _check("browser: SUBMIT WAS NEVER CLICKED", page.evaluate("window.__submitted") is False)
                page.close()
            browser.close()
    except ImportError:
        ok &= _check("playwright installed (python -m pip install -r requirements.txt)", False)
    print("\nFILL: ALL PASSED" if ok else "\nFILL: SOME CHECKS FAILED")
    return ok
