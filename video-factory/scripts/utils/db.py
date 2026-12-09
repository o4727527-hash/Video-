"""SQLite database wrapper tracking videos, narration beats, and pipeline runs.

The database holds three tables:

- ``videos``: one row per produced video (title, category, status, stats).
- ``beats``: narration beats belonging to a video (name, voiceover, duration).
- ``runs``: per-stage execution records (status, duration, token usage, errors).

A single module-level connection singleton is created by :func:`init_db` and
reused by every helper; :func:`close_connection` releases it on shutdown.
"""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

_conn: Optional[sqlite3.Connection] = None


_SCHEMA = """
CREATE TABLE IF NOT EXISTS videos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    style TEXT,
    youtube_id TEXT,
    youtube_url TEXT,
    views INTEGER DEFAULT 0,
    likes INTEGER DEFAULT 0,
    status TEXT DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS beats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id INTEGER NOT NULL,
    beat_order INTEGER NOT NULL,
    name TEXT,
    voiceover TEXT,
    duration_s REAL,
    music_mood TEXT,
    FOREIGN KEY (video_id) REFERENCES videos(id)
);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id INTEGER,
    stage TEXT NOT NULL,
    status TEXT NOT NULL,
    duration_s REAL,
    tokens_used INTEGER DEFAULT 0,
    error TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (video_id) REFERENCES videos(id)
);
CREATE INDEX IF NOT EXISTS idx_videos_date ON videos(date);
CREATE INDEX IF NOT EXISTS idx_runs_video ON runs(video_id);
"""


def init_db(db_path: str = "data/topics.db") -> sqlite3.Connection:
    """Initialize the database schema and enable WAL mode when available.

    Args:
        db_path: Relative or absolute path to the SQLite file. Parent
            directories are created automatically.

    Returns:
        The open SQLite connection (also stored as the module singleton).
    """
    global _conn
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    _conn = sqlite3.connect(db_path, check_same_thread=False)
    _conn.row_factory = sqlite3.Row

    try:
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA foreign_keys=ON")
    except sqlite3.DatabaseError as exc:
        logger.warning("Could not apply SQLite pragmas: %s", exc)

    try:
        _conn.executescript(_SCHEMA)
        _conn.commit()
    except sqlite3.DatabaseError:
        logger.exception("Failed to initialize database schema: %s", db_path)
        raise

    logger.info("Database initialized: %s", db_path)
    return _conn


def get_connection() -> sqlite3.Connection:
    """Return the active database connection.

    Returns:
        The open singleton connection.

    Raises:
        RuntimeError: If :func:`init_db` has not been called yet.
    """
    if _conn is None:
        raise RuntimeError("Database not initialized. Call init_db() first.")
    return _conn


def insert_video(
    date: str, title: str, category: str, style: str = ""
) -> int:
    """Insert a new video record and return its row id.

    Args:
        date: ISO date string (``YYYY-MM-DD``) of the production run.
        title: Video title.
        category: One of ``history``, ``crime``, ``world_events``,
            ``mysteries``.
        style: Narrative style selected in stage 2 (e.g. ``netflix``).

    Returns:
        Integer ``id`` of the inserted row.
    """
    conn = get_connection()
    cursor = conn.execute(
        "INSERT INTO videos (date, title, category, style) "
        "VALUES (?, ?, ?, ?)",
        (date, title, category, style),
    )
    conn.commit()
    return int(cursor.lastrowid or 0)


def insert_beats(video_id: int, beats: list[dict]) -> None:
    """Insert all narration beats for a video.

    Args:
        video_id: Parent video row id.
        beats: List of beat dictionaries; recognized keys are ``name``,
            ``voiceover``, ``estimated_duration_s`` (or ``duration_s``) and
            ``music_mood``.
    """
    conn = get_connection()
    for order, beat in enumerate(beats):
        duration = beat.get("estimated_duration_s", beat.get("duration_s", 0))
        conn.execute(
            """
            INSERT INTO beats (video_id, beat_order, name, voiceover,
                               duration_s, music_mood)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                video_id,
                order,
                beat.get("name", ""),
                beat.get("voiceover", ""),
                duration,
                beat.get("music_mood", ""),
            ),
        )
    conn.commit()
    logger.info("Inserted %d beats for video_id=%d", len(beats), video_id)


def update_video_status(
    video_id: int, status: str, youtube_url: str = ""
) -> None:
    """Update a video's publishing status and YouTube URL.

    Args:
        video_id: Parent video row id.
        status: New status (e.g. ``pending``, ``rendering``, ``published``,
            ``failed``).
        youtube_url: Public watch URL once the video is uploaded (optional).
    """
    conn = get_connection()
    conn.execute(
        "UPDATE videos SET status = ?, youtube_url = ? WHERE id = ?",
        (status, youtube_url, video_id),
    )
    conn.commit()


def log_run(
    video_id: int,
    stage: str,
    status: str,
    duration_s: float = 0.0,
    tokens_used: int = 0,
    error: str = "",
) -> None:
    """Record one pipeline-stage execution row.

    Args:
        video_id: Parent video row id (``0`` when no video exists yet).
        stage: Stage name (e.g. ``stage1_topic``).
        status: ``success``, ``failed``, or ``skipped``.
        duration_s: Wall-clock duration of the stage in seconds.
        tokens_used: Approximate LLM tokens consumed by the stage.
        error: Short error message when ``status`` is ``failed``.
    """
    conn = get_connection()
    conn.execute(
        """
        INSERT INTO runs (video_id, stage, status, duration_s, tokens_used, error)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (video_id, stage, status, duration_s, tokens_used, error[:500]),
    )
    conn.commit()


def get_video_by_date(date: str) -> Optional[dict]:
    """Fetch the most recent video produced on a given date.

    Args:
        date: ISO date string (``YYYY-MM-DD``).

    Returns:
        Row as a dictionary, or ``None`` when no video matches.
    """
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM videos WHERE date = ? ORDER BY id DESC LIMIT 1",
        (date,),
    ).fetchone()
    return dict(row) if row is not None else None


def get_stats(days: int = 30) -> dict:
    """Aggregate production statistics over the last ``days`` days.

    Args:
        days: Lookback window in calendar days.

    Returns:
        Dictionary with ``total`` videos, ``views`` and ``likes`` sums.
    """
    conn = get_connection()
    row = conn.execute(
        """
        SELECT COUNT(*) AS total,
               COALESCE(SUM(views), 0) AS views,
               COALESCE(SUM(likes), 0) AS likes
        FROM videos
        WHERE date >= date('now', '-' || ? || ' days')
        """,
        (days,),
    ).fetchone()
    return dict(row) if row is not None else {}


def close_connection() -> None:
    """Close the singleton database connection if open."""
    global _conn
    if _conn is not None:
        _conn.close()
        _conn = None
        logger.info("Database connection closed")
