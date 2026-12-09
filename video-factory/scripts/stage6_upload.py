"""Stage 6: publish the finished video via GitHub Release and Make.com webhook.

The video asset is attached to a GitHub Release using the ``GH_PAT`` token;
Make.com receives a JSON webhook that drives the external YouTube upload; the
local database status and a success notification email are updated best-effort.
Webhook, database and email failures are logged but never abort the publish
result. ``requests`` is imported lazily inside functions.
"""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_OWNER = "o4727527-hash"
_REPO = "Video-"
_API_BASE = f"https://api.github.com/repos/{_OWNER}/{_REPO}"
_UPLOAD_BASE = f"https://uploads.github.com/repos/{_OWNER}/{_REPO}/releases"
_MAX_RETRIES = 3


def _post_with_retry(url: str, headers: dict[str, str],
                     json_payload: dict[str, Any] | None = None,
                     data: bytes | None = None,
                     content_type: str = "application/json") -> Any:
    """POST a request with up to three attempts and exponential backoff.

    Args:
        url: Request URL.
        headers: Request headers (authorization, accept, etc.).
        json_payload: JSON body for API requests.
        data: Raw bytes for asset uploads.
        content_type: Value for the ``Content-Type`` header.

    Returns:
        The ``requests.Response`` object after ``raise_for_status`` passes.

    Raises:
        requests.RequestException: After the final failed attempt.
    """
    import requests

    last_error: Exception | None = None
    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            headers = dict(headers)
            headers["Content-Type"] = content_type
            response = requests.post(
                url,
                headers=headers,
                json=json_payload,
                data=data,
                timeout=30,
            )
            if response.status_code in {500, 502, 503, 504}:
                logger.warning("GitHub HTTP %d on attempt %d/3",
                               response.status_code, attempt)
                time.sleep(2 ** attempt)
                continue
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            last_error = exc
            logger.warning("POST %s attempt %d/3 failed: %s", url, attempt, exc)
            time.sleep(2 ** attempt)
    raise last_error  # type: ignore[misc]


def upload_to_release(
    video_path: Path, video_type: str, dry_run: bool
) -> dict[str, Any]:
    """Attach the MP4 to a GitHub Release and return release metadata.

    Args:
        video_path: Absolute path to the rendered MP4.
        video_type: ``long`` or ``reels`` (used in the release tag/name).
        dry_run: When True, skip all network activity.

    Returns:
        Result dict with ``status`` and either ``release_url``/``asset_url`` or
        a descriptive reason; failures are reported in the dict, not raised.
    """
    video_path = Path(video_path)
    if dry_run:
        logger.info("DRY RUN: skipping GitHub Release upload for %s", video_path)
        return {"status": "dry_run", "path": str(video_path)}

    token = os.getenv("GH_PAT", "").strip()
    if not token:
        logger.warning("GH_PAT missing; GitHub Release upload skipped")
        return {"status": "skipped_no_token", "path": str(video_path)}
    if not video_path.is_file():
        logger.error("Video file missing for upload: %s", video_path)
        return {"status": "failed", "error": "video file missing"}

    import requests

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    try:
        releases = requests.get(
            f"{_API_BASE}/releases", headers=headers, timeout=30
        )
        releases.raise_for_status()
        draft = next(
            (item for item in releases.json() if item.get("draft")), None
        )

        if draft is None:
            tag = f"video-{video_type}-{int(time.time())}"
            create_response = _post_with_retry(
                f"{_API_BASE}/releases",
                headers,
                json_payload={
                    "tag_name": tag,
                    "name": f"Video Factory {video_type} build {tag}",
                    "body": "Automated Video Factory release (rendered artifact).",
                    "draft": True,
                },
            )
            release = create_response.json()
        else:
            release = draft

        release_id = release["id"]
        asset_name = video_path.name
        upload_url = f"{_UPLOAD_BASE}/{release_id}/assets?name={asset_name}"
        asset_bytes = video_path.read_bytes()
        asset_response = _post_with_retry(
            upload_url,
            headers,
            data=asset_bytes,
            content_type="application/octet-stream",
        )
        asset = asset_response.json()

        logger.info("Release asset uploaded: %s", asset.get("browser_download_url"))
        return {
            "status": "published",
            "release_url": release.get("html_url", ""),
            "asset_url": asset.get("browser_download_url", ""),
            "tag": release.get("tag_name", ""),
            "release_id": release_id,
        }
    except Exception as exc:
        logger.exception("GitHub Release upload failed")
        return {"status": "failed", "error": str(exc), "path": str(video_path)}


def notify_make(webhook_url: str, payload: dict[str, Any]) -> bool:
    """Deliver the publish payload to the Make.com scenario webhook.

    Args:
        webhook_url: Make.com hook URL; empty string means skip.
        payload: JSON-serializable publish metadata.

    Returns:
        ``True`` on HTTP success; ``False`` on any failure (never raises).
    """
    if not webhook_url:
        logger.warning("MAKE_WEBHOOK_URL not configured; webhook skipped")
        return False

    import requests

    last_error: Exception | None = None
    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            response = requests.post(webhook_url, json=payload, timeout=30)
            response.raise_for_status()
            logger.info("Make webhook delivered (attempt %d)", attempt)
            return True
        except requests.RequestException as exc:
            last_error = exc
            logger.warning("Make webhook attempt %d/3 failed: %s", attempt, exc)
            time.sleep(2 ** attempt)

    logger.error("Make webhook permanently failed: %s", last_error)
    return False


def publish(
    video_path: Path,
    metadata: dict[str, Any],
    video_type: str,
    dry_run: bool,
) -> dict[str, Any]:
    """Orchestrate release upload, webhook, database status and email.

    Args:
        video_path: Path to the rendered MP4.
        metadata: Title, category, duration, tokens and optional video_id.
        video_type: ``long`` or ``reels``.
        dry_run: When True, network publishing steps are skipped.

    Returns:
        Aggregated result dict for the run log.
    """
    result: dict[str, Any] = {
        "video_type": video_type,
        "dry_run": dry_run,
        "video_path": str(video_path),
    }

    release = upload_to_release(Path(video_path), video_type, dry_run)
    result["release"] = release

    webhook_url = os.getenv("MAKE_WEBHOOK_URL", "").strip()
    webhook_payload = {
        "metadata": metadata,
        "release": release,
        "video_path": str(video_path),
    }
    result["webhook_ok"] = notify_make(webhook_url, webhook_payload)

    video_id = int(metadata.get("video_id", 0) or 0)
    if video_id:
        try:
            from utils.db import update_video_status

            update_video_status(video_id, "published",
                                release.get("release_url", ""))
        except Exception:
            logger.exception("Database status update failed")

    to_email = os.getenv("NOTIFY_EMAIL", "").strip()
    app_password = os.getenv("GMAIL_APP_PASSWORD", "").strip()
    if to_email and app_password and release.get("status") != "failed":
        try:
            from utils.notifications import send_success_email

            send_success_email(metadata, metadata.get("stats", {}),
                               to_email, app_password)
        except Exception:
            logger.exception("Success notification email failed")

    result["status"] = release.get("status", "done")
    logger.info("Publish result: %s", result["status"])
    return result
