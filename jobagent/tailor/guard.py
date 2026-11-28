"""No-hallucination audit. A resume is only written if this returns an empty list.
Checks: every bullet maps to a real fact; numbers in bullets/summary exist in the mapped facts; and none of the
USER'S OWN forbidden claims (profile.forbidden_patterns, e.g. '2+ years full-time') appear."""
import re

NUM = re.compile(r"\d+(?:\.\d+)?")


def nums(s: str) -> set:
    return set(NUM.findall(s or ""))


def _forbidden(kb: dict) -> list:
    out = []
    for p in kb.get("forbidden_patterns") or []:
        try:
            out.append(re.compile(p, re.I))
        except re.error:
            continue
    return out


def audit_resume(resume: dict, kb: dict) -> list[str]:
    facts = {f["id"]: f for f in kb["facts"]}
    forbidden = _forbidden(kb)
    ident = " ".join(str(v) for v in kb["identity"].values() if isinstance(v, (str, int, float)))
    all_text = ident + " " + " ".join(f["statement"] + " " + (f.get("metric") or "") for f in kb["facts"])
    problems: list[str] = []

    s = resume["summary"]
    extra = nums(s) - nums(all_text)
    if extra:
        problems.append(f"Summary contains unsupported numbers {sorted(extra)}")
    for rx in forbidden:
        if rx.search(s):
            problems.append(f"Summary contains a claim you forbid: {rx.pattern}")

    for sec in resume["sections"]:
        for ent in sec["entries"]:
            for b in ent["bullets"]:
                f = facts.get(b.get("fact_id"))
                if f is None:
                    problems.append(f"Bullet without a valid fact_id: {b['text'][:60]}")
                    continue
                if not f.get("statement"):
                    problems.append(f"Fact {b['fact_id']} has no statement")
                allowed = nums(f["statement"]) | nums(f.get("metric") or "") | nums(ident)
                bad = nums(b["text"]) - allowed
                if bad:
                    problems.append(f"Numbers {sorted(bad)} in a bullet are not supported by {b['fact_id']}: {b['text'][:60]}")
                for rx in forbidden:
                    if rx.search(b["text"]):
                        problems.append(f"A claim you forbid appears in bullet {b['fact_id']}: {rx.pattern}")
    return problems
