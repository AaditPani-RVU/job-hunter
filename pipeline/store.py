"""
Seen-jobs store — prevents re-sending the same listing across daily runs.
Uses SQLite so it survives restarts.
"""
import sqlite3
import os
from datetime import datetime, date

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "seen_jobs.db")


def _conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.execute("""
        CREATE TABLE IF NOT EXISTS seen_jobs (
            id           TEXT PRIMARY KEY,
            title        TEXT,
            company      TEXT,
            score        REAL,
            source       TEXT,
            apply_url    TEXT,
            first_seen   TEXT,
            digest_sent  INTEGER DEFAULT 0,
            cover_letter TEXT,
            applied      INTEGER DEFAULT 0,
            applied_at   TEXT
        )
    """)
    # Migrate older DBs missing the new columns
    for col, typedef in [
        ("cover_letter", "TEXT"),
        ("applied",      "INTEGER DEFAULT 0"),
        ("applied_at",   "TEXT"),
    ]:
        try:
            c.execute(f"ALTER TABLE seen_jobs ADD COLUMN {col} {typedef}")
        except sqlite3.OperationalError:
            pass
    c.commit()
    return c


def get_seen_ids() -> set:
    c = _conn()
    rows = c.execute("SELECT id FROM seen_jobs").fetchall()
    c.close()
    return {r[0] for r in rows}


def mark_seen(job: dict, digest_sent: bool = False, cover_letter: str = ""):
    c = _conn()
    c.execute(
        """INSERT INTO seen_jobs
           (id, title, company, score, source, apply_url, first_seen, digest_sent, cover_letter)
           VALUES (?,?,?,?,?,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET
             digest_sent  = MAX(digest_sent, excluded.digest_sent),
             cover_letter = CASE
               WHEN excluded.cover_letter IS NOT NULL AND excluded.cover_letter != ''
               THEN excluded.cover_letter
               ELSE cover_letter
             END""",
        (
            job["id"], job.get("title"), job.get("company"),
            job.get("score", 0), job.get("board", ""),
            job.get("apply_url", ""), datetime.now().isoformat(),
            1 if digest_sent else 0,
            cover_letter or "",
        )
    )
    c.commit()
    c.close()


def mark_applied(job_id: str):
    c = _conn()
    c.execute(
        "UPDATE seen_jobs SET applied = 1, applied_at = ? WHERE id = ?",
        (datetime.now().isoformat(), job_id),
    )
    c.commit()
    c.close()


def get_all_jobs(filter: str = "all") -> list:
    c = _conn()
    today = date.today().isoformat()
    cols = ["id", "title", "company", "score", "source", "apply_url",
            "first_seen", "digest_sent", "cover_letter", "applied", "applied_at"]

    if filter == "today":
        rows = c.execute(
            "SELECT * FROM seen_jobs WHERE first_seen LIKE ? ORDER BY score DESC",
            (f"{today}%",)
        ).fetchall()
    elif filter == "applied":
        rows = c.execute(
            "SELECT * FROM seen_jobs WHERE applied = 1 ORDER BY applied_at DESC"
        ).fetchall()
    elif filter == "pending":
        rows = c.execute(
            "SELECT * FROM seen_jobs WHERE applied = 0 AND digest_sent = 1 ORDER BY score DESC"
        ).fetchall()
    else:
        rows = c.execute(
            "SELECT * FROM seen_jobs WHERE digest_sent = 1 ORDER BY score DESC"
        ).fetchall()

    c.close()
    return [dict(zip(cols, r)) for r in rows]


def company_sent_today(company: str) -> bool:
    c = _conn()
    today = date.today().isoformat()
    row = c.execute(
        "SELECT 1 FROM seen_jobs WHERE company = ? AND first_seen LIKE ? AND digest_sent = 1",
        (company, f"{today}%")
    ).fetchone()
    c.close()
    return row is not None


def today_summary() -> dict:
    c = _conn()
    today = date.today().isoformat()
    rows = c.execute(
        "SELECT title, company, score, source FROM seen_jobs WHERE first_seen LIKE ?",
        (f"{today}%",)
    ).fetchall()
    c.close()
    return {
        "date":  today,
        "count": len(rows),
        "jobs":  [{"title": r[0], "company": r[1], "score": r[2], "source": r[3]} for r in rows],
    }
