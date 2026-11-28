"""First-run setup wizard. Shown instead of the dashboard until a profile exists.
Everything typed here stays on this computer. JobAgent can only reuse the facts written here: it cannot invent experience."""
import streamlit as st

from jobagent.discovery.countries import PATTERNS
from jobagent.profile import builder, save_profile, validate_profile
from jobagent.profile.presets import ROLE_PRESETS

EXAMPLE = """EXPERIENCE | Data Engineer, Northwind Analytics | Jun 2025 – Present
- Built Airflow pipelines that load daily order data into Snowflake.
- Cut nightly job time by 35% by partitioning large tables.

PROJECT | Bike share demand | Python, scikit-learn
- Forecast station demand with scikit-learn (MAE 1.8 bikes).

LEADERSHIP | Treasurer, University Coding Club | 2023 – 2024
- Organised 6 workshops for 120 students."""

GROUPS = [("programming", "Programming languages"), ("data", "Data & analytics tools"),
          ("backend", "Backend, frameworks & databases"), ("cloud", "Cloud & DevOps"), ("ai_ml", "AI / ML"),
          ("security", "Security")]


def render() -> None:
    st.title("Welcome to JobAgent")
    st.write("Let's create your profile. It takes about 15 minutes and you only do it once. "
             "Everything you type stays on this computer. JobAgent only ever reuses the facts you write here, "
             "so your resumes and answers can never claim anything you did not say.")
    countries = sorted(PATTERNS)
    labels = {k: v["label"] for k, v in ROLE_PRESETS.items()}

    with st.form("setup"):
        st.subheader("1. About you")
        c1, c2 = st.columns(2)
        name = c1.text_input("Full name")
        email = c2.text_input("Email")
        phone = c1.text_input("Phone (with country code)")
        location = c2.text_input("Where you live: City, Region, Country", placeholder="Austin, Texas, USA")
        home = c1.selectbox("Home country (where you can work without a visa)", countries, index=None, placeholder="Choose a country")
        extra_auth = c2.multiselect("Other countries where you can ALSO work without sponsorship (optional)", countries)
        linkedin = c1.text_input("LinkedIn URL (optional)")
        github = c2.text_input("GitHub URL (optional)")

        st.subheader("2. Your experience level")
        years = st.number_input("Years of professional experience (0 if you are a student or fresher)",
                                min_value=0.0, max_value=40.0, step=0.5, value=0.0)
        wording = st.text_input("How should your experience be described on your resume?",
                                placeholder="e.g. 2 years of professional data engineering experience  |  Recent graduate with internship and project experience")
        e1, e2, e3 = st.columns(3)
        seniority = e1.text_input("Short level label (optional)", placeholder="Early-career")
        cur_role = e2.text_input("Current job title (optional)")
        cur_emp = e3.text_input("Current employer (optional)")
        emp_start = st.text_input("Current job start month, YYYY-MM (optional)", placeholder="2024-06")

        st.subheader("3. The jobs you want")
        primary = st.multiselect("Roles you want MOST", list(labels), format_func=labels.get)
        secondary = st.multiselect("Roles that are also acceptable (lower priority)", list(labels), format_func=labels.get)
        targets = st.multiselect("Other countries you would move to (these need a visa)", countries)

        st.subheader("4. Your skills (separate with commas; leave a box empty if it does not apply)")
        sk = {key: st.text_input(label, key=f"skill_{key}") for key, label in GROUPS}

        st.subheader("5. Your experience, projects and leadership")
        with st.expander("How to write this (read once)", expanded=False):
            st.markdown("Start each entry with `EXPERIENCE |`, `PROJECT |` or `LEADERSHIP |`, then a title, then optional dates or tools, "
                        "separated by `|`. Put each achievement on its own line starting with `- `. "
                        "**Use your own real wording and numbers: this is the only source JobAgent will ever use.**")
            st.code(EXAMPLE)
        entries_text = st.text_area("Your entries", height=320, placeholder=EXAMPLE)
        education_text = st.text_area("Education (one per line)", height=80, placeholder="B.S. Computer Science, UT Austin (2021-2025)")
        achievements_text = st.text_area("Awards, certifications, achievements (one per line, optional)", height=80)
        summary_sentence = st.text_input("One sentence about you for the top of your resume (optional; otherwise it lists your skills)")

        st.subheader("6. Answers to pre-fill on applications")
        a1, a2 = st.columns(2)
        salary = a1.text_input("Salary expectation in your home country (optional)", placeholder="USD 95k or above")
        notice = a2.text_input("Notice period / availability (optional)", placeholder="Two weeks")

        submitted = st.form_submit_button("Create my profile")

    if not submitted:
        return
    problems: list[str] = []
    for label, val in (("Full name", name), ("Email", email), ("Phone", phone), ("Where you live", location)):
        if not (val or "").strip():
            problems.append(f"{label} is required")
    if not home:
        problems.append("Choose your home country")
    if not primary:
        problems.append("Choose at least one role you want most")
    entries, parse_problems = builder.parse_entries(entries_text)
    if not entries:
        problems.append("Add at least one EXPERIENCE or PROJECT entry (see the example above)")
    problems += parse_problems
    if not any((sk[k] or "").strip() for k, _ in GROUPS):
        problems.append("List at least some skills")
    if problems:
        for p in problems:
            st.error(p)
        return

    wording = wording.strip() or (f"{years:g} years of professional experience" if years > 0
                                  else "Recent graduate with project experience")
    form = {"name": name, "email": email, "phone": phone, "location": location, "home_country": home, "years": years,
            "experience_wording": wording, "presets_primary": primary, "presets_secondary": secondary,
            "target_countries": targets, "extra_authorized": extra_auth, "skills": sk, "entries_text": entries_text,
            "education_text": education_text, "achievements_text": achievements_text, "linkedin": linkedin, "github": github,
            "seniority_label": seniority, "current_role": cur_role, "current_employer": cur_emp, "employment_start": emp_start,
            "summary_sentence": summary_sentence, "salary_home": salary, "notice_period": notice}
    profile = builder.build_profile(form)
    errs, warns = validate_profile(profile)
    if errs:
        st.error("Your profile could not be created yet:")
        for e in errs:
            st.error(e)
        return
    save_profile(profile)
    for w in warns:
        st.info(w)
    st.success("Profile created. Opening your dashboard...")
    st.rerun()
