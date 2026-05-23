import sqlite3
import hashlib
import os
from datetime import datetime, date

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "jobs.db")


def get_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS applications (
            id          TEXT PRIMARY KEY,
            title       TEXT NOT NULL,
            company     TEXT NOT NULL,
            board       TEXT NOT NULL,
            url         TEXT,
            score       REAL,
            stipend     TEXT,
            location    TEXT,
            applied_at  TEXT NOT NULL,
            status      TEXT DEFAULT 'applied',
            cover_snip  TEXT,
            dry_run     INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()


def make_job_id(job: dict) -> str:
    key = f"{job.get('company', '')}-{job.get('title', '')}-{job.get('board', '')}".lower()
    return hashlib.md5(key.encode()).hexdigest()


class ApplicationTracker:
    def __init__(self):
        init_db()

    def is_applied(self, job_id: str) -> bool:
        # Only real (live) applications count — dry-run records don't block resubmission
        conn = get_db()
        row = conn.execute(
            "SELECT 1 FROM applications WHERE id = ? AND dry_run = 0", (job_id,)
        ).fetchone()
        conn.close()
        return row is not None

    def mark_applied(self, job: dict, cover_letter: str = "", dry_run: bool = False):
        job_id = job.get("id") or make_job_id(job)
        conn = get_db()
        conn.execute(
            """INSERT OR IGNORE INTO applications
               (id, title, company, board, url, score, stipend, location, applied_at, status, cover_snip, dry_run)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                job_id,
                job.get("title", ""),
                job.get("company", ""),
                job.get("board", ""),
                job.get("apply_url", ""),
                job.get("score", 0),
                job.get("stipend", ""),
                job.get("location", ""),
                datetime.now().isoformat(),
                "dry_run" if dry_run else "applied",
                cover_letter[:200],
                1 if dry_run else 0,
            ),
        )
        conn.commit()
        conn.close()

    def get_today_summary(self) -> dict:
        conn = get_db()
        today = date.today().isoformat()
        rows = conn.execute(
            "SELECT * FROM applications WHERE applied_at LIKE ?", (f"{today}%",)
        ).fetchall()
        conn.close()

        jobs = [dict(r) for r in rows]
        real = [j for j in jobs if not j["dry_run"]]
        dry = [j for j in jobs if j["dry_run"]]

        return {
            "date": today,
            "total": len(jobs),
            "applied_live": len(real),
            "applied_dry_run": len(dry),
            "jobs": [
                {"title": j["title"], "company": j["company"], "board": j["board"], "score": j["score"]}
                for j in jobs
            ],
        }

    def get_all_ids(self) -> set:
        conn = get_db()
        rows = conn.execute("SELECT id FROM applications").fetchall()
        conn.close()
        return {r["id"] for r in rows}
