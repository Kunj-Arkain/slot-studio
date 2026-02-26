"""
ARKAINBRAIN — Web-Based Human-in-the-Loop System

When a pipeline hits a checkpoint, it:
1. Creates a review record in SQLite
2. Blocks the pipeline thread on a threading.Event
3. The web UI shows the review page with content + approve/reject/feedback
4. When the user responds, the Event is set and the pipeline resumes

Usage (in pipeline code):
    from tools.web_hitl import web_hitl_checkpoint
    approved, feedback = web_hitl_checkpoint(
        job_id="abc123",
        stage="post_research",
        title="Market Research Complete",
        summary="Research found 15 competitors...",
        files=["01_research/market_sweep.json"],
        auto=False,
    )
"""

import sqlite3
import threading
import time
import os
from pathlib import Path

DB_PATH = os.getenv("DB_PATH", "arkainbrain.db")

# In-memory event store: review_id → threading.Event
_review_events = {}
# In-memory result store: review_id → {"approved": bool, "feedback": str}
_review_results = {}


def _get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_reviews_table():
    """Create the reviews table if it doesn't exist."""
    db = _get_db()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS reviews (
            id TEXT PRIMARY KEY,
            job_id TEXT NOT NULL,
            stage TEXT NOT NULL,
            title TEXT NOT NULL,
            summary TEXT,
            files TEXT,
            status TEXT DEFAULT 'pending',
            approved INTEGER,
            feedback TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            resolved_at TEXT,
            FOREIGN KEY (job_id) REFERENCES jobs(id)
        );
        CREATE INDEX IF NOT EXISTS idx_reviews_job ON reviews(job_id);
        CREATE INDEX IF NOT EXISTS idx_reviews_status ON reviews(status);
    """)
    db.close()


# Initialize on import
init_reviews_table()


def web_hitl_checkpoint(
    job_id: str,
    stage: str,
    title: str,
    summary: str,
    files: list[str] = None,
    auto: bool = False,
    timeout: int = 3600,  # 1 hour max wait
) -> tuple[bool, str]:
    """
    Block the pipeline and wait for user review via the web UI.

    Args:
        job_id: The pipeline job ID
        stage: Checkpoint name (e.g. "post_research", "post_design_math", "post_art_review")
        title: Human-readable title shown in the review UI
        summary: Description of what to review
        files: List of relative file paths the user should look at
        auto: If True, auto-approve without blocking
        timeout: Max seconds to wait for review (default 1 hour)

    Returns:
        (approved: bool, feedback: str)
    """
    if auto:
        return True, ""

    import uuid
    import json

    review_id = f"rev_{uuid.uuid4().hex[:8]}"

    # Create the review record
    db = _get_db()
    db.execute(
        "INSERT INTO reviews (id, job_id, stage, title, summary, files, status) VALUES (?,?,?,?,?,?,?)",
        (review_id, job_id, stage, title, summary, json.dumps(files or []), "pending")
    )
    db.commit()
    db.close()

    # Update the job's current_stage to indicate it's waiting for review
    db = _get_db()
    db.execute(
        "UPDATE jobs SET current_stage=? WHERE id=?",
        (f"⏸ Waiting for review: {title}", job_id)
    )
    db.commit()
    db.close()

    # Create an event for this review
    event = threading.Event()
    _review_events[review_id] = event

    print(f"[HITL] Pipeline paused at '{stage}' — waiting for review: {review_id}")

    # Block until the user responds or timeout
    event.wait(timeout=timeout)

    # Get the result
    result = _review_results.pop(review_id, {"approved": True, "feedback": "Auto-approved (timeout)"})
    _review_events.pop(review_id, None)

    approved = result.get("approved", True)
    feedback = result.get("feedback", "")

    print(f"[HITL] Review {review_id}: {'APPROVED' if approved else 'REJECTED'} — {feedback}")

    return approved, feedback


def submit_review(review_id: str, approved: bool, feedback: str = ""):
    """Called by the web UI when the user submits a review."""
    # Update the database
    db = _get_db()
    db.execute(
        "UPDATE reviews SET status=?, approved=?, feedback=?, resolved_at=datetime('now') WHERE id=?",
        ("approved" if approved else "rejected", 1 if approved else 0, feedback, review_id)
    )
    db.commit()
    db.close()

    # Store the result and signal the event
    _review_results[review_id] = {"approved": approved, "feedback": feedback}

    event = _review_events.get(review_id)
    if event:
        event.set()


def get_pending_reviews(job_id: str = None) -> list[dict]:
    """Get all pending reviews, optionally filtered by job_id."""
    db = _get_db()
    if job_id:
        rows = db.execute(
            "SELECT r.*, j.title as job_title, j.output_dir FROM reviews r "
            "JOIN jobs j ON r.job_id = j.id WHERE r.status='pending' AND r.job_id=? "
            "ORDER BY r.created_at DESC", (job_id,)
        ).fetchall()
    else:
        rows = db.execute(
            "SELECT r.*, j.title as job_title, j.output_dir FROM reviews r "
            "JOIN jobs j ON r.job_id = j.id WHERE r.status='pending' "
            "ORDER BY r.created_at DESC"
        ).fetchall()
    db.close()
    return [dict(r) for r in rows]


def get_review(review_id: str) -> dict:
    """Get a single review by ID."""
    db = _get_db()
    row = db.execute(
        "SELECT r.*, j.title as job_title, j.output_dir FROM reviews r "
        "JOIN jobs j ON r.job_id = j.id WHERE r.id=?", (review_id,)
    ).fetchone()
    db.close()
    return dict(row) if row else None
