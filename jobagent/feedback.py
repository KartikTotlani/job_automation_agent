"""Phase 9: learn from outcomes WITHOUT touching candidate facts.

Only ranking weights change: a job's score is nudged by at most +/-5 points when your own results show a country or
role family converting better or worse than your overall average. It stays inert until there is enough data
(20+ submitted applications overall, 5+ in the segment) and is smoothed so a couple of lucky replies cannot swing it.
Also writes the 'after every 50 applications' report."""
import re
from datetime import datetime, timezone

from . import db
from .config import ROOT

MIN_TOTAL, MIN_SEG, K, CAP = 20, 5, 10, 5
REPORT_DIR = ROOT / "output" / "reports"

_FAMILIES = [("AI/ML", r"\b(ai|ml|llm|genai|machine learning)\b"), ("Data", r"\bdata\b|analytics"),
             ("Security", r"security|cyber"), ("Backend/Cloud", r"backend|cloud|devops|sre|infrastructure|software"),
             ("Analyst/Consulting", r"analyst|consult")]

SQL = """SELECT a.application_id, j.country, j.title, j.company, j.recommended_cv, j.source, j.visa_status,
                MAX(o.outcome IN ('SCREEN','INTERVIEW','FINAL_ROUND','OFFER')) AS screen,
                MAX(o.outcome IN ('INTERVIEW','FINAL_ROUND','OFFER')) AS interview,
                MAX(o.outcome IN ('FINAL_ROUND','OFFER')) AS final,
                MAX(o.outcome = 'OFFER') AS offer
         FROM applications a JOIN jobs j ON j.job_id = a.job_id
         LEFT JOIN outcomes o ON o.application_id = a.application_id
         WHERE a.submitted_at IS NOT NULL GROUP BY a.application_id"""


def role_family(title: str) -> str:
    t = (title or "").lower()
    for name, rx in _FAMILIES:
        if re.search(rx, t):
            return name
    return "Other"


def seg_adjustment(succ: int, apps: int, overall: float) -> int:
    """Points (-5..+5) for one segment. Pure and smoothed toward the overall rate with prior strength K."""
    if apps < MIN_SEG or overall <= 0:
        return 0
    smoothed = (succ + K * overall) / (apps + K)
    return max(-CAP, min(CAP, round((smoothed - overall) * 30)))


def collect(conn) -> list[dict]:
    out = []
    for r in conn.execute(SQL).fetchall():
        out.append({"country": r["country"], "family": role_family(r["title"]), "company": r["company"],
                    "variant": r["recommended_cv"], "source": r["source"], "sponsorship": r["visa_status"],
                    "screen": int(r["screen"] or 0), "interview": int(r["interview"] or 0),
                    "final": int(r["final"] or 0), "offer": int(r["offer"] or 0)})
    return out


def load_adjuster(conn):
    """Returns f(job) -> int points. Always 0 until there is enough outcome data."""
    apps = collect(conn)
    if len(apps) < MIN_TOTAL:
        return lambda job: 0
    overall = sum(a["screen"] for a in apps) / len(apps)

    def seg(key: str, val):
        sub = [a for a in apps if a[key] == val]
        return len(sub), sum(a["screen"] for a in sub)

    def adj(job: dict) -> int:
        total = 0
        for key, val in (("country", job.get("country")), ("family", role_family(job.get("title") or ""))):
            n, s = seg(key, val)
            total += seg_adjustment(s, n, overall)
        return max(-CAP, min(CAP, total))
    return adj


def _pct(a: int, b: int) -> str:
    return f"{round(100 * a / b, 1) if b else 0.0}%"


def _table(apps: list[dict], key: str, title: str) -> list[str]:
    groups: dict = {}
    for a in apps:
        g = groups.setdefault(a[key] or "?", [0, 0, 0, 0])
        g[0] += 1
        g[1] += a["screen"]
        g[2] += a["interview"]
        g[3] += a["offer"]
    lines = [f"### {title}", "", "| segment | applications | screens | interviews | offers | screen rate |", "|---|---|---|---|---|---|"]
    for k, g in sorted(groups.items(), key=lambda kv: -kv[1][0]):
        lines.append(f"| {k} | {g[0]} | {g[1]} | {g[2]} | {g[3]} | {_pct(g[1], g[0])} |")
    return lines + [""]


def build_report(apps: list[dict]) -> str:
    n = len(apps)
    sc, iv, fr, of = (sum(a[k] for a in apps) for k in ("screen", "interview", "final", "offer"))
    overall = sc / n if n else 0
    lines = [f"# Application report ({n} submitted)", f"_Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}_", "",
             f"- Applications: **{n}**  |  Screens: **{sc}**  |  Interviews: **{iv}**  |  Final rounds: **{fr}**  |  Offers: **{of}**",
             f"- Application -> screen: **{_pct(sc, n)}**  |  Screen -> interview: **{_pct(iv, sc)}**  |  "
             f"Interview -> offer: **{_pct(of, iv)}**  |  Application -> interview: **{_pct(iv, n)}**", ""]
    if n >= 150:
        verdict = ("rework the strategy" if iv == 0 else "weak but promising" if iv == 1 else "healthy" if iv <= 3 else "strong")
        lines += [f"**Against the 150-application experiment ({iv} interviews): {verdict}.**", ""]
    else:
        lines += [f"_{n}/150 applications: the 2% application->interview benchmark is only meaningful near 150._", ""]
    for key, title in (("country", "By country"), ("family", "By role family"), ("company", "By company"),
                       ("variant", "By resume variant"), ("source", "By source"), ("sponsorship", "By sponsorship status")):
        lines += _table(apps, key, title)
    recs = []
    for key, label in (("country", "country"), ("family", "role family"), ("variant", "resume variant")):
        seen = {}
        for a in apps:
            seen.setdefault(a[key], []).append(a["screen"])
        for val, xs in seen.items():
            m, s = len(xs), sum(xs)
            if m >= MIN_SEG and overall > 0 and s >= 2 and s / m >= overall + 0.10:
                recs.append(f"Prioritise {label} **{val}**: {_pct(s, m)} screen rate vs {_pct(sc, n)} overall ({m} applications).")
            elif m >= 8 and s / m <= max(0.0, overall - 0.05):
                recs.append(f"Deprioritise {label} **{val}**: {_pct(s, m)} screen rate vs {_pct(sc, n)} overall ({m} applications).")
    lines += ["## Recommendations", ""] + (["- " + r for r in recs] if recs else ["- Not enough data yet for segment-level advice."])
    lines += ["", "_Ranking adjustments from this data are limited to +/-5 points and never change your facts or resumes._"]
    return "\n".join(lines) + "\n"


def write_report(path=None) -> str:
    with db.session() as conn:
        apps = collect(conn)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    p = path or (REPORT_DIR / "report_latest.md")
    p.write_text(build_report(apps), encoding="utf-8")
    return str(p)


def maybe_report() -> str | None:
    """Writes report_after_N_applications.md the first time total submitted applications reach a multiple of 50."""
    with db.session() as conn:
        total = len(collect(conn))
    block = (total // 50) * 50
    if block < 50:
        return None
    p = REPORT_DIR / f"report_after_{block}_applications.md"
    if p.exists():
        return None
    return write_report(p)
