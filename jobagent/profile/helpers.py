"""Small profile questions the answer/prep code needs, so no country is hard-coded."""


def home_country(kb: dict) -> str:
    return (kb.get("identity") or {}).get("home_country") or ""


def authorized_countries(kb: dict) -> set:
    wa = (kb.get("identity") or {}).get("work_authorization") or {}
    return {k for k in wa if k not in ("all_other_countries", "other")}


def at_home(job: dict, kb: dict) -> bool:
    home = home_country(kb)
    return job.get("visa_status") == "NOT_REQUIRED" or (bool(home) and (job.get("country") or "") == home)


def is_authorized_here(job: dict, kb: dict) -> bool:
    """True when the user needs no sponsorship for this job's country."""
    return at_home(job, kb) or (job.get("country") or "") in authorized_countries(kb)
