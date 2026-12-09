"""Weekly analytics report generator.

Reads the production SQLite database and writes a Markdown monthly summary to
``reports/YYYY-MM.md``: total videos, total views and likes, per-category
counts, status breakdown, and average narration duration per video. Runs as a
standalone CLI (``python scripts/weekly_analytics.py``) or via the weekly
GitHub Actions workflow.
"""

from __future__ import annotations

import logging
import sys
from datetime import datetime
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))

logger = logging.getLogger("weekly_analytics")


def _query_category_breakdown(conn, days: int) -> list[tuple[str, int]]:
    """Count videos per category within the lookback window.

    Args:
        conn: Active SQLite connection.
        days: Lookback window in days.

    Returns:
        List of ``(category, count)`` tuples sorted by count descending.
    """
    rows = conn.execute(
        """
        SELECT category, COUNT(*) AS count
        FROM videos
        WHERE date >= date('now', '-' || ? || ' days')
        GROUP BY category
        ORDER BY count DESC
        """,
        (days,),
    ).fetchall()
    return [(row["category"], int(row["count"])) for row in rows]


def _query_status_breakdown(conn, days: int) -> list[tuple[str, int]]:
    """Count videos per publishing status within the lookback window.

    Args:
        conn: Active SQLite connection.
        days: Lookback window in days.

    Returns:
        List of ``(status, count)`` tuples.
    """
    rows = conn.execute(
        """
        SELECT status, COUNT(*) AS count
        FROM videos
        WHERE date >= date('now', '-' || ? || ' days')
        GROUP BY status
        ORDER BY count DESC
        """,
        (days,),
    ).fetchall()
    return [(row["status"], int(row["count"])) for row in rows]


def _query_average_duration(conn, days: int) -> float:
    """Average total narration duration per video in seconds.

    Args:
        conn: Active SQLite connection.
        days: Lookback window in days.

    Returns:
        Mean duration; ``0.0`` when no beats exist yet.
    """
    row = conn.execute(
        """
        SELECT AVG(total_duration) AS avg_duration
        FROM (
            SELECT v.id, COALESCE(SUM(b.duration_s), 0) AS total_duration
            FROM videos v
            LEFT JOIN beats b ON b.video_id = v.id
            WHERE v.date >= date('now', '-' || ? || ' days')
            GROUP BY v.id
        )
        """,
        (days,),
    ).fetchone()
    if row is None or row["avg_duration"] is None:
        return 0.0
    return float(row["avg_duration"])


def _render_markdown(
    days: int,
    stats: dict,
    categories: list[tuple[str, int]],
    statuses: list[tuple[str, int]],
    avg_duration: float,
) -> str:
    """Assemble the Markdown report body.

    Args:
        days: Lookback window shown in the report header.
        stats: Aggregate totals from :func:`utils.db.get_stats`.
        categories: Per-category ``(name, count)`` rows.
        statuses: Per-status ``(name, count)`` rows.
        avg_duration: Average narration duration in seconds.

    Returns:
        Complete Markdown string.
    """
    now = datetime.now()
    lines = [
        f"# Video Factory — Analytics Report",
        "",
        f"**Period:** last {days} days  ",
        f"**Generated:** {now.strftime('%Y-%m-%d %H:%M UTC')}",
        "",
        "## Totals",
        "",
        f"- Videos produced: **{stats.get('total', 0)}**",
        f"- Total views: **{stats.get('views', 0):,}**",
        f"- Total likes: **{stats.get('likes', 0):,}**",
        f"- Average narration duration: **{avg_duration:.0f} s**",
        "",
        "## By Category",
        "",
        "| Category | Videos |",
        "|---|---:|",
    ]
    if categories:
        for name, count in categories:
            lines.append(f"| {name} | {count} |")
    else:
        lines.append("| (no data yet) | 0 |")

    lines += [
        "",
        "## By Status",
        "",
        "| Status | Videos |",
        "|---|---:|",
    ]
    if statuses:
        for name, count in statuses:
            lines.append(f"| {name} | {count} |")
    else:
        lines.append("| (no data yet) | 0 |")

    lines += [
        "",
        "_Generated automatically by ``scripts/weekly_analytics.py``._",
        "",
    ]
    return "\n".join(lines)


def generate_report(days: int = 30) -> Path:
    """Query the database and write the monthly Markdown analytics report.

    Args:
        days: Lookback window in calendar days (default 30).

    Returns:
        Path to the written ``reports/YYYY-MM.md`` file.
    """
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    reports_dir = PROJECT_ROOT / "reports"
    reports_dir.mkdir(exist_ok=True)
    output_path = reports_dir / f"{datetime.now().strftime('%Y-%m')}.md"

    stats: dict = {}
    categories: list[tuple[str, int]] = []
    statuses: list[tuple[str, int]] = []
    avg_duration = 0.0

    try:
        from utils.db import close_connection, get_connection, init_db, get_stats

        init_db("data/topics.db")
        conn = get_connection()
        stats = get_stats(days)
        categories = _query_category_breakdown(conn, days)
        statuses = _query_status_breakdown(conn, days)
        avg_duration = _query_average_duration(conn, days)
        close_connection()
    except Exception:
        logger.exception("Database analytics query failed; writing empty report")

    markdown = _render_markdown(
        days, stats, categories, statuses, avg_duration
    )
    output_path.write_text(markdown, encoding="utf-8")
    logger.info("Analytics report written: %s", output_path)
    return output_path


def main() -> int:
    """CLI entrypoint: generate the 30-day report and print its path.

    Returns:
        ``0`` when the report file exists after generation, ``1`` on error.
    """
    try:
        path = generate_report(30)
        print(f"Report: {path}")
        return 0 if path.exists() else 1
    except Exception:
        logger.exception("weekly_analytics main() failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
