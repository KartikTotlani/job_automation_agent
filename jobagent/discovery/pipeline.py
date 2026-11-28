import time
from collections import Counter
from datetime import datetime, timezone

import yaml

from .. import db
from ..config import ROOT
from . import common
from .ats import FETCHERS, enrich_greenhouse
from .common import BoardNotFound, FetchError
from .models import JobPosting

CONFIG_DIR = ROOT / "config"
AUTO_PATH = CONFIG_DIR / "companies_auto.yaml"


_KIND_ALIAS = {"INDIA_PRODUCT": "home", "HOME": "home", "INTERNATIONAL": "abroad", "ABROAD": "abroad"}


def apply_profile_campaigns(cfg: dict, prof_campaigns: list) -> None:
    """Replaces the default India/international campaigns with the user's own (profile.preferences.campaigns), and maps the
    starter company list (which names INDIA_PRODUCT / INTERNATIONAL) onto the user's home / abroad campaigns."""
    cfg["campaigns"] = {c["name"]: {"countries": c["countries"], "max_age_days": c.get("max_age_days", 5),
                                    "visa": c.get("visa", "UNCLEAR")} for c in prof_campaigns}
    by_kind: dict = {}
    for c in prof_campaigns:
        by_kind.setdefault(c.get("kind"), []).append(c["name"])
    for comp in cfg["companies"]:
        kinds = []
        for n in comp.get("campaigns", []):
            k = _KIND_ALIAS.get(n)
            if k and k not in kinds:
                kinds.append(k)
        comp["campaigns"] = [n for k in kinds for n in by_kind.get(k, [])]


def load_config() -> dict:
    with open(CONFIG_DIR / "companies.yaml", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    if AUTO_PATH.exists():
        with open(AUTO_PATH, encoding="utf-8") as f:
            extra = yaml.safe_load(f) or {}
        have = {(c["ats"], c["token"]) for c in cfg["companies"]}
        for c in extra.get("companies", []):
            if (c["ats"], c["token"]) not in have:
                cfg["companies"].append(c)
    try:
        from ..profile import load_profile
        prof_campaigns = (load_profile().get("preferences") or {}).get("campaigns")
    except Exception:
        prof_campaigns = None
    if prof_campaigns:          # a user who defined campaigns in their profile; otherwise the file's defaults apply
        apply_profile_campaigns(cfg, prof_campaigns)
    return cfg


def evaluate(p: JobPosting, ccfg: dict, now: datetime) -> tuple[str | None, str]:
    """Returns (country, reason). country is None when the job is skipped; reason explains why.
    Freshness is judged only on ATS-provided dates. No date = skipped (never trusted)."""
    matched = [c for c in p.countries if c in ccfg["countries"]]
    if not matched:
        return None, "wrong_country"
    if not p.url:
        return None, "no_url"
    if p.posted_at is None:
        return None, "no_posted_date"
    age_days = (now - p.posted_at).total_seconds() / 86400
    if age_days > ccfg["max_age_days"]:
        return None, "stale"
    if age_days < -1:
        return None, "future_date"
    return matched[0], "ok"


def _company_id(conn, name: str, ctype: str | None) -> int:
    conn.execute("INSERT OR IGNORE INTO companies(name, company_type) VALUES (?,?)", (name, ctype))
    return conn.execute("SELECT company_id FROM companies WHERE name=?", (name,)).fetchone()["company_id"]


def _exists(conn, p: JobPosting) -> bool:
    return conn.execute("SELECT 1 FROM jobs WHERE source=? AND url=?", (p.source, p.url)).fetchone() is not None


def _store(conn, p: JobPosting, campaign: str, ccfg: dict, country: str, ctype: str | None, now_iso: str) -> str:
    """Returns 'new' or 'seen'."""
    row = conn.execute("SELECT job_id FROM jobs WHERE source=? AND url=?", (p.source, p.url)).fetchone()
    if row:
        conn.execute("UPDATE jobs SET last_seen=? WHERE job_id=?", (now_iso, row["job_id"]))
        return "seen"
    visa = ccfg.get("visa", "UNCLEAR")
    conn.execute(
        """INSERT INTO jobs(job_id, company_id, company, title, location, country, url, source, campaign,
                            posted_at, discovered_at, last_seen, visa_status, visa_confidence, description, status)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'DISCOVERED')""",
        (p.job_id, _company_id(conn, p.company, ctype), p.company, p.title, p.location, country, p.url,
         p.source, campaign, p.posted_at.isoformat(), now_iso, now_iso, visa, visa, p.description),
    )
    return "new"


def _worth_enriching(title: str) -> bool:
    """Cheap title pre-check so we only download descriptions for jobs that could plausibly pass scoring."""
    from ..scoring import rules as R
    return R.title_passes(title)


def discover(campaign: str = "all") -> dict:
    cfg = load_config()
    from ..profile import load_profile
    from ..scoring import rules as _R
    _R.configure(load_profile())     # this user's roles / seniority rules drive the title pre-filter
    names = list(cfg["campaigns"]) if campaign == "all" else [campaign]
    for n in names:
        if n not in cfg["campaigns"]:
            raise SystemExit(f"Unknown campaign '{n}'. Available: {', '.join(cfg['campaigns'])}")
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    cache: dict[tuple, list[JobPosting] | None] = {}
    summary = {}
    conn = db.connect()
    try:
        for cname in names:
            ccfg = cfg["campaigns"][cname]
            run_id = conn.execute("INSERT INTO runs(campaign, started_at) VALUES (?,?)", (cname, now_iso)).lastrowid
            conn.commit()
            stats = Counter()
            for comp in cfg["companies"]:
                if cname not in comp["campaigns"]:
                    continue
                key = (comp["ats"], comp["token"])
                if key not in cache:
                    print(f"  fetching {comp['name']} ({comp['ats']}) ...", end=" ", flush=True)
                    t0 = time.time()
                    try:
                        cache[key] = FETCHERS[comp["ats"]](comp["token"], comp["name"])
                        print(f"{len(cache[key])} jobs in {time.time() - t0:.0f}s", flush=True)
                        time.sleep(0.4)
                    except (BoardNotFound, FetchError) as e:
                        cache[key] = None
                        print(f"FAILED ({e})", flush=True)
                        conn.execute("INSERT INTO events(run_id, event_type, detail, created_at) VALUES (?,?,?,?)",
                                     (run_id, "FETCH_ERROR", f"{comp['name']}: {e}", now_iso))
                        conn.commit()
                if cache[key] is None:
                    stats["board_errors"] += 1
                    continue
                for p in cache[key]:
                    stats["fetched"] += 1
                    country, reason = evaluate(p, ccfg, now)
                    if country is None:
                        stats[f"skipped_{reason}"] += 1
                        continue
                    if (not p.description and p.source == "greenhouse" and _worth_enriching(p.title)
                            and not _exists(conn, p)):
                        enrich_greenhouse(p)
                    res = _store(conn, p, cname, ccfg, country, comp.get("type"), now_iso)
                    stats[res] += 1
                conn.commit()
            conn.execute("UPDATE runs SET finished_at=?, discovered=? WHERE run_id=?",
                         (datetime.now(timezone.utc).isoformat(), stats["new"], run_id))
            conn.commit()
            summary[cname] = dict(stats)
    finally:
        conn.close()
    return summary


def _save_auto(working: list[dict]) -> None:
    existing = []
    if AUTO_PATH.exists():
        with open(AUTO_PATH, encoding="utf-8") as f:
            existing = (yaml.safe_load(f) or {}).get("companies", [])
    have = {(c["ats"], c["token"]) for c in existing}
    for c in working:
        if (c["ats"], c["token"]) not in have:
            existing.append(c)
    with open(AUTO_PATH, "w", encoding="utf-8") as f:
        yaml.safe_dump({"companies": existing}, f, sort_keys=False)
    print(f"Saved {len(existing)} boards in {AUTO_PATH}")


def probe(adopt: bool = False) -> None:
    """Try Greenhouse/Lever/Ashby for each candidate token; report which respond.
    Skips boards already configured; Ctrl+C keeps the results found so far."""
    known = {c["name"].lower() for c in load_config()["companies"]}
    cands, seen_names = [], set(known)
    for path in sorted(CONFIG_DIR.glob("companies_candidates*.yaml")):
        with open(path, encoding="utf-8") as f:
            for c in (yaml.safe_load(f) or {}).get("candidates", []):
                if c["name"].lower() not in seen_names:
                    seen_names.add(c["name"].lower())
                    cands.append(c)
    print(f"Testing {len(cands)} candidates (boards already configured are skipped)", flush=True)
    working = []
    common.DEFAULT_RETRIES = 1
    try:
        for c in cands:
            hit = None
            for ats, fn in FETCHERS.items():
                try:
                    jobs = fn(c["token"], c["name"])
                    hit = (ats, len(jobs))
                    break
                except (BoardNotFound, FetchError):
                    pass
                time.sleep(0.2)
            if hit and hit[1] > 0:
                print(f"  OK   {c['name']:<14} {hit[0]:<10} {hit[1]} jobs", flush=True)
                working.append({"name": c["name"], "ats": hit[0], "token": c["token"],
                                "type": c.get("type"), "campaigns": c["campaigns"]})
            elif hit:
                print(f"  --   {c['name']:<14} board exists on {hit[0]} but has 0 jobs (skipped)", flush=True)
            else:
                print(f"  --   {c['name']:<14} no public board for token '{c['token']}'", flush=True)
    except KeyboardInterrupt:
        print("\nInterrupted. Keeping the results found so far.")
    finally:
        common.DEFAULT_RETRIES = 3
    print(f"\n{len(working)} new boards responded.")
    if adopt and working:
        _save_auto(working)
    elif working:
        print("Re-run with --adopt to save these boards.")


def list_jobs(campaign: str | None = None, limit: int = 40) -> None:
    now = datetime.now(timezone.utc)
    q = "SELECT job_id, company, title, location, posted_at, campaign, url FROM jobs"
    args: list = []
    if campaign:
        q += " WHERE campaign=?"
        args.append(campaign)
    q += " ORDER BY posted_at DESC LIMIT ?"
    args.append(limit)
    with db.session() as conn:
        rows = conn.execute(q, args).fetchall()
    if not rows:
        print("No jobs stored yet. Run: python run.py discover")
        return
    for r in rows:
        age = (now - datetime.fromisoformat(r["posted_at"])).total_seconds() / 86400
        print(f"[{age:4.1f}d] {r['company']:<14} {r['title'][:55]:<55} | {r['location'][:30]} | {r['campaign']}")
        print(f"        id={r['job_id']}  {r['url']}")
