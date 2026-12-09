"""Reels orchestrator: runs the pipeline for a short 9:16 vertical video.

Same six stages as ``main_long.py`` but tuned for ``reels``:

- Scene plan from :func:`stage4_scenes.plan_scenes` with target 80 s.
- Render target ``reels`` (1080x1920) via ``stage5_render.render_full_video``.
- Output artifacts: ``scenes_reels.json`` and ``video_reels.mp4``.
- Logs: ``logs/reels_YYYY-MM-DD.log``.

Heavy rendering/upload modules are imported lazily and the render and publish
stages are skipped when ``DRY_RUN=true``.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))
os.chdir(PROJECT_ROOT)

from stage1_topic import pick_topic, save_topic  # noqa: E402
from stage2_outline import pick_outline  # noqa: E402
from stage3_script import write_script  # noqa: E402
from stage4_scenes import plan_scenes  # noqa: E402

VIDEO_TYPE = "reels"
PREFIX = "reels"

logger = logging.getLogger("main_reels")


def setup_logging(date: str) -> logging.Logger:
    """Configure console plus per-day file logging for reels.

    Args:
        date: Date stamp used in ``reels_YYYY-MM-DD.log``.

    Returns:
        Logger named ``main_reels``.
    """
    Path("logs").mkdir(exist_ok=True)
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.handlers.clear()

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    root.addHandler(console)

    file_handler = logging.FileHandler(
        f"logs/{PREFIX}_{date}.log", encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)
    return logging.getLogger("main_reels")


def _notify_failure(stage: str, error: str, topic: dict) -> None:
    """Best-effort failure email; never raises into the pipeline.

    Args:
        stage: Name of the failing stage.
        error: Short error message.
        topic: Topic dictionary used for the email title.
    """
    email = os.getenv("NOTIFY_EMAIL", "")
    password = os.getenv("GMAIL_APP_PASSWORD", "")
    if not email or not password:
        logger.debug("Notification credentials absent; skipping failure email")
        return
    try:
        from utils.notifications import send_failure_email

        send_failure_email(topic, error, stage, email, password)
    except ImportError:
        logger.debug("Notifications module unavailable; skipping email")
    except Exception:
        logger.exception("Failure email attempt raised an exception")


def main() -> int:
    """Execute the reels pipeline and return an exit code.

    Returns:
        ``0`` when the pipeline completed (dry run included), ``1`` on failure.
    """
    today = datetime.now().strftime("%Y-%m-%d")
    log = setup_logging(today)

    output_dir = PROJECT_ROOT / "output" / today
    output_dir.mkdir(parents=True, exist_ok=True)

    dry_run = os.getenv("DRY_RUN", "true").strip().lower() == "true"
    run: dict[str, object] = {
        "date": today,
        "type": VIDEO_TYPE,
        "dry_run": dry_run,
        "stages": {},
        "status": "running",
        "started_at": datetime.utcnow().isoformat() + "Z",
    }

    video_id = 0
    topic: dict = {}
    consecutive_failures = 0
    exit_code = 0

    try:
        try:
            from utils.db import (
                close_connection,
                init_db,
                insert_video,
                log_run,
                update_video_status,
            )

            init_db("data/topics.db")
        except Exception:
            log.exception("Database initialization failed; continuing without DB")
            log_run = None  # type: ignore[assignment]
            insert_video = None  # type: ignore[assignment]
            update_video_status = None  # type: ignore[assignment]
            close_connection = None  # type: ignore[assignment]

        def record_stage(
            name: str,
            status: str,
            duration_s: float,
            error: str = "",
        ) -> None:
            """Persist a stage result in the run dict and the database.

            Args:
                name: Stage key.
                status: ``success``, ``failed`` or ``skipped``.
                duration_s: Stage wall-clock duration.
                error: Error message when failed.
            """
            run["stages"][name] = {  # type: ignore[index]
                "status": status,
                "duration_s": round(duration_s, 2),
                "error": error[:500],
            }
            if log_run is not None:
                try:
                    log_run(video_id, name, status, duration_s, error=error)
                except Exception:
                    log.exception("log_run failed for %s", name)

        # Stage 1: topic selection
        t0 = time.time()
        try:
            log.info("Stage 1: picking topic for reels...")
            topic = pick_topic()
            (output_dir / "topic_reels.json").write_text(
                json.dumps(topic, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            save_topic(topic)
            if insert_video is not None:
                video_id = insert_video(
                    today, topic["title"], topic["category"], ""
                )
            record_stage("stage1_topic", "success", time.time() - t0)
            consecutive_failures = 0
        except Exception as exc:
            log.exception("Stage 1 failed")
            record_stage("stage1_topic", "failed", time.time() - t0, str(exc))
            consecutive_failures += 1
            raise

        # Stage 2: outline (reels target 80 s)
        t0 = time.time()
        try:
            log.info("Stage 2: generating reels outline...")
            outline = pick_outline(topic, video_id=video_id, video_type="reels")
            (output_dir / "outline_reels.json").write_text(
                json.dumps(outline, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            record_stage("stage2_outline", "success", time.time() - t0)
            consecutive_failures = 0
        except Exception as exc:
            log.exception("Stage 2 failed")
            record_stage("stage2_outline", "failed", time.time() - t0, str(exc))
            consecutive_failures += 1
            raise

        # Stage 3: script
        t0 = time.time()
        try:
            log.info("Stage 3: writing reels script...")
            script = write_script(
                topic, outline, video_id=video_id, video_type="reels"
            )
            (output_dir / "script_reels.json").write_text(
                json.dumps(script, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            record_stage("stage3_script", "success", time.time() - t0)
            consecutive_failures = 0
        except Exception as exc:
            log.exception("Stage 3 failed")
            record_stage("stage3_script", "failed", time.time() - t0, str(exc))
            consecutive_failures += 1
            raise

        # Stage 4: scene plan (reels target 80 s)
        t0 = time.time()
        try:
            log.info("Stage 4: planning reels scenes...")
            scenes = plan_scenes(script, "reels")
            (output_dir / "scenes_reels.json").write_text(
                json.dumps(scenes, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            record_stage("stage4_scenes", "success", time.time() - t0)
            consecutive_failures = 0
        except Exception as exc:
            log.exception("Stage 4 failed")
            record_stage("stage4_scenes", "failed", time.time() - t0, str(exc))
            consecutive_failures += 1
            raise

        # Stage 5: render (skipped in dry run)
        t0 = time.time()
        if dry_run:
            log.info("Stage 5 skipped (DRY_RUN=true)")
            record_stage("stage5_render", "skipped", time.time() - t0)
        else:
            try:
                from stage5_render import render_full_video

                video_path = render_full_video(
                    scenes, script, topic, "reels", output_dir
                )
                run["video_path"] = str(video_path)  # type: ignore[assignment]
                record_stage("stage5_render", "success", time.time() - t0)
                consecutive_failures = 0
            except Exception as exc:
                log.exception("Stage 5 failed; continuing to summary")
                record_stage("stage5_render", "failed", time.time() - t0, str(exc))
                consecutive_failures += 1

        # Stage 6: publish (skipped in dry run)
        t0 = time.time()
        video_path = (
            Path(run.get("video_path", "")) if run.get("video_path") else None
        )
        if dry_run:
            log.info("Stage 6 skipped (DRY_RUN=true)")
            record_stage("stage6_upload", "skipped", time.time() - t0)
        elif video_path is None:
            log.warning("Stage 6 skipped: no rendered video path")
            record_stage("stage6_upload", "skipped", time.time() - t0, "no video")
        else:
            try:
                metadata = {
                    "title": topic.get("title", ""),
                    "category": topic.get("category", ""),
                    "description": topic.get("angle", ""),
                    "tags": [topic.get("category", "history"), "shorts"],
                }
                try:
                    from stage6_upload import publish

                    result = publish(video_path, metadata, "reels", dry_run=False)
                except ImportError:
                    from stage6_upload import notify_make, upload_to_release

                    result = upload_to_release(video_path, "reels", dry_run=False)
                    webhook = os.getenv("MAKE_WEBHOOK_URL", "")
                    if webhook:
                        notify_make(webhook, {"metadata": metadata, "result": result})
                run["publish_result"] = result  # type: ignore[assignment]
                record_stage("stage6_upload", "success", time.time() - t0)
                consecutive_failures = 0
                if update_video_status is not None:
                    update_video_status(video_id, "published")
            except Exception as exc:
                log.exception("Stage 6 failed; webhook/email continue independently")
                record_stage("stage6_upload", "failed", time.time() - t0, str(exc))
                consecutive_failures += 1

        if consecutive_failures >= 3:
            log.error("Three consecutive stage failures; stopping pipeline")
            _notify_failure("pipeline", "3 consecutive stage failures", topic)
            run["status"] = "failed"
            exit_code = 1
        else:
            run["status"] = "success" if exit_code == 0 else "failed"

    except Exception as exc:
        log.exception("Reels pipeline failed")
        run["status"] = "failed"
        run["error"] = str(exc)
        exit_code = 1
        if update_video_status is not None and video_id:
            try:
                update_video_status(video_id, "failed")
            except Exception:
                log.exception("Failed to mark video as failed in DB")
        _notify_failure("pipeline", str(exc), topic)

    finally:
        run["finished_at"] = datetime.utcnow().isoformat() + "Z"
        (output_dir / "run_reels.json").write_text(
            json.dumps(run, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        try:
            if close_connection is not None:
                close_connection()
        except Exception:
            log.exception("Database close failed")
        log.info(
            "Reels run finished: status=%s, exit_code=%d",
            run["status"],
            exit_code,
        )

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
