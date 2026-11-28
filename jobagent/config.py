import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent            # where the CODE lives
# Where the USER'S data lives (profile, database, outputs, settings). In development it is the project folder;
# the installed app sets JOBAGENT_HOME to a per-user folder so nothing is written into the install directory.
DATA_ROOT = Path(os.getenv("JOBAGENT_HOME") or ROOT)
load_dotenv(DATA_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    db_path: Path = DATA_ROOT / os.getenv("DB_PATH", "data/jobagent.db")
    llm_provider: str = os.getenv("LLM_PROVIDER", "groq")
    cheap_model: str = os.getenv("LLM_CHEAP_MODEL", "llama-3.1-8b-instant")
    strong_model: str = os.getenv("LLM_STRONG_MODEL", "llama-3.3-70b-versatile")
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    # Safety: submission is OFF unless explicitly disabled AND a human approves per application.
    dry_run: bool = os.getenv("DRY_RUN", "true").lower() != "false"
    facts_path: Path = DATA_ROOT / "profile" / "candidate_facts.yaml"
    max_job_age_days: int = 5
    india_max_job_age_days: int = 3
    daily_target: int = 10


def seed_user_data() -> None:
    """First run of an installed copy: create the data folders and copy the default (public) settings from the app folder.
    Never overwrites anything the user already has."""
    if DATA_ROOT == ROOT:
        return
    for d in ("profile", "data", "output", "config"):
        (DATA_ROOT / d).mkdir(parents=True, exist_ok=True)
    src = ROOT / "config"
    if src.exists():
        for f in src.iterdir():
            dst = DATA_ROOT / "config" / f.name
            if f.is_file() and not dst.exists():
                shutil.copy2(f, dst)
    env, example = DATA_ROOT / ".env", ROOT / ".env.example"
    if not env.exists() and example.exists():
        shutil.copy2(example, env)


seed_user_data()
settings = Settings()
