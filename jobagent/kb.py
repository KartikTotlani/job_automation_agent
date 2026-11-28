"""Candidate knowledge base: loads profile/candidate_facts.yaml into SQLite and
enforces the no-hallucination rule (every resume bullet must cite a fact_id)."""
import json
import re

import yaml

from . import db
from .config import settings

PROTECTED_KEYWORDS = (
    "gender", "religion", "ethnic", "race", "disability", "marital",
    "veteran", "sexual orientation", "pronoun", "caste", "date of birth", "age",
)


def load_yaml() -> dict:
    """Name kept for compatibility: returns the user's profile (same keys as the old candidate_facts.yaml, plus more)."""
    from .profile import load_profile
    return load_profile()


def sync_facts() -> int:
    data = load_yaml()
    n = 0
    with db.session() as conn:
        for fact in data["facts"]:
            conn.execute(
                """INSERT OR REPLACE INTO candidate_facts
                   (fact_id, category, employer, statement, metric, tags, verified, source)
                   VALUES (?,?,?,?,?,?,1,'cv')""",
                (fact["id"], fact["category"], fact.get("employer"), fact["statement"],
                 fact.get("metric"), json.dumps(fact.get("tags", []))),
            )
            n += 1
        for fam, tags in data["resume_variants"].items():
            conn.execute(
                """INSERT OR IGNORE INTO resume_variants(variant_id, family, version, config, created_at)
                   VALUES (?,?,1,?,datetime('now'))""",
                (f"{fam}_V1", fam, json.dumps({"priority_tags": tags})),
            )
    return n


def select_facts_for_variant(family: str, limit: int = 12) -> list[dict]:
    """Rank verified facts by overlap with the variant's priority tags. Reorders only; never invents."""
    data = load_yaml()
    prio = set(data["resume_variants"][family])
    scored = []
    for fact in data["facts"]:
        overlap = len(prio & set(fact.get("tags", [])))
        if overlap:
            scored.append((overlap, fact))
    scored.sort(key=lambda x: -x[0])
    return [f for _, f in scored[:limit]]


def validate_bullets(bullets: list[dict]) -> list[str]:
    """bullets: [{'text': str, 'fact_ids': [..]}]. Returns a list of problems (empty = OK)."""
    known = {f["id"] for f in load_yaml()["facts"]}
    problems = []
    for b in bullets:
        ids = b.get("fact_ids") or []
        if not ids:
            problems.append(f"Bullet has no fact_id: {b.get('text', '')[:60]}")
        for i in ids:
            if i not in known:
                problems.append(f"Unknown fact_id {i}")
    return problems


# Whole-word match, so 'language' or 'manage' are not mistaken for 'age'.
_PROTECTED_RX = re.compile(
    r"\b(gender|religio\w*|ethnic\w*|race|racial|disabilit\w*|disabled|marital|veteran|sexual orientation|"
    r"pronouns?|caste|date of birth|dob|age)\b", re.I)


def is_protected_question(question: str) -> bool:
    return bool(_PROTECTED_RX.search(question))
