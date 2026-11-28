PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS companies (
    company_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL UNIQUE,
    company_type TEXT,            -- PRODUCT / SAAS / FINTECH / AI / CYBER / SERVICES / CONSULTING / STARTUP
    quality_score INTEGER,        -- 0-10
    known_sponsor INTEGER DEFAULT 0,
    notes        TEXT
);

CREATE TABLE IF NOT EXISTS jobs (
    job_id                 TEXT PRIMARY KEY,   -- stable hash of source + url
    company_id             INTEGER REFERENCES companies(company_id),
    company                TEXT NOT NULL,
    title                  TEXT NOT NULL,
    location               TEXT,
    country                TEXT,
    url                    TEXT NOT NULL,
    source                 TEXT NOT NULL,      -- greenhouse / lever / ashby / ...
    campaign               TEXT NOT NULL,      -- INTERNATIONAL / INDIA_PRODUCT
    posted_at              TEXT,               -- ISO8601, from ATS data (not search snippets)
    discovered_at          TEXT NOT NULL,
    last_seen              TEXT NOT NULL,
    visa_status            TEXT DEFAULT 'UNCLEAR',   -- VERIFIED / LIKELY / UNCLEAR / NO
    visa_confidence        TEXT DEFAULT 'UNCLEAR',
    visa_source_url        TEXT,
    visa_evidence_text     TEXT,
    visa_checked_at        TEXT,
    experience_requirement TEXT,
    description            TEXT,
    match_score            INTEGER,
    score_breakdown        TEXT,               -- JSON
    recommended_cv         TEXT,               -- AI_ENGINEER / DATA_ENGINEER / AI_SECURITY / BACKEND_CLOUD / DATA_AI_CONSULTING
    status                 TEXT NOT NULL DEFAULT 'DISCOVERED',
    reject_reason          TEXT,
    UNIQUE (source, url)
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_campaign ON jobs(campaign, match_score);

CREATE TABLE IF NOT EXISTS candidate_facts (
    fact_id    TEXT PRIMARY KEY,     -- e.g. EY-001
    category   TEXT NOT NULL,        -- experience / project / research / achievement / skill / education
    employer   TEXT,
    statement  TEXT NOT NULL,
    metric     TEXT,                 -- only if verified
    tags       TEXT,                 -- JSON list
    verified   INTEGER NOT NULL DEFAULT 1,
    source     TEXT                  -- cv / user_prompt
);

CREATE TABLE IF NOT EXISTS resume_variants (
    variant_id  TEXT PRIMARY KEY,    -- AI_ENGINEER_V1 ...
    family      TEXT NOT NULL,
    version     INTEGER NOT NULL DEFAULT 1,
    config      TEXT,                -- JSON: fact ordering / emphasis
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tailored_resumes (
    tailored_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id       TEXT NOT NULL REFERENCES jobs(job_id),
    variant_id   TEXT REFERENCES resume_variants(variant_id),
    file_path    TEXT,
    fact_ids     TEXT,               -- JSON list: every bullet maps to a fact
    created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS applications (
    application_id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id         TEXT NOT NULL UNIQUE REFERENCES jobs(job_id),
    tailored_id    INTEGER REFERENCES tailored_resumes(tailored_id),
    status         TEXT NOT NULL DEFAULT 'SHORTLISTED',
    -- DISCOVERED SHORTLISTED TAILORED READY_TO_SUBMIT SUBMITTED REJECTED SCREEN
    -- INTERVIEW FINAL_ROUND OFFER WITHDRAWN NEEDS_HUMAN
    needs_human_reason TEXT,
    dry_run        INTEGER NOT NULL DEFAULT 1,
    submitted_at   TEXT,
    approved_by_human_at TEXT,
    updated_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS application_answers (
    answer_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL REFERENCES applications(application_id),
    question       TEXT NOT NULL,
    answer         TEXT,
    needs_human    INTEGER NOT NULL DEFAULT 0,   -- protected-characteristic or unknown questions
    created_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    run_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign      TEXT NOT NULL,
    started_at    TEXT NOT NULL,
    finished_at   TEXT,
    discovered    INTEGER DEFAULT 0,
    qualified     INTEGER DEFAULT 0,
    ready         INTEGER DEFAULT 0,
    notes         TEXT
);

CREATE TABLE IF NOT EXISTS events (
    event_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id     INTEGER REFERENCES runs(run_id),
    job_id     TEXT,
    event_type TEXT NOT NULL,
    detail     TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS outcomes (
    outcome_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL REFERENCES applications(application_id),
    outcome        TEXT NOT NULL,    -- RESPONSE / SCREEN / INTERVIEW / FINAL_ROUND / OFFER / REJECTED
    occurred_at    TEXT NOT NULL,
    notes          TEXT
);

CREATE TABLE IF NOT EXISTS llm_cache (
    cache_key  TEXT PRIMARY KEY,     -- hash of task + model + prompt
    task       TEXT NOT NULL,
    response   TEXT NOT NULL,
    created_at TEXT NOT NULL
);
