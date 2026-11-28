import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .config import settings

SCHEMA_PATH = Path(__file__).parent / "schema.sql"


def connect(path: Path | None = None) -> sqlite3.Connection:
    p = Path(path or settings.db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def session(path: Path | None = None):
    conn = connect(path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_column(conn, table: str, col: str, ddl: str) -> None:
    cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
    if col not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def init_db(path: Path | None = None) -> None:
    with session(path) as conn:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        _ensure_column(conn, "application_answers", "needs_review", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "applications", "fill_report", "TEXT")
        _ensure_column(conn, "applications", "form_url", "TEXT")
