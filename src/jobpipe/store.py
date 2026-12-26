"""SQLite storage: jobs, applications, and the event log that drives the dashboard."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime
from pathlib import Path

from .sources import Job

STATUSES = (
    "queued",
    "approved",
    "applied",
    "submit_failed",
    "acknowledged",
    "replied",
    "interview",
    "offer",
    "rejected",
    "skipped",
    "no_response",
)
# Higher number = further along. Inbox evidence only moves an application forward.
RANK = {
    "queued": 0,
    "approved": 1,
    "applied": 2,
    "submit_failed": 1,
    "acknowledged": 3,
    "replied": 4,
    "interview": 5,
    "offer": 6,
    "rejected": 6,
    "skipped": -1,
    "no_response": 2,
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY, company TEXT, title TEXT, location TEXT, url TEXT,
    description TEXT, source TEXT, first_seen TEXT, score REAL, excluded INTEGER DEFAULT 0,
    matched TEXT DEFAULT '', missing TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS applications (
    job_id TEXT PRIMARY KEY REFERENCES jobs(id), status TEXT NOT NULL,
    draft TEXT DEFAULT '', applied_on TEXT, updated TEXT, notes TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY, value TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT REFERENCES jobs(id),
    occurred TEXT, kind TEXT, detail TEXT
);
"""


def _today() -> str:
    return date.today().isoformat()


class Store:
    def __init__(self, path: str | Path) -> None:
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        self.conn.commit()
        self.conn.close()

    def job_exists(self, job_id: str) -> bool:
        return self.conn.execute("SELECT 1 FROM jobs WHERE id=?", (job_id,)).fetchone() is not None

    def add_job(
        self,
        job: Job,
        score: float,
        excluded: bool,
        matched: list[str],
        missing: list[str],
    ) -> None:
        self.conn.execute(
            "INSERT INTO jobs (id, company, title, location, url, description, source, first_seen, "
            "score, excluded, matched, missing) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                job.id,
                job.company,
                job.title,
                job.location,
                job.url,
                job.description,
                job.source,
                _today(),
                score,
                int(excluded),
                ", ".join(matched),
                ", ".join(missing),
            ),
        )

    def queue_application(self, job_id: str, draft: str) -> None:
        self.conn.execute(
            "INSERT INTO applications (job_id, status, draft, updated) VALUES (?,?,?,?)",
            (job_id, "queued", draft, _today()),
        )

    def set_status(self, job_id: str, status: str, detail: str = "") -> None:
        if status not in STATUSES:
            raise ValueError(f"unknown status {status!r}")
        now = _today()
        if status == "applied":
            self.conn.execute(
                "UPDATE applications SET status=?, applied_on=?, updated=? WHERE job_id=?",
                (status, now, now, job_id),
            )
        else:
            self.conn.execute(
                "UPDATE applications SET status=?, updated=? WHERE job_id=?",
                (status, now, job_id),
            )
        self.log_event(job_id, status, detail)
        self.conn.commit()

    def advance_status(self, job_id: str, status: str, detail: str) -> bool:
        """Move forward only: a rejection after an interview is kept, a new 'replied' does not undo it."""
        current = self.conn.execute(
            "SELECT status FROM applications WHERE job_id=?", (job_id,)
        ).fetchone()
        if current is None or RANK[status] <= RANK.get(current["status"], 0):
            self.log_event(job_id, f"note:{status}", detail)
            self.conn.commit()
            return False
        self.set_status(job_id, status, detail)
        return True

    def log_event(self, job_id: str, kind: str, detail: str) -> None:
        self.conn.execute(
            "INSERT INTO events (job_id, occurred, kind, detail) VALUES (?,?,?,?)",
            (job_id, datetime.now().isoformat(timespec="seconds"), kind, detail),
        )

    def queued(self) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT j.*, a.draft, a.status FROM applications a JOIN jobs j ON j.id=a.job_id "
            "WHERE a.status='queued' ORDER BY j.score DESC"
        ).fetchall()

    def applications(self) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT j.*, a.status, a.draft, a.applied_on, a.updated FROM applications a "
            "JOIN jobs j ON j.id=a.job_id ORDER BY a.updated DESC"
        ).fetchall()

    def events_for(self, job_id: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT occurred, kind, detail FROM events WHERE job_id=? ORDER BY id",
            (job_id,),
        ).fetchall()

    def get_job(self, job_id: str) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT j.*, a.status, a.draft FROM jobs j LEFT JOIN applications a ON a.job_id=j.id "
            "WHERE j.id=?",
            (job_id,),
        ).fetchone()

    def update_draft(self, job_id: str, draft: str) -> None:
        """Save an edited draft. Editing an approved draft sends it back to the queue for review."""
        self.conn.execute(
            "UPDATE applications SET draft=?, status='queued', updated=? WHERE job_id=?",
            (draft, _today(), job_id),
        )
        self.log_event(job_id, "draft-edited", "draft changed; needs approval again")
        self.conn.commit()

    def count_auto_today(self) -> int:
        today = date.today().isoformat()
        row = self.conn.execute(
            "SELECT COUNT(*) AS n FROM events WHERE kind='auto-submitted' AND occurred LIKE ?",
            (f"{today}%",),
        ).fetchone()
        return int(row["n"])

    def get_setting(self, key: str, default: str = "") -> str:
        row = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        self.conn.commit()
