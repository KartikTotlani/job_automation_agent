"""Entry point.
  python run.py init                        create DB, load candidate facts
  python run.py check                       sanity-check config
  python run.py selftest                    offline test of the discovery parsers/filters
  python run.py probe [--adopt]             test candidate ATS boards, optionally save the working ones
  python run.py discover [--campaign X]     fetch fresh jobs (INDIA_PRODUCT | INTERNATIONAL | all)
  python run.py jobs [--campaign X] [--limit N]   show stored jobs
  python run.py score [--campaign X] [--rescore] [--show N]   filter + score discovered jobs, print top fit cards
  python run.py top [--campaign X] [--limit N]    show best-scored jobs
  python run.py plan [--job ID]             show what a Greenhouse form will ask and how it would be answered (no browser)
  python run.py fill [--limit N] [--job ID] [--headed]   DRY RUN in a real browser: fills forms, never submits
  python run.py submit --application ID | --all-approved   the human-approved submit (needs DRY_RUN=false)
  python run.py dashboard                   open the Streamlit dashboard
  python run.py rejects [--reason R] [--limit N]   audit what the filters rejected and why
  python run.py tailor [--limit N] [--campaign X] [--job ID] [--force] [--llm]   resume PDF + answers + prep per shortlisted job
Later phases add: score, tailor, fill, dashboard, schedule."""
import argparse
import sys

from jobagent import db, kb
from jobagent.config import settings


def cmd_init(_a) -> None:
    db.init_db()
    n = kb.sync_facts()
    print(f"DB ready at {settings.db_path}")
    print(f"Loaded {n} verified candidate facts into the knowledge base")


def cmd_check(_a) -> None:
    print(f"dry_run        : {settings.dry_run}")
    print(f"llm_provider   : {settings.llm_provider}")
    print(f"groq key set   : {bool(settings.groq_api_key)}")
    print(f"facts file     : {settings.facts_path} (exists={settings.facts_path.exists()})")
    print(f"max job age    : {settings.max_job_age_days} days (India: {settings.india_max_job_age_days})")


def cmd_selftest(_a) -> None:
    from jobagent.discovery import selftest as dsel
    from jobagent.scoring import selftest as ssel
    print("Discovery checks")
    a = dsel.run()
    print("\nScoring checks")
    b = ssel.run()
    print("\nTailoring checks")
    from jobagent.tailor import selftest as tsel
    c = tsel.run()
    print("\nForm-filling checks")
    from jobagent.apply import selftest as asel
    d = asel.run()
    print("\nSubmit-gate checks")
    from jobagent.apply import selftest_submit as ssub
    e = ssub.run()
    print("\nPipeline and feedback checks")
    from jobagent import pipeline_selftest as psel
    f = psel.run()
    print("\nCompany-source checks")
    from jobagent.discovery import sources_selftest as ssrc
    g = ssrc.run()
    print("\nProfile checks")
    from jobagent.profile import selftest as prof_sel
    h = prof_sel.run()
    sys.exit(0 if (a and b and c and d and e and f and g and h) else 1)


def cmd_score(a) -> None:
    from jobagent.scoring import score_all, show_top
    st = score_all(a.campaign, a.rescore)
    reasons = st.pop("reject_reasons")
    print("Scoring summary:", st)
    if reasons:
        print("Rejected because:", reasons)
    if a.show:
        show_top(a.show, a.campaign)


def cmd_tailor(a) -> None:
    from jobagent.tailor import tailor_jobs
    res = tailor_jobs(limit=a.limit, campaign=a.campaign, job_id=a.job, force=a.force, use_llm=a.llm)
    if res:
        print(f"\nTailored {len(res)} application package(s) under E:\\job_automation_agent\\output")


def cmd_plan(a) -> None:
    print("'plan' is not implemented. Use:  python run.py fill --headed   (fills the form and shows what it did; never submits)")


def cmd_fill(a) -> None:
    from jobagent.apply import fill_applications
    fill_applications(limit=a.limit, job_id=a.job, force=a.force, headed=a.headed)


def cmd_submit(a) -> None:
    from jobagent.apply import submit_all_approved, submit_application
    if a.all_approved:
        submit_all_approved(headed=not a.headless)
    elif a.application:
        res = submit_application(a.application, headed=not a.headless)
        print(res)
    else:
        print("Give --application ID or --all-approved")


def cmd_profile(a) -> None:
    from jobagent.profile import load_profile, migrate_legacy, profile_source, validate_profile
    if a.action == "migrate":
        try:
            path = migrate_legacy(force=a.force)
        except FileExistsError as e:
            print(e)
            return
        print(f"Wrote {path}\nThis is now your single profile file. The older files (candidate_facts.yaml, resume_bullets.yaml, "
              "links.yaml, standing_answers.yaml) are no longer read: keep them as a backup or move them out.")
    p = load_profile()
    errs, warns = validate_profile(p)
    print(f"Profile source  : {profile_source()}")
    print(f"Name            : {p['identity'].get('name')}")
    print(f"Facts           : {len(p['facts'])}    Resume variants: {', '.join(p['resume_variants'])}")
    print(f"Resume entries  : {len(p['resume_bullets']['entries'])}    Standing answers: {len(p['standing_answers'])}")
    for w in warns:
        print(f"  note: {w}")
    if errs:
        print("\nPROBLEMS to fix in the profile:")
        for e in errs:
            print(f"  - {e}")
    else:
        print("\nProfile is valid.")


def cmd_watch(a) -> None:
    from jobagent.pipeline import watch
    watch(every_minutes=a.every, tailor=a.tailor)


def cmd_assist(a) -> None:
    from jobagent.apply import assist_application
    assist_application(a.company)


def cmd_sources(_a) -> None:
    from jobagent.discovery.sources import process_watchlist
    process_watchlist()


def cmd_add_company(a) -> None:
    from jobagent.discovery.sources import CAMPAIGNS, add_company
    ok, msg = add_company(a.name, a.url, CAMPAIGNS[a.campaign], a.type.upper())
    print(f"{'OK' if ok else 'NOT ADDED'}: {a.name}: {msg}")


def cmd_run(a) -> None:
    from jobagent.pipeline import run_pipeline
    run_pipeline(limit=a.limit, headed=a.headed)


def cmd_schedule(a) -> None:
    from jobagent.pipeline import schedule
    schedule(a.action, a.at)


def cmd_report(_a) -> None:
    from jobagent.feedback import maybe_report, write_report
    print(f"Report written: {write_report()}")
    p = maybe_report()
    if p:
        print(f"50-application milestone report: {p}")


def cmd_dashboard(_a) -> None:
    import subprocess
    from jobagent.config import ROOT
    try:
        subprocess.run([sys.executable, "-m", "streamlit", "run", str(ROOT / "dashboard" / "app.py")], cwd=ROOT)
    except KeyboardInterrupt:
        print("\nDashboard stopped.")


def cmd_rejects(a) -> None:
    from jobagent.scoring import show_rejects
    show_rejects(a.reason, a.limit, a.campaign)


def cmd_top(a) -> None:
    from jobagent.scoring import show_top
    show_top(a.limit, a.campaign)


def cmd_probe(a) -> None:
    from jobagent.discovery import probe
    probe(adopt=a.adopt)


def cmd_discover(a) -> None:
    from jobagent.discovery import discover
    db.init_db()  # idempotent
    try:
        summary = discover(a.campaign)
    except KeyboardInterrupt:
        print("\nInterrupted. Jobs found so far are saved (committed per board). Next: python run.py score")
        return
    print("\nDiscovery summary")
    for camp, s in summary.items():
        print(f"  {camp}:")
        for k in sorted(s):
            print(f"    {k:<24} {s[k]}")
    print("\nSee them with: python run.py jobs")


def cmd_jobs(a) -> None:
    from jobagent.discovery import list_jobs
    list_jobs(a.campaign, a.limit)


def main() -> None:
    p = argparse.ArgumentParser(prog="run.py")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("init").set_defaults(fn=cmd_init)
    sub.add_parser("check").set_defaults(fn=cmd_check)
    sub.add_parser("selftest").set_defaults(fn=cmd_selftest)
    sp = sub.add_parser("probe")
    sp.add_argument("--adopt", action="store_true")
    sp.set_defaults(fn=cmd_probe)
    sd = sub.add_parser("discover")
    sd.add_argument("--campaign", default="all")
    sd.set_defaults(fn=cmd_discover)
    sj = sub.add_parser("jobs")
    sj.add_argument("--campaign", default=None)
    sj.add_argument("--limit", type=int, default=40)
    sj.set_defaults(fn=cmd_jobs)
    ss = sub.add_parser("score")
    ss.add_argument("--campaign", default=None)
    ss.add_argument("--rescore", action="store_true")
    ss.add_argument("--show", type=int, default=10)
    ss.set_defaults(fn=cmd_score)
    st = sub.add_parser("top")
    st.add_argument("--campaign", default=None)
    st.add_argument("--limit", type=int, default=10)
    st.set_defaults(fn=cmd_top)
    tp = sub.add_parser("tailor")
    tp.add_argument("--limit", type=int, default=10)
    tp.add_argument("--campaign", default=None)
    tp.add_argument("--job", default=None, help="tailor one specific job_id")
    tp.add_argument("--force", action="store_true", help="re-tailor already tailored jobs")
    tp.add_argument("--llm", action="store_true", help="polish free-text answers with the LLM (guarded)")
    tp.set_defaults(fn=cmd_tailor)
    sub.add_parser("dashboard").set_defaults(fn=cmd_dashboard)
    rp = sub.add_parser("run")
    rp.add_argument("--limit", type=int, default=10)
    rp.add_argument("--headed", action="store_true", help="show the browser during the dry-run fills")
    rp.set_defaults(fn=cmd_run)
    sc = sub.add_parser("schedule")
    sc.add_argument("action", choices=["install", "remove", "status"])
    sc.add_argument("--at", default="08:00", help="time of day, 24h HH:MM")
    sc.set_defaults(fn=cmd_schedule)
    sub.add_parser("report").set_defaults(fn=cmd_report)
    wp = sub.add_parser("watch", help="'find first': re-check your boards every N minutes and print new qualified jobs")
    wp.add_argument("--every", type=int, default=60, help="minutes between checks (minimum 5)")
    wp.add_argument("--tailor", action="store_true", help="also tailor resumes for new qualified jobs")
    wp.set_defaults(fn=cmd_watch)
    pf = sub.add_parser("profile", help="check / show / migrate your profile")
    pf.add_argument("action", choices=["check", "show", "migrate"], nargs="?", default="check")
    pf.add_argument("--force", action="store_true", help="overwrite an existing profile.yaml when migrating")
    pf.set_defaults(fn=cmd_profile)
    asp = sub.add_parser("assist", help="fill the form in a visible browser; YOU finish and click Submit")
    asp.add_argument("company", help="company name (part of it is fine), e.g. Elastic")
    asp.set_defaults(fn=cmd_assist)
    sub.add_parser("sources", help="add the companies listed in config/my_companies.txt").set_defaults(fn=cmd_sources)
    ac = sub.add_parser("add-company", help="track one more company")
    ac.add_argument("name")
    ac.add_argument("--url", default=None, help="their careers link (Greenhouse, Lever, Ashby or Workday)")
    ac.add_argument("--campaign", choices=["india", "international", "both"], default="both")
    ac.add_argument("--type", default="PRODUCT")
    ac.set_defaults(fn=cmd_add_company)
    pl = sub.add_parser("plan")
    pl.add_argument("--job", default=None)
    pl.add_argument("--limit", type=int, default=5)
    pl.set_defaults(fn=cmd_plan)
    fl = sub.add_parser("fill")
    fl.add_argument("--limit", type=int, default=10)
    fl.add_argument("--job", default=None)
    fl.add_argument("--campaign", default=None)
    fl.add_argument("--headed", action="store_true", help="show the browser window")
    fl.add_argument("--force", action="store_true", help="re-fill applications already READY_TO_SUBMIT")
    fl.set_defaults(fn=cmd_fill)
    sm = sub.add_parser("submit")
    sm.add_argument("--application", type=int, default=None)
    sm.add_argument("--all-approved", action="store_true")
    sm.add_argument("--headless", action="store_true")
    sm.set_defaults(fn=cmd_submit)
    rj = sub.add_parser("rejects")
    rj.add_argument("--reason", default=None, help="e.g. unrelated_role, seniority_title, internship")
    rj.add_argument("--limit", type=int, default=60)
    rj.add_argument("--campaign", default=None)
    rj.set_defaults(fn=cmd_rejects)
    a = p.parse_args()
    (a.fn if hasattr(a, "fn") else cmd_check)(a)


if __name__ == "__main__":
    main()
