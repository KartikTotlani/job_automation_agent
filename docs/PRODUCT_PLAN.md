# Plan: sell the job agent as a local app (Windows .exe + Mac .app)

_Drafted 14 Nov 2026. Code state is as of 13 Oct; I have no usage data since then._

## 1. Positioning (vs what's already out there)

| | JobsEye (jobseye.in) | Refro (refro.tannatsri.com) | Ours |
|---|---|---|---|
| Delivery | Cloud service | Web app + browser extension | **Local app on the user's machine** |
| What it does | Applies on company careers pages for you; 3,700+ companies; resume tailoring; referral requests | Referral-focused job CRM: save jobs, track contacts and outreach | Finds fresh jobs, scores fit, tailors a truthful resume, fills the form, **user approves** |
| Pricing (as listed) | Per-application packs: Rs 399 / 20, Rs 699 / 50, Rs 1,299 / 150; 15 free | Early stage (Product Hunt launch, little traction visible) | To decide (see section 6) |
| Claims | "71% shortlisted within 12 days" for 50+ applications (self-reported, unverified) | none checked | Do **not** copy claims. Earn our own numbers first |

_I could not read the Reddit thread (the site blocks my fetch), so nothing here relies on it._

**Our angle:** privacy (CV, answers, phone, email never leave the PC), no per-application fee, a truthfulness audit on every resume, human approval before anything is sent, quality over volume. Refro is complementary (tracking and referrals), not a direct rival.

## 2. Where we stand

**Built (single-user, Kartik's profile):** discovery from Greenhouse / Lever / Ashby / Workday (118+ boards, user-editable list), hard filters and 0-100 scoring with sponsorship evidence, 5 resume variants with a no-invention audit, answer package and interview prep, Streamlit dashboard, form filling (Greenhouse, Lever, Ashby), assisted apply, guarded submit, outcome-based ranking nudge, 48-hour scheduler.

**Proven by tests on your machine:** every self-test passed through 13 Oct, including a real-browser test on a fake form.

**Not proven:** the automatic submit has never touched a live site; Lever forms never filled live; LLM answer polish never run with a key; volume was 1-3 qualified jobs per run, not 10; no outcome data (applications, replies, interviews) has been shared with me since 13 Oct. **Without your own results there is nothing honest to put on a sales page.**

## 3. What must change before anyone else can use it

**A. Remove Kartik from the code** (the biggest job)
- Identity, "Ernst & Young GDS / Advanced Analyst", salary, notice period, work authorization, standing answers: move into a profile the user fills in.
- Resume summaries and bullets are hand-written for you: replace with generation from the user's own facts, keeping the audit (every bullet maps to a fact; no invented numbers).
- Skill vocabulary, role families, experience tolerance, countries, visa logic: make configurable (presets: fresher / 1-3 yrs / experienced; India / abroad).
- Company boards: ship a starter list; user adds more (already works via `config/my_companies.txt`).

**B. Onboarding wizard:** upload CV -> extract facts -> user confirms each fact -> pick target roles, countries, salary -> done. Needs an LLM (user's own key, or our credits) or a solid CV parser. Human confirmation of extracted facts is mandatory.

**C. Reliability:** ATS forms change. Needs (1) fill-failure reports the user can send (no personal data), (2) a way to push form-handling fixes and updated company lists without a full reinstall, (3) tests on real forms for Lever and more ATSs (SmartRecruiters, BambooHR; Workday stays manual because of logins).

**D. Packaging**
- Windows: PyInstaller (one-folder) + installer (Inno Setup), code-signed to avoid SmartScreen warnings.
- Mac: build on a Mac (GitHub Actions macOS runners work, so you don't need to own one), Apple Developer ID signing and notarization, DMG.
- Browser: let Playwright use the user's installed Edge/Chrome instead of shipping our own Chromium (smaller installer; verify it behaves the same).
- UI: ship Streamlit in a launcher for the beta (works, but packaging it is fiddly). For 1.0, move to a small local web server plus a desktop window.
- User data in the OS app-data folder, never in the install folder; one-click export and delete.
- Auto-update channel.

**E. Business and legal**
- Licensing: signed license keys that work offline, with a trial (for example 10 tailored applications).
- Payments: a merchant-of-record (Paddle or Lemon Squeezy) or Razorpay for India-only; handles tax invoices.
- Terms, privacy policy (India DPDP Act), refund policy, clear wording that the user is responsible for the accuracy of what is sent.
- Legal review of automated form-filling against each ATS's terms; keep the rules: no CAPTCHA solving, no scraping LinkedIn/Naukri, human approval before submit.
- Name and trademark check.

## 4. Phased plan (rough; one developer plus me; Mac needs a tester)

1. **Weeks 0-2 - Prove it on you.** Use it daily: real applications, assisted mode, record outcomes. Fix the top failures. Output: your own numbers and 2-3 honest case studies.
2. **Weeks 2-5 - Make it generic.** Profile-driven (3A), onboarding wizard (3B), sample profile for tests, migrate your data out of the repo.
3. **Weeks 5-7 - Windows beta.** Installer, signing, update check, 10-20 beta users, diagnostics bundle.
4. **Weeks 7-9 - Mac + licensing.** CI builds for both, notarization, license keys, payments, docs and short videos.
5. **Weeks 9-11 - Launch.** Free tier plus paid tier, pricing test, support channel. Then widen ATS coverage and add a referral/tracker feature if users ask.

## 5. Biggest risks
- **Form breakage** (ongoing maintenance, the real cost of this product).
- **"Spam applier" reputation** and ATS blocking: stay quality-first and human-approved; do not market "apply to 100".
- **Piracy** of a Python app: acceptable; value is in updates and the maintained company/form data.
- **Support load** from non-technical users (install problems, antivirus warnings).
- **Unproven outcomes:** do not publish claims until you have real data.

## 6. Decisions needed from you
1. Market: India only first, or global from day one?
2. Pricing model to test: one-time license, monthly, or yearly (a flat price against JobsEye's per-application packs is the contrast).
3. AI: user brings their own API key (cheaper for us, more setup for them) or we sell credits.
4. Do you have a Mac or a Mac-using beta tester? Budget for signing certificates (Apple Developer Program is paid yearly; Windows signing certificates vary, check current pricing and eligibility)?
5. Solo, or are there partners/developers? That changes the timeline most.

## 7. Decisions made (15 Nov 2026) - details in docs/COORDINATION.md
- Market: **global**. Platforms: **Windows first**, Mac second (built in CI; no Mac owned, so beta testers are needed).
- **Profile setup and editing** replaces the hard-coded identity; the no-invention audit stays.
- **Onboarding wizard** (CV -> facts -> user confirms): user's own AI key (guided free Gemini key) or a paid credits add-on; must also work with no key. Privacy note: on Gemini's free tier Google may use submitted content to improve its products and reviewers may read it, and its terms say not to send personal information to unpaid services (EEA/UK get paid-tier terms). So the wizard strips name/phone/email/address before any send, shows a notice, and recommends a paid-tier key; re-check the terms before launch.
- **Pricing model:** lifetime license for the local engine + optional **Live Updates subscription** (form fixes, company lists, new ATS support). The sales page must say exactly what happens when the subscription lapses.
- Payments via a merchant-of-record provider; legal setup and lawyer review are owner tasks (O3).
- Team: Kartik + two Claude sessions (A: core/profile, B: release/packaging) coordinated through docs/COORDINATION.md.
- **Honest status:** as of 14 Nov the report shows 0 submitted applications, so the first step is still using the tool for real and collecting results.

## 8. Competitor note: HiringNow (checked 16 Nov 2026, from its Product Hunt page; claims are theirs, unverified)
- US cloud product, freemium: 10 free auto-applies, paid plans listed from $29 up to $99 a month; launched on Product Hunt this week and ranked #1 for the day at the time I looked.
- Claims it checks 247,000+ company career sites every 5 minutes (a mix of ATS APIs and scraping public career pages), matches jobs to your profile, tailors resume and cover letter, applies on the employer's own site **only with your approval**, and keeps a receipt per application. Also resume builder, mock interviews, and a free tool showing when a job was first posted.
- Takeaways: (1) the market is moving to 'find first, apply first' and 'only with your approval', which is our design too; (2) their moat is a huge job index, ours is privacy plus a truthful audit plus no per-application fee; (3) a commenter asked for bring-your-own-API-key, which supports our onboarding choice; (4) commenters asked how they tell a fresh job from a relisted one, a gap we can close.
- Borrowed now (already built): `watch` mode (re-check boards on a timer) and finding a company's job board from its website. Backlog in docs/COORDINATION.md section 5b: cover letters, application receipts, repost detection, mock interviews.
