# Architecture

Pipeline: DISCOVER -> FILTER -> SCORE -> TAILOR -> FILL -> HUMAN GATE -> SUBMIT -> TRACK -> LEARN

Shared foundation: Candidate KB (verified facts), SQLite, LLMProvider (Groq first), Streamlit dashboard.

## Foundation decision
No existing job-agent repo has been inspected or adopted yet. Phase 1 is a clean skeleton so the
no-hallucination KB, sponsorship evidence fields and the human submission gate are native, not bolted on.
Candidate open-source pieces to evaluate in Phase 3 (discovery): ATS public JSON endpoints
(Greenhouse boards API, Lever postings API, Ashby posting API) rather than scraping.

## Safety rules enforced in code
- dry_run defaults to true. Submission requires an explicit per-application human approval timestamp.
- Every resume bullet must cite fact_ids from candidate_facts.yaml (kb.validate_bullets).
- Questions on protected characteristics or unknown facts set needs_human and stop (kb.is_protected_question).
- Visa status is stored as VERIFIED / LIKELY / UNCLEAR / NO with source_url, evidence_text, checked_at.
- LLM responses are cached in SQLite so a job is never sent to the model twice.
- No CAPTCHA solving, MFA bypass or anti-bot bypass.

## Modules (current)
- jobagent/config.py     settings from .env
- jobagent/db.py         SQLite connection and schema init
- jobagent/schema.sql    all 10 required tables + llm_cache
- jobagent/kb.py         candidate knowledge base, fact selection per CV variant, bullet validation
- jobagent/llm/          LLMProvider abstraction, Groq provider (retries, backoff, rate limit), cached wrapper
