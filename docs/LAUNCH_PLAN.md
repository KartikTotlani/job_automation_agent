# Launch plan: Early Access on Windows in about 3 weeks

_Drafted 18 Nov 2026. Goal: the first paying users on a Windows installer, sold honestly as "early access". Everything not on the critical path waits for v1.0._

## 1. The cut line

**MUST be in the early-access build**
1. **Works end to end for someone who is not Kartik.** Profile (built), scoring preferences (built, 17 Nov), campaigns driven by the profile (home market vs abroad), **onboarding wizard** (CV -> facts -> user confirms; bring-your-own key, with a no-key manual path), **profile editor** in the dashboard. _Owner: Session A._
2. **Windows installer**: one click, starts the dashboard and opens the browser, user data in the app-data folder, uses the user's installed Edge/Chrome for form filling. _Owner: Session B._
3. **License key + trial** (for example 7 days or 10 tailored applications). _Owner: Session B._
4. **Safety stays on by default**: DRY_RUN, human approval, assisted apply, audit that blocks invented facts. _Done._
5. **Landing page with checkout, Terms, Privacy, Refund policy.** _Owner: Kartik (I draft the copy)._
6. **Support path**: an email/Discord, plus a "save diagnostics" button that exports logs with no personal data. _Owner: Session B._

**SHOULD (v1.0, after launch):** Live Updates subscription and auto-update, Mac build, cover letters, application receipts, repost flags, mock interviews.

**WON'T (not this year):** a cloud job index, a browser extension, mobile, team plans.

## 2. Timeline (3 weeks)

| Days | Kartik | Session A (core) | Session B (release) |
|---|---|---|---|
| 1-3 | `git init` + first commit; open the payment-provider account; make 10 REAL applications with `assist` and record them | Profile-driven campaigns (home/abroad); wizard skeleton | B1 app-data folder; B2 installer spike: does a PyInstaller build start the dashboard and fill a form? |
| 4-10 | Landing page, pricing, legal templates + a 1-hour lawyer review | Onboarding wizard (CV upload -> facts -> confirm); Gemini/Groq key setup with the privacy notice; profile editor | Installer (Inno Setup), CI build on every tag, license check, diagnostics export |
| 11-14 | **Closed beta: 5-10 people** (friends, a Reddit post). Watch what breaks | Fix onboarding problems | Fix install problems; antivirus/SmartScreen handling |
| 15-21 | Fix top issues; decide the price; announce to the waitlist | Polish | Signed installer; release notes |

## 3. Pricing: hypotheses to test, not facts
- Competitors seen: HiringNow (cloud) lists $29 to $99 a month; JobsEye sells packs (about Rs 399 for 20, Rs 699 for 50, Rs 1,299 for 150 applications).
- Our contrast: **pay once, your data stays on your PC, no per-application fee.**
- To test with the waitlist: an early-access one-time price for the first ~100 buyers that includes all updates until 1.0 plus 6 months; later a separate Live Updates subscription (new form fixes, company lists, new job systems). Say plainly what stops if the subscription lapses.

## 4. What I need from Kartik (checklist)
- [ ] `git init` and commit (so three editors can undo mistakes)
- [ ] 10 real applications with `python run.py assist <company>`, results recorded; share `python run.py report`
- [ ] Decide: sole proprietor or company; open an account with a merchant-of-record payment provider (they handle tax invoices)
- [ ] Book a 1-hour tech-lawyer review: Terms, Privacy, refunds, and whether automated form filling is acceptable under the main job systems' terms
- [ ] Open the second Claude session with the kickoff prompt in `docs/COORDINATION.md` (section 8) so packaging starts now
- [ ] 5-10 beta users on Windows
- [ ] A short demo video (screen recording of one full application)

## 5. Honest risks
| Risk | Mitigation |
|---|---|
| Form filling breaks when a job system changes | Diagnostics export; fast hotfix releases; assisted mode as the fallback (the user finishes the form) |
| Antivirus / SmartScreen warnings on a new installer | Code signing; submit to Microsoft for reputation; clear install notes |
| No proof of results yet (0 submitted as of 14 Nov) | Sell as early access; no success-rate claims until real data exists |
| Free Gemini keys: Google may use the data on its free tier | Strip name/phone/email before sending; show a notice; recommend a paid-tier key; offer a no-key path |
| Legal exposure from automated applying | Human approval stays; lawyer review before launch; user is responsible for accuracy |
| Support load | Short setup guide, diagnostics button, one support channel |

## 6. Done means
- A clean Windows 10/11 PC installs it and reaches a working dashboard in under 5 minutes.
- 5 beta users finish onboarding in under 15 minutes and each submits at least one real application.
- `python run.py selftest` is all green and the installer smoke test passes in CI.
- Landing page, checkout and legal pages are live; a purchase issues a working license key.
