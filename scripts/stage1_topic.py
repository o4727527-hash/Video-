"""Stage 1 of the pipeline: daily topic selection.

Fetches light trending signals (Wikipedia "On this day", r/todayilearned),
loads previously used topics to avoid repeats, then asks the LLM to pick one
topic across the four channel categories (history, crime, world_events,
mysteries). External HTTP libraries are imported lazily so this module can be
imported in tests without ``requests`` installed.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from utils.llm_client import LLMClient, parse_json_response

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
USED_TOPICS_PATH = PROJECT_ROOT / "factory_used_topics.json"
PROMPT_DIR = PROJECT_ROOT / "config" / "prompts"

ALLOWED_CATEGORIES = {"history", "crime", "world_events", "mysteries"}


def fetch_wikipedia_events() -> list[dict]:
    """Fetch "On this day" events from the English Wikipedia feed.

    Returns:
        List of ``{"year": str, "text": str}`` dictionaries; an empty list when
        the network call fails (failure is logged and non-fatal).
    """
    import requests

    today = datetime.now()
    url = (
        "https://api.wikimedia.org/feed/v1/wikipedia/en/onthisday/all/"
        f"{today.month}/{today.day}"
    )
    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        data = response.json()
        events = list(data.get("selected", [])) + list(data.get("events", []))
        result = [
            {"year": event.get("year"), "text": (event.get("text") or "")[:200]}
            for event in events[:8]
        ]
        logger.info("Wikipedia: %d events fetched", len(result))
        return result
    except Exception:
        logger.exception("Wikipedia fetch failed; skipping source")
        return []


def fetch_reddit_posts() -> list[dict]:
    """Fetch hot posts from r/todayilearned as trend signal.

    Returns:
        List of ``{"title": str, "score": int}`` dictionaries; empty list on
        failure so topic selection can proceed on LLM knowledge alone.
    """
    import requests

    url = "https://www.reddit.com/r/todayilearned/hot.json?limit=10"
    headers = {"User-Agent": "VideoFactory/1.0 (automated documentary channel)"}
    try:
        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()
        posts = response.json()["data"]["children"]
        result = [
            {"title": post["data"]["title"], "score": post["data"]["score"]}
            for post in posts
        ]
        logger.info("Reddit: %d posts fetched", len(result))
        return result
    except Exception:
        logger.exception("Reddit fetch failed; skipping source")
        return []


def fetch_trending_sources() -> dict:
    """Collect trending data from every available external source.

    Returns:
        Dictionary with ``wikipedia`` and ``reddit`` keys; each value is a
        list (possibly empty) of trend entries.
    """
    return {
        "wikipedia": fetch_wikipedia_events(),
        "reddit": fetch_reddit_posts(),
    }


def load_used_topics() -> set[str]:
    """Load titles of previously produced topics (lowercased).

    Returns:
        Set of lowercased topic titles; empty set when the file is missing or
        unreadable.
    """
    if not USED_TOPICS_PATH.exists():
        return set()
    try:
        data = json.loads(USED_TOPICS_PATH.read_text(encoding="utf-8"))
        return {
            str(item.get("title", "")).lower()
            for item in data.get("used", [])
            if item.get("title")
        }
    except (json.JSONDecodeError, OSError):
        logger.exception("Failed to load factory_used_topics.json")
        return set()


def save_topic(topic: dict) -> None:
    """Append the chosen topic to ``factory_used_topics.json`` to prevent repeats.

    Args:
        topic: Validated topic dictionary returned by :func:`pick_topic`.
    """
    data: dict[str, Any] = {"used": [], "last_updated": None}
    if USED_TOPICS_PATH.exists():
        try:
            data = json.loads(USED_TOPICS_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            logger.warning("factory_used_topics.json unreadable; starting fresh list")

    data.setdefault("used", []).append(topic)
    data["last_updated"] = datetime.utcnow().isoformat() + "Z"
    try:
        USED_TOPICS_PATH.write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    except OSError:
        logger.exception("Failed to persist factory_used_topics.json")


def validate_topic(topic: dict) -> None:
    """Validate that a topic dictionary carries all required fields.

    Args:
        topic: Parsed LLM topic object.

    Raises:
        ValueError: When a required field is missing/empty or the category
            is not one of the four channel categories.
    """
    required = ["title", "category", "angle", "why_now", "hook_idea"]
    for key in required:
        if not topic.get(key):
            raise ValueError(f"Stage 1: missing field {key!r} in LLM response")

    if topic["category"] not in ALLOWED_CATEGORIES:
        raise ValueError(
            f"Stage 1: invalid category {topic['category']!r}; "
            f"expected one of {sorted(ALLOWED_CATEGORIES)}"
        )

    if not isinstance(topic.get("key_facts"), list) or not topic["key_facts"]:
        raise ValueError("Stage 1: key_facts must be a non-empty list")


def _load_prompt(filename: str, fallback: str) -> str:
    """Read a prompt template from disk, falling back to inline text.

    Args:
        filename: File name inside ``config/prompts/``.
        fallback: Inline template used when the file is absent.

    Returns:
        Template string.
    """
    path = PROMPT_DIR / filename
    if path.exists():
        try:
            return path.read_text(encoding="utf-8")
        except OSError:
            logger.exception("Failed to read prompt %s; using fallback", filename)
    return fallback


def _safe_format(template: str, mapping: dict[str, str]) -> str:
    """Format a template, tolerating stray braces that break ``str.format``.

    Args:
        template: Prompt template possibly containing literal braces.
        mapping: Values substituted for named placeholders.

    Returns:
        Formatted string; on format failure the mapping values are appended
        after the raw template.
    """
    try:
        return template.format(**mapping)
    except (KeyError, IndexError, ValueError):
        logger.warning("Prompt template has incompatible braces; appending values")
        suffix = "\n".join(f"{key.upper()}: {value}" for key, value in mapping.items())
        return f"{template}\n\n{suffix}"


def pick_topic() -> dict:
    """Select today's topic using trending data plus the LLM.

    Returns:
        Validated topic dictionary with an added ``created_at`` timestamp.

    Raises:
        ValueError: If the LLM response fails validation.
        RuntimeError: If every LLM provider fails.
    """
    logger.info("Fetching trending sources...")
    used = load_used_topics()
    trending = fetch_trending_sources()

    template = _load_prompt(
        "stage1_topic.txt",
        (
            "TODAY'S DATE: {today}\nTRENDING SOURCES:\n{trending}\n\n"
            "ALREADY-USED TOPICS:\n{used_topics}\n\n"
            "Pick ONE topic in history, crime, world_events, or mysteries. "
            "Return strict JSON with title, category, angle, why_now, "
            "key_facts, hook_idea.\n"
        ),
    )
    system = _load_prompt(
        "system_scriptwriter.txt",
        "You are a documentary scriptwriter for history, true crime, "
        "world events, and mysteries. Return strict JSON only.\n",
    )

    used_titles = "\n".join(sorted(used)[-50:]) or "(none yet)"
    user_prompt = _safe_format(
        template,
        {
            "today": datetime.now().strftime("%Y-%m-%d"),
            "day_of_week": datetime.now().strftime("%A"),
            "trending": json.dumps(trending, indent=2, ensure_ascii=False),
            "used_topics": used_titles,
        },
    )

    client = LLMClient()
    logger.info("Calling LLM for topic selection...")
    response = client.call(
        system=system,
        user=user_prompt,
        temperature=0.9,
        max_tokens=1200,
        json_mode=True,
    )

    topic = parse_json_response(response)
    validate_topic(topic)
    topic["created_at"] = datetime.utcnow().isoformat() + "Z"
    logger.info("Selected topic: %s [%s]", topic["title"], topic["category"])
    return topic


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    print(json.dumps(pick_topic(), indent=2, ensure_ascii=False))
