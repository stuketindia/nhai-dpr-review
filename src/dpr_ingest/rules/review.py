"""Officer decisions on findings. Keyed by fingerprint (stable across runs); every decision is kept in history.

Carry-over: a re-run that produces the same finding on the same evidence keeps the decision. If the evidence
changed (the consultant revised a value), the finding is reopened with a note, so nothing is waved through."""
from __future__ import annotations

from .appdb import AppDB, now

STATUSES = ("open", "accepted", "rejected", "edited")
REOPEN_NOTE = "evidence changed since review"


def decide(app: AppDB, project_id: int, fingerprint: str, status: str, officer: str, evidence_hash: str,
           note: str = "", edited_title: str | None = None, edited_message: str | None = None,
           edited_severity: str | None = None) -> None:
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    if not str(officer or "").strip():
        raise ValueError("an officer name is required")
    if status == "edited" and not ((edited_title or "").strip() or (edited_message or "").strip()):
        raise ValueError("an edited finding needs an edited title or message")
    row = (fingerprint, project_id, status, officer.strip(), note or "", edited_title, edited_message,
           edited_severity, evidence_hash, now())
    with app.lock:
        app.db.execute("INSERT OR REPLACE INTO reviews(fingerprint,project_id,status,officer,note,edited_title,"
                       "edited_message,edited_severity,evidence_hash,decided_at) VALUES(?,?,?,?,?,?,?,?,?,?)", row)
        app.db.execute("INSERT INTO review_history(fingerprint,project_id,status,officer,note,edited_title,"
                       "edited_message,edited_severity,evidence_hash,decided_at) VALUES(?,?,?,?,?,?,?,?,?,?)", row)


def review_for(app: AppDB, project_id: int, fingerprint: str) -> dict | None:
    rows = app.q("SELECT * FROM reviews WHERE fingerprint=? AND project_id=?", (fingerprint, project_id))
    return rows[0] if rows else None


def history(app: AppDB, project_id: int, fingerprint: str) -> list[dict]:
    return app.q("SELECT * FROM review_history WHERE fingerprint=? AND project_id=? ORDER BY id DESC",
                 (fingerprint, project_id))


def carry_over(app: AppDB, run_id: int) -> None:
    """Reopen reviewed findings whose evidence changed; keep the rest."""
    rows = app.q("SELECT f.fingerprint, f.project_id, f.evidence_hash, r.status, r.evidence_hash AS reviewed_hash "
                 "FROM findings f JOIN reviews r ON r.fingerprint=f.fingerprint AND r.project_id=f.project_id "
                 "WHERE f.run_id=?", (run_id,))
    for r in rows:
        if r["status"] != "open" and r["evidence_hash"] != r["reviewed_hash"]:
            decide(app, r["project_id"], r["fingerprint"], "open", officer="system", note=REOPEN_NOTE,
                   evidence_hash=r["evidence_hash"])
