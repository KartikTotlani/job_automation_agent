# TODO (priority order) - target V1: 14 Oct 2026

- [x] Phase 1: repo skeleton, config, SQLite schema, LLMProvider + Groq, .gitignore, .env.example
- [x] Phase 2: candidate knowledge base from CV (profile/candidate_facts.yaml) + validation
- [x] Verify Phase 1/2 locally: python -m pip install -r requirements.txt, python run.py init (done 2026-10-05)
- [x] Missing facts provided: India salary 12 LPA+, notice 1 month, India-only work authorization, paper DOI, EY agents metric-free
- [ ] Still needed: salary expectation for international roles (ask per country)
- [~] Phase 3: discovery code written (Greenhouse/Lever/Ashby, ATS dates only, India + international campaigns). Pending: user runs selftest, probe --adopt, discover
- [ ] Phase 3b: add Workday / SmartRecruiters / BambooHR discovery
- [~] Phase 4: rule-based hard filters + 0-100 scoring + fit cards written (python run.py score). Pending: user runs selftest on real data
- [ ] Phase 4b: optional LLM fit analysis for shortlisted jobs only (needs GROQ_API_KEY)
- [~] Phase 5: tailored resume (5 variants) + answers + why-this-job + interview prep written (python run.py tailor). Pending: user runs selftest, reviews first PDFs
- [ ] Phase 5b: optional cover letter (only when useful), LLM polish tested with a real GROQ key
- [~] Phase 6: Streamlit dashboard written (python run.py dashboard). Manual submit gate only; auto-submit comes with Phase 7/8
- [ ] Volume: run probe --adopt with the ~100 extra candidates; add Workday + SmartRecruiters discovery (Phase 3b); consider an aggregator API for India/EU volume
- [~] Phase 7: Playwright form filling for Greenhouse/Lever/Ashby (python run.py fill --headed; fill-only, never submits). Pending: first headed dry run on a real form; Workday/SmartRecruiters/BambooHR later
- [~] Phase 8: guarded submit in jobagent/apply/submit.py (needs DRY_RUN=false + READY_TO_SUBMIT + your approval; one click, no auto-retry; batch needs typed 'SUBMIT N'). Written, NOT yet run. Pending: first supervised submit
- [ ] Cleanup: delete unused jobagent/fill/, jobagent/apply/filler.py and jobagent/apply/urls.py (stale duplicates; filler.py imports names that no longer exist)
- [~] Phase 9: feedback loop (ranking only, +/-5 pts, inert until 20+ submissions) + 50-application reports written (python run.py report). Pending: real outcome data
- [~] Phase 10: python run.py run (discover, score, tailor, dry-run fill; never submits) + python run.py schedule install (Windows, every 2 days). Pending: first scheduled run
