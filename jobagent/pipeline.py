"""Phase 10: the unattended run, and the Windows 48-hour schedule that triggers it.

DISCOVER -> FILTER/SCORE -> TAILOR -> FILL (dry run) -> READY_TO_SUBMIT -> (stops: a human approves and submits).
This module has no import of anything that submits an application. Scheduled runs can never apply on your behalf."""
import contextlib
import subprocess
import sys
import time
from datetime import datetime, timezone

from . import db
from .config import ROOT

TASK_NAME = "KartikJobAgent"


class _Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, s):
        for st in self.streams:
            st.write(s)
        return len(s)

    def flush(self):
        for st in self.streams:
            st.flush()


def _step(name: str, fn) -> None:
    t = time.time()
    print(f"\n=== {name} ===", flush=True)
    try:
        fn()
    except KeyboardInterrupt:
        raise
    except Exception as e:  # one failing step must not stop the rest of the run
        print(f"  step failed: {type(e).__name__}: {str(e)[:200]}")
    print(f"  ({name} took {time.time() - t:.0f}s)", flush=True)


def _run(limit: int, headed: bool) -> None:
    db.init_db()

    def discover():
        from .discovery import discover as d
        for camp, s in d("all").items():
            print(f"  {camp}: " + ", ".join(f"{k}={v}" for k, v in sorted(s.items()) if k in ("fetched", "new", "seen")))

    def score():
        from .scoring import score_all
        st = score_all(None, False)
        print(f"  {st}")

    def tailor():
        from .tailor import tailor_jobs
        tailor_jobs(limit=limit)

    def fill():
        from .apply import fill_applications
        fill_applications(limit=limit, force=False, headed=headed)

    def summary():
        with db.session() as conn:
            rows = conn.execute("SELECT status, COUNT(*) n FROM applications GROUP BY status").fetchall()
        counts = {r["status"]: r["n"] for r in rows}
        ready = counts.get("READY_TO_SUBMIT", 0)
        print("  applications by status: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
        if ready < limit:
            print(f"  Only {ready} qualified application(s) ready. Nothing was padded to reach {limit}.")
        print("  NOTHING WAS SUBMITTED. Open the dashboard, review, approve and submit.")

    def report():
        from .feedback import maybe_report
        p = maybe_report()
        if p:
            print(f"  new 50-application report: {p}")

    for name, fn in (("DISCOVER", discover), ("SCORE", score), ("TAILOR", tailor), ("FILL (dry run)", fill),
                     ("SUMMARY", summary), ("REPORT", report)):
        _step(name, fn)


def run_pipeline(limit: int = 10, headed: bool = False) -> None:
    log_dir = ROOT / "data" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log = log_dir / f"run_{datetime.now().strftime('%Y%m%d_%H%M')}.log"
    out = sys.stdout
    with open(log, "w", encoding="utf-8") as f, contextlib.redirect_stdout(_Tee(out, f)):
        print(f"Pipeline run started {datetime.now():%Y-%m-%d %H:%M}")
        _run(limit, headed)
        print(f"\nLog: {log}")


def watch(every_minutes: int = 60, tailor: bool = False) -> None:
    """'Find first' mode: re-check all your job boards every N minutes and print NEW qualified jobs as they appear.
    Uses the public job-board APIs, one polite pass per interval. It never fills a form and never applies."""
    from .discovery import discover
    from .scoring import score_all
    db.init_db()
    print(f"Watching your job boards every {every_minutes} minutes. Press Ctrl+C to stop.", flush=True)
    try:
        while True:
            started = datetime.now(timezone.utc).isoformat()
            try:
                discover("all")
                score_all(None, False)
                with db.session() as conn:
                    rows = conn.execute(
                        "SELECT company, title, location, match_score, url FROM jobs "
                        "WHERE status='SHORTLISTED' AND discovered_at >= ? ORDER BY match_score DESC", (started,)).fetchall()
                print(f"\n[{datetime.now():%H:%M}] {len(rows)} NEW qualified job(s)")
                for r in rows:
                    print(f"   {r['match_score']:>3}  {r['company']} - {r['title']} ({r['location']})\n        {r['url']}")
                if tailor and rows:
                    from .tailor import tailor_jobs
                    tailor_jobs(limit=5)
            except Exception as e:   # a failed pass must not stop the watcher
                print(f"  pass failed: {type(e).__name__}: {str(e)[:150]}")
            time.sleep(max(5, every_minutes) * 60)
    except KeyboardInterrupt:
        print("\nStopped watching.")


# ---------------------------------------------------------------- Windows Task Scheduler
def bat_path():
    return ROOT / "scripts" / "run_pipeline.bat"


def write_bat() -> str:
    (ROOT / "data" / "logs").mkdir(parents=True, exist_ok=True)
    bat = bat_path()
    bat.parent.mkdir(parents=True, exist_ok=True)
    bat.write_text("@echo off\r\n"
                   f'cd /d "{ROOT}"\r\n'
                   'call ".venv\\Scripts\\activate.bat"\r\n'
                   'python run.py run >> "data\\logs\\scheduler.log" 2>&1\r\n', encoding="utf-8")
    return str(bat)


def schtasks_create_args(bat: str, start: str = "08:00") -> list[str]:
    """Every 2 days at `start`. Pure, so it is unit-tested."""
    target = f'"{bat}"' if " " in bat else bat
    return ["schtasks", "/Create", "/TN", TASK_NAME, "/TR", target, "/SC", "DAILY", "/MO", "2", "/ST", start, "/F"]


def schedule(action: str, start: str = "08:00") -> None:
    if action == "install":
        bat = write_bat()
        r = subprocess.run(schtasks_create_args(bat, start), capture_output=True, text=True)
        print((r.stdout or r.stderr).strip())
        if r.returncode == 0:
            print(f"Scheduled: every 2 days at {start}. It runs only while this PC is on and you are logged in.")
            print("It discovers, scores, tailors and dry-run fills. It NEVER submits. Check data\\logs\\ for each run.")
    elif action == "remove":
        r = subprocess.run(["schtasks", "/Delete", "/TN", TASK_NAME, "/F"], capture_output=True, text=True)
        print((r.stdout or r.stderr).strip())
    else:
        r = subprocess.run(["schtasks", "/Query", "/TN", TASK_NAME, "/FO", "LIST"], capture_output=True, text=True)
        print((r.stdout or r.stderr).strip() or "No scheduled task found.")
