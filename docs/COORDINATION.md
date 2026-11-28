# COORDINATION - read this first, update it last

Shared notebook for Kartik (owner) and two Claude sessions (A and B). Whoever finishes a piece of work updates
sections 3-6 BEFORE ending the session, so the other session can pick up cold.
Last updated: 2026-11-16 by Session A (profile layer + resume/answers de-hardcoding written; watch mode; site-based board detection).

## 1. Ground rules (keep it boring, avoid clobbering each other)
1. **Read before you edit.** Another session may have changed the file since you last saw it. Re-read, then make small targeted edits. Do not rewrite whole files you do not own (section 2).
2. **Claude sessions cannot run code.** Only Kartik runs `python run.py selftest`. So every change carries tests, and its status is one of:
   `WRITTEN` (not run) -> `VERIFIED` (Kartik ran selftest, all PASS) -> `LIVE-TESTED` (worked on a real site/installer).
   Never write VERIFIED yourself.
3. **Invariant: `python run.py selftest` stays all-green.** New feature = new checks in its own `*_selftest.py`, wired into `cmd_selftest` in `run.py`.
4. **Nothing submits an application without a human.** Do not weaken `apply/submit.py`, the DRY_RUN default, or the "pipeline never imports submit" test.
5. **No invented facts in resumes/answers.** The audit (`tailor/guard.py`) must keep passing for every user's profile, not just Kartik's.
6. **No personal data in anything shipped.** The product build must run from a sample profile. Kartik's real files (`profile/*.yaml`, `data/`, `output/`, `.env`) never go into an installer or a repo.
7. **No delete permission on Kartik's PC.** To remove a file, move it to `_to_delete/` and list it in section 5.
8. **Shared files** (`run.py`, `jobagent/schema.sql`, `jobagent/db.py`, `jobagent/config.py`, `requirements.txt`, this file): append/adjust minimally and add a line to the changelog. Schema changes: add via `_ensure_column`-style migrations, never drop/rename.
9. **Decisions belong to Kartik.** Record them in section 4; do not silently change product direction.
10. Prefer `git`: Kartik to run `git init` + commit (task O1). Then each work package = one commit.

## 2. Ownership map (who edits what)
| Area | Owner | Paths |
|---|---|---|
| Profile, onboarding, resume/answers generation, scoring config | **Session A (Core)** | `jobagent/profile/` (new), `jobagent/tailor/`, `jobagent/scoring/`, `jobagent/kb.py`, `jobagent/llm/`, `profile/` templates, dashboard Profile/Settings tabs |
| Packaging, installers, CI, licensing, updates, release audit | **Session B (Release)** | `packaging/` (new), `.github/workflows/` (new), `jobagent/licensing/` (new), `jobagent/updates/` (new), `scripts/` |
| Discovery + form filling | shared; coordinate in changelog | `jobagent/discovery/`, `jobagent/apply/` |
| Dashboard | shared; A owns Profile/Settings tabs, B owns License/Update tabs | `dashboard/app.py` |

## 3. Current state (verified facts only)
- Code for all 10 original phases exists (single-user, built around Kartik). Selftests all PASSED when last run (13 Oct): discovery, scoring, tailoring, form-fill, submit-gate, pipeline/feedback, company sources (sources selftest written after; confirm).
- **Results so far: `python run.py report` on 14 Nov shows 0 submitted applications.** There is no real outcome data yet.
- Unverified live: automatic submit; Lever forms; LLM answer polish; Workday discovery; dropdown-picking fix and assisted mode (`python run.py assist <company>`); Windows scheduler (`scripts/` is empty, so `schedule install` was never run).
- Known quirks: Postman board 404s from Kartik's PC; Twilio test job reports "no Submit button"; Elastic form needs dropdown answers (standing rule saved for sanctions questions).
- Stale files still on disk (cleanup, move to `_to_delete/`): `jobagent/fill/`, `jobagent/apply/filler.py`, `jobagent/apply/urls.py`.
- Hard-coded to Kartik (must become profile-driven): `profile/*.yaml`; `tailor/builder.py` (HEADLINES, SUMMARY_TAIL, SKILL_ORDER); `tailor/answers.py` (leadership text, "EY GDS", salary/notice wording); `apply/fields.py` (current company/title, India logic, standing answers); `scoring/rules.py` (CANDIDATE_TERMS, GAP_TERMS, BRANDS, role tiers); `scoring/engine.py` (EY mentions, FTE years); `kb.py`; `config.py` (India/international campaigns); `config/companies*.yaml` campaign names.

- 2026-11-16 update: `kb.load_yaml()` now returns the PROFILE (same keys as before plus `positioning`, `variants_meta`, `default_answers`, `resume_bullets`, `links`, `standing_answers`, `forbidden_patterns`, `prep_notes`). Until `profile/profile.yaml` exists it is assembled in memory from the four legacy files + `jobagent/profile/legacy_defaults.py` (Kartik's old hard-coded text). `legacy_defaults.py` must never be applied to another user.

## 4. Decisions (Kartik)
- 2026-11-14/15: sell as a **local app** for **Windows first, then Mac**; market **global**.
- **Profile setup/edit** replaces hard-coded identity; keep the no-invention audit.
- **Onboarding wizard** (CV upload -> extract facts -> user confirms each): AI model is either the user's own key (guide users to a free Gemini key) or a **paid add-on (credits)**. Must also work with NO key (offline extraction + manual entry).
  - Privacy constraint (Gemini API terms read 15 Nov 2026, versions up to Mar 2026): on the free/unpaid tier Google may use submitted content to improve products and human reviewers may read it; its terms say not to submit personal information to unpaid services; EEA/UK users get paid-tier terms. So: wizard shows a clear notice, strips name/phone/email/address before sending, and recommends a billing-enabled (paid-tier) key for people who care. Re-verify terms before launch.
- **Model:** lifetime license for the local engine + optional **subscription for Live Updates** (fixed form-filling rules, updated company/board lists, new ATS support). Sales page must state plainly what stops working if the subscription lapses (the app keeps running on the last downloaded rules; no new updates).
- **Payments:** use a merchant-of-record provider (Paddle / Lemon Squeezy / similar) so global tax invoices and VAT/GST are handled; Kartik still needs a legal entity or sole-proprietor setup and a lawyer review of Terms/Privacy and of automated form-filling. (Kartik: "idk" - see task O3.)
- **No Mac available:** build Mac in CI (GitHub macOS runners); find 2-3 Mac beta testers; Apple Developer account needed for signing/notarization.
- **Competitor research:** no reverse-engineering of competitors. The RE toolset is for auditing OUR OWN installer for leaked secrets/personal data (task B7).

## 5. Task board (claim by editing the Owner/Status columns)
Status: TODO / DOING / WRITTEN / VERIFIED / LIVE-TESTED / BLOCKED

### Owner (Kartik)
| ID | Task | Status |
|---|---|---|
| O1 | `git init`, first commit, `.gitignore` check (no personal data) | TODO |
| O2 | Use the tool for real: 20 applications via `assist`, record outcomes, share `python run.py report` | TODO |
| O3 | Business basics: entity/sole proprietorship, choose payment provider, 1-hour lawyer consult (Terms, Privacy, automated filling, refunds) | TODO |
| O4 | Find 2-3 Mac beta testers | TODO |
| O5 | Run `python run.py selftest` after each batch and paste failures to the session | ongoing |

### Session A - Core / Profile
| ID | Task | Status |
|---|---|---|
| A1 | Profile schema + loader (identity, preferences, per-country work authorization/salary, facts, standing answers, links). Migrate Kartik's files into it as the first profile. | WRITTEN (`jobagent/profile/`; `python run.py profile check|migrate`; Kartik has NOT yet run `profile migrate`) |
| A2 | Remove hard-coded Kartik data (list in section 3) -> read from profile; sample profile for tests | PARTIAL. Slice 1 WRITTEN: `tailor/builder.py`, `answers.py`, `prep.py`, `guard.py`, `pdf.py` links, `apply/fields.py` standing answers, `scoring/engine.py` EY text, fictional second user in `profile/sample.py` + leak test. REMAINING (slice 2): `scoring/rules.py` (CANDIDATE_TERMS, GAP_TERMS, BRANDS, role tiers), `apply/fields.py` (India/identity logic), `config/companies.yaml` campaign names, dashboard titles, `kb.sync_facts` naming |
| A3 | Profile editor in dashboard: add/edit/delete facts, each edit re-audited | TODO |
| A4 | Resume + answers generation from any profile (templates + optional LLM, audit kept) | TODO |
| A5 | Gemini provider behind `LLMProvider`; key storage (OS keychain); consent + PII-stripping before any send | TODO |
| A6 | Onboarding wizard: CV (PDF/DOCX) -> facts -> user confirms each; offline fallback | TODO |
| A7 | Scoring config presets (fresher / 1-3 yrs / experienced; target countries; global sponsorship logic) | TODO |

### Session B - Release / Packaging
| ID | Task | Status |
|---|---|---|
| B1 | App-data folder abstraction (user data outside the install dir; `platformdirs`) - touches `config.py`, coordinate with A | TODO |
| B2 | PyInstaller spike: launcher starts the dashboard and opens the browser; Playwright using installed Edge/Chrome (`channel=`) instead of bundled Chromium; measure size | TODO |
| B3 | Windows installer (Inno Setup), signing plan | TODO |
| B4 | GitHub Actions: build Windows + macOS artifacts on every tag | TODO |
| B5 | License keys: offline-verifiable signed keys + trial counter; MoR webhook notes | TODO |
| B6 | Live Updates: signed `updates.json` (company boards, form rules, versions); client fetch; subscription gating | TODO |
| B7 | Release audit of OUR build with the RE toolset (secrets, personal data, debug leftovers) | TODO |
| B8 | Mac: signing + notarization in CI; test with beta testers | TODO (needs O4) |

### Shared
| ID | Task | Status |
|---|---|---|
| S1 | Cleanup: move `jobagent/fill/`, `apply/filler.py`, `apply/urls.py` to `_to_delete/` | TODO |
| S2 | Live-test Lever + Workday paths; add SmartRecruiters/BambooHR | TODO |
| S3 | Sales page copy: lifetime vs subscription explained clearly | TODO (after B6) |

## 5a. LAUNCH CRITICAL PATH (see docs/LAUNCH_PLAN.md) - work these first
Order of importance for an Early Access launch on Windows in about 3 weeks:
1. **Session B:** B1 app-data folder, B2 installer spike (PyInstaller launcher + Playwright with installed Edge/Chrome), then B3 installer, B4 CI, B5 license, diagnostics export. START NOW: it is the long pole and independent of Session A.
2. **Session A:** profile-driven campaigns (home/abroad; replaces the INDIA_PRODUCT/INTERNATIONAL names in `config/companies*.yaml` and `discovery/pipeline.load_config`), then A6 onboarding wizard, A3 profile editor, A5 key setup + privacy notice.
3. **Kartik:** O1 git, O2 ten real applications, O3 business/legal, O4 beta users, demo video.
Everything else is v1.0.

## 5b. Backlog: ideas from competitors (HiringNow, JobsEye, Refro) - not started
| Idea | Why | Owner/Status |
|---|---|---|
| Cover-letter generator from facts (audited; BYOK or credits) | HiringNow and JobsEye both tailor cover letters; we have none | A, TODO (after A4) |
| Application receipt: save confirmation text + screenshot per application (also in `assist`) | HiringNow shows a 'receipt' per application; builds trust | shared, TODO |
| Repost detection: flag a job whose company+title+location was seen earlier under another id | commenters asked HiringNow how it tells fresh from relisted; we judge freshness from ATS dates only | shared, TODO |
| Mock interview (LLM chat, user's key) as paid add-on | HiringNow/others offer it; low priority | A, TODO |
| Starter board list shipped via Live Updates; user-added boards (already built: `sources`, `add-company`, site detection) | HiringNow's moat is a 247k-site index; ours is a curated list + user additions | B (B6), TODO |
| Bring-your-own-key is wanted by users (a HiringNow commenter asked for it) | confirms our onboarding choice | A5 |

## 6. Changelog (newest first; one line per change: date, session, what, files, status)
- 2026-11-18 | A | Scoring is profile-driven: `rules.configure(kb)` reads `profile.preferences` (role tiers, experience level, skills the user has, home cities/countries, bonuses). Kartik's values moved to `legacy_defaults.PREFERENCES` (same scores). A profile without preferences matches nothing and `profile check` says why. Discovery title pre-filter uses it. 11 new scoring tests incl. a second user. Also wrote docs/LAUNCH_PLAN.md | scoring/rules.py, engine.py, profile/*, discovery/pipeline.py, ats.py | WRITTEN (needs `python run.py selftest`)
- 2026-11-17 | A | Fixed 2 apply selftests that ignored Kartik's real standing rule (tests now build a context without it) | apply/selftest.py | WRITTEN
- 2026-11-16 | A | `python run.py watch [--every N] [--tailor]`: re-check boards every N minutes, print new qualified jobs (never applies) | jobagent/pipeline.py, run.py | WRITTEN
- 2026-11-16 | A | `add-company` / `sources` now find a company's job board from its website or careers page (and guess the /careers page from the name); tests added | jobagent/discovery/sources.py, sources_selftest.py | WRITTEN
- 2026-11-16 | A | Profile layer: `jobagent/profile/` (loader, validate, helpers, sample, legacy_defaults, selftest); `kb.load_yaml()` delegates to it; resume builder/answers/prep/guard read the profile; `profile` CLI | jobagent/profile, jobagent/tailor, jobagent/kb.py, run.py | WRITTEN (needs `python run.py selftest`)
- 2026-11-15 | A | Created this file; recorded decisions; PRODUCT_PLAN.md updated | docs/ | n/a
- 2026-11-14 | A | Wrote docs/PRODUCT_PLAN.md (competitors, gaps, phases) | docs/ | n/a
- 2026-10-13 | A | assist mode, standing answers, company sources + Workday discovery, dropdown/checkbox fixes | jobagent/apply, discovery | WRITTEN (selftest PASS on last run before these)

## 7. How to run (Kartik's PC, Windows, venv active)
```
python run.py selftest          # must be all PASS
python run.py discover ; python run.py score ; python run.py tailor --limit 10
python run.py assist Elastic    # fill in a visible browser, you click Submit, tool records it
python run.py dashboard         # keep running, open http://localhost:8501
python run.py report            # outcome numbers
```

## 8. Kickoff prompt for the OTHER Claude session (paste it there)
> You are Session B (Release/Packaging) on the project in E:\job_automation_agent. First read docs/COORDINATION.md and docs/PRODUCT_PLAN.md fully. Follow the ground rules exactly. Claim B1 and B2 on the task board (set status DOING), do not edit files owned by Session A, and before you stop update sections 3, 5 and 6 of COORDINATION.md. You cannot run code: write tests, mark work WRITTEN, and ask Kartik to run `python run.py selftest`.
