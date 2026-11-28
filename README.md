# Kartik Job Agent

Local, human-in-the-loop job search system. It finds fresh roles, scores them, builds truthful tailored
applications and prepares forms. You make the final decision and click Submit.

## Setup (Windows)
```
cd E:\job_automation_agent
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # then add GROQ_API_KEY
python run.py init          # creates data\jobagent.db and loads candidate facts
python run.py check
```

## Status
Phase 1 (skeleton) and Phase 2 (candidate knowledge base) are in place. See docs/TODO.md.
`DRY_RUN=true` by default; nothing is ever submitted without explicit per-application approval.
