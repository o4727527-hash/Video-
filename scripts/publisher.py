"""Publishing layer: GitHub Release asset hosting + Zapier webhook dispatch.

Defense in depth on every external call:
- timeout 30s
- 3 retries
- fallback value on total failure (empty dict / False)
- logging.warning before fallback; failures never crash the pipeline

Payload schema (delivered to Zapier -> YouTube):
{
  "video_url", "title", "description", "tags",
  "thumbnail_url", "video_type": "long"|"reels",
  "scheduled_time": "ISO-8601 America/New_York 18:00"
}
"""
from __future__ import annotations

import datetime
import logging
from zoneinfo import ZoneInfo

import requests

log = logging.getLogger("vynix.publisher")

REPO_FULL = "o4727527-hash/Video-"
RETRIES = 3
TIMEOUT = 30


def next_18_et() -> str:
    """Next 18:00 in America/New_York as ISO-8601 with offset."""
    tz = ZoneInfo("America/New_York")
    now = datetime.datetime.now(tz)
    candidate = now.replace(hour=18, minute=0, second=0, microsecond=0)
    if candidate <= now:
        candidate += datetime.timedelta(days=1)
    return candidate.isoformat()


def build_payload(video_url: str, title: str, description: str, tags: list,
                  thumbnail_url: str, video_type: str) -> dict:
    return {
        "video_url": video_url,
        "title": title,
        "description": description,
        "tags": tags[:8] if isinstance(tags, list) else [],
        "thumbnail_url": thumbnail_url,
        "video_type": video_type,
        "scheduled_time": next_18_et(),
    }


def create_release(token: str, tag: str, video_path: str, name: str) -> dict:
    """Upload video.mp4 as a GitHub Release asset. Returns asset URL or {}."""
    if not token:
        log.warning("GH_PAT missing; skipping GitHub release upload")
        return {}
    releases_url = f"https://api.github.com/repos/{REPO_FULL}/releases"
    payload = {
        "tag_name": tag,
        "name": name,
        "body": "Vynix Factory automated video release",
        "draft": False,
        "prerelease": False,
    }
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    for attempt in range(1, RETRIES + 1):
        try:
            resp = requests.post(releases_url, headers=headers, json=payload, timeout=TIMEOUT)
            resp.raise_for_status()
            data = resp.json()
            upload_base = data["upload_url"].split("{")[0]
            with open(video_path, "rb") as fh:
                asset_resp = requests.post(
                    f"{upload_base}?name=video.mp4",
                    headers={**headers, "Content-Type": "video/mp4"},
                    data=fh,
                    timeout=TIMEOUT,
                )
            asset_resp.raise_for_status()
            asset = asset_resp.json()
            return {
                "html_url": data.get("html_url", ""),
                "browser_download_url": asset.get("browser_download_url", ""),
            }
        except Exception as exc:
            log.warning("GitHub release attempt %d/%d failed: %s", attempt, RETRIES, exc)
    log.warning("GitHub release failed after %d attempts; continuing without release URL", RETRIES)
    return {}


def post_zapier(webhook_url: str, payload: dict) -> bool:
    """POST the publish payload to Zapier. Returns True on success."""
    if not webhook_url:
        log.warning("ZAPIER_WEBHOOK_URL missing; skipping Zapier publish")
        return False
    for attempt in range(1, RETRIES + 1):
        try:
            resp = requests.post(webhook_url, json=payload, timeout=TIMEOUT)
            resp.raise_for_status()
            log.info("Zapier payload accepted (%s)", payload.get("video_type"))
            return True
        except Exception as exc:
            log.warning("Zapier attempt %d/%d failed: %s", attempt, RETRIES, exc)
    log.warning("Zapier dispatch failed after %d attempts; recorded in run.json", RETRIES)
    return False
