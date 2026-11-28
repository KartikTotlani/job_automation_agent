"""Loads the user's profile.

Source of truth: profile/profile.yaml (single file, schema v1).
Until that file exists, the original four files are assembled in memory ("legacy mode") so nothing breaks:
  candidate_facts.yaml + resume_bullets.yaml + links.yaml + standing_answers.yaml  (+ legacy_defaults)
`python run.py profile migrate` writes profile.yaml once; after that the legacy files are no longer read.
Every consumer receives the SAME dict shape (a superset of the old candidate_facts.yaml)."""
import copy
from pathlib import Path

import yaml

from ..config import ROOT

PROFILE_FILE = "profile.yaml"
LEGACY_FILES = {"facts": "candidate_facts.yaml", "bullets": "resume_bullets.yaml",
                "links": "links.yaml", "standing": "standing_answers.yaml"}


def profile_dir() -> Path:
    """Where the user's profile lives. (Packaging will point this at the OS app-data folder.)"""
    return ROOT / "profile"


def _read(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None


def profile_source() -> str:
    f = profile_dir() / PROFILE_FILE
    return str(f) if f.exists() else "legacy files (profile/candidate_facts.yaml + resume_bullets.yaml + links.yaml + standing_answers.yaml)"


def normalize(p: dict) -> dict:
    """Fills structural defaults ONLY. Never injects anyone's personal text."""
    p = p or {}
    p.setdefault("schema_version", 1)
    ident = p.setdefault("identity", {})
    ident.setdefault("work_authorization", {})
    if not ident.get("home_country"):
        keys = [k for k in (ident.get("work_authorization") or {}) if k not in ("all_other_countries", "other")]
        if keys:
            ident["home_country"] = keys[0]
    for k, default in (("education", []), ("facts", []), ("skills", {}), ("resume_variants", {}),
                       ("variants_meta", {}), ("positioning", {}), ("default_answers", {}), ("resume_bullets", {"entries": []}),
                       ("links", {}), ("standing_answers", []), ("needs_human_input", []), ("forbidden_patterns", []),
                       ("prep_notes", []), ("preferences", {})):
        if p.get(k) is None:
            p[k] = copy.deepcopy(default)
    p["resume_bullets"].setdefault("entries", [])
    return p


def _legacy_profile() -> dict:
    from . import legacy_defaults as L
    d = profile_dir()
    facts = _read(d / LEGACY_FILES["facts"])
    if not facts:
        raise FileNotFoundError(f"No profile found. Expected {d / PROFILE_FILE} or {d / LEGACY_FILES['facts']}")
    p = copy.deepcopy(facts)
    bullets = copy.deepcopy(_read(d / LEGACY_FILES["bullets"]) or {"entries": []})
    L.apply_bullet_defaults(bullets)
    p["resume_bullets"] = bullets
    p["links"] = _read(d / LEGACY_FILES["links"]) or {}
    p["standing_answers"] = (_read(d / LEGACY_FILES["standing"]) or {}).get("standing_answers", [])
    p["positioning"] = dict(L.POSITIONING)
    p["variants_meta"] = copy.deepcopy(L.VARIANTS_META)
    p["default_answers"] = copy.deepcopy(L.DEFAULT_ANSWERS)
    p["forbidden_patterns"] = list(L.FORBIDDEN_PATTERNS)
    p["prep_notes"] = list(L.PREP_NOTES)
    p["preferences"] = copy.deepcopy(L.PREFERENCES)
    p.setdefault("identity", {}).setdefault("employer_short", L.EMPLOYER_SHORT)
    return normalize(p)


def load_profile(path=None) -> dict:
    f = Path(path) if path else profile_dir() / PROFILE_FILE
    if f.exists():
        return normalize(_read(f))
    if path:
        raise FileNotFoundError(str(f))
    return _legacy_profile()


def save_profile(p: dict, path=None) -> Path:
    f = Path(path) if path else profile_dir() / PROFILE_FILE
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".yaml.tmp")
    tmp.write_text(yaml.safe_dump(p, sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8")
    tmp.replace(f)
    return f


def migrate_legacy(force: bool = False) -> Path:
    """One-time: write profile.yaml from the legacy files. Originals are left in place (archive them yourself)."""
    f = profile_dir() / PROFILE_FILE
    if f.exists() and not force:
        raise FileExistsError(f"{f} already exists. Use --force to overwrite it.")
    return save_profile(_legacy_profile(), f)
