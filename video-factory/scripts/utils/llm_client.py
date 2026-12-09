"""Multi-provider LLM client with fallback, rate limiting, and response caching.

This module provides a robust LLM client for the Video Factory pipeline:

1. Tries free-tier providers in order (OpenRouter -> Groq -> GitHub Models).
2. Enforces a minimum delay between calls via :class:`RateLimiter`.
3. Caches responses on the filesystem via :class:`ResponseCache` so duplicate
   prompts never burn API quota.
4. Retries with exponential backoff; honors HTTP 429 with a provider-specific
   wait; moves to the next provider on other 4xx errors.
5. Parses loosely-formatted JSON returned by LLMs via :func:`parse_json_response`.

HTTP library ``httpx`` is imported lazily inside the provider-call method so
that the pure logic (limiter, cache, JSON parser) can be imported in tests
without the dependency installed.

Usage::

    client = LLMClient()
    raw = client.call(
        system="You are a documentary scriptwriter.",
        user="Write a hook for a video about the Dyatlov Pass incident.",
        temperature=0.8,
        max_tokens=2000,
        json_mode=True,
    )
    data = parse_json_response(raw)
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class RateLimiter:
    """Enforces a minimum interval between consecutive API calls."""

    def __init__(self, min_interval_seconds: float = 3.0) -> None:
        """Store the minimum required interval.

        Args:
            min_interval_seconds: Minimum seconds between two calls.
        """
        self.min_interval = min_interval_seconds
        self._last_call = 0.0

    def wait(self) -> None:
        """Sleep until the minimum interval has elapsed since the last call."""
        elapsed = time.time() - self._last_call
        if elapsed < self.min_interval:
            sleep_time = self.min_interval - elapsed
            logger.debug("Rate limiter sleeping %.2fs", sleep_time)
            time.sleep(sleep_time)
        self._last_call = time.time()


class ResponseCache:
    """Filesystem cache for raw LLM responses.

    Each prompt is hashed with SHA-256; the first 20 hex characters form the
    cache file name. Values are JSON objects ``{"content", "timestamp"}``.
    """

    def __init__(self, cache_dir: str = ".cache") -> None:
        """Create the cache directory if it does not exist.

        Args:
            cache_dir: Directory where cached response files are stored.
        """
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _path(self, prompt: str) -> Path:
        """Return the cache file path for a prompt.

        Args:
            prompt: Full prompt used as the cache key.

        Returns:
            Path to the JSON cache file.
        """
        digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:20]
        return self.cache_dir / f"{digest}.json"

    def get(self, prompt: str) -> Optional[str]:
        """Return cached content for a prompt, or ``None`` on miss/corruption.

        Args:
            prompt: Prompt whose cached content should be retrieved.

        Returns:
            The cached raw response string, or ``None`` when absent/corrupt.
        """
        path = self._path(prompt)
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            logger.debug("Cache HIT: %s", path.name)
            return data["content"]
        except (json.JSONDecodeError, KeyError, OSError) as exc:
            logger.warning("Corrupt cache file %s: %s", path.name, exc)
            return None

    def set(self, prompt: str, content: str) -> None:
        """Store raw content for a prompt.

        Args:
            prompt: Prompt used as the cache key.
            content: Raw LLM response to persist.
        """
        path = self._path(prompt)
        payload = {"content": content, "timestamp": time.time()}
        try:
            path.write_text(
                json.dumps(payload, ensure_ascii=False), encoding="utf-8"
            )
            logger.debug("Cache SET: %s", path.name)
        except OSError as exc:
            logger.warning("Failed to write cache file %s: %s", path.name, exc)


class LLMClient:
    """Multi-provider LLM client with rate limiting, caching, and fallback."""

    PROVIDERS: list[dict[str, object]] = [
        {
            "name": "gemini",
            "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
            "env_key": "GEMINI_API_KEY",
            "model": os.getenv("GEMINI_TEXT_MODEL", "gemini-2.5-flash"),
            "extra_headers": {},
        },
        {
            "name": "openrouter",
            "url": "https://openrouter.ai/api/v1/chat/completions",
            "env_key": "OPENROUTER_API_KEY",
            "model": "meta-llama/llama-3.3-70b-instruct:free",
            "extra_headers": {
                "HTTP-Referer": "https://github.com/o4727527-hash/Video-",
                "X-Title": "Video Factory",
            },
        },
        {
            "name": "groq",
            "url": "https://api.groq.com/openai/v1/chat/completions",
            "env_key": "GROQ_API_KEY",
            "model": "llama-3.3-70b-versatile",
            "extra_headers": {},
        },
        {
            "name": "github",
            "url": "https://models.inference.ai.azure.com/chat/completions",
            "env_key": "GH_MODELS_TOKEN",
            "model": "gpt-4o-mini",
            "extra_headers": {},
        },
    ]

    def __init__(
        self,
        rate_limit_seconds: float = 3.0,
        cache_enabled: bool = True,
        max_retries: int = 3,
        timeout: int = 120,
    ) -> None:
        """Configure the client.

        Args:
            rate_limit_seconds: Minimum seconds between two API calls.
            cache_enabled: When ``True``, read/write the filesystem cache.
            max_retries: Maximum attempts per provider before moving on.
            timeout: HTTP request timeout in seconds (minimum 30, default 120).
        """
        self.rate_limiter = RateLimiter(rate_limit_seconds)
        self.cache = ResponseCache() if cache_enabled else None
        self.max_retries = max(1, max_retries)
        self.timeout = max(30, timeout)

    def call(
        self,
        system: str,
        user: str,
        temperature: float = 0.7,
        max_tokens: int = 4000,
        json_mode: bool = False,
    ) -> str:
        """Call the LLM with multi-provider fallback and retry logic.

        Args:
            system: System prompt defining the role and constraints.
            user: User prompt containing the task and context.
            temperature: Sampling temperature forwarded to the provider.
            max_tokens: Maximum completion tokens requested.
            json_mode: When ``True``, request structured JSON output where the
                provider supports ``response_format``.

        Returns:
            Raw completion text from the first provider that succeeds.

        Raises:
            RuntimeError: When every provider fails after all retries.
        """
        prompt_key = f"{system}\n---\n{user}"

        if self.cache:
            cached = self.cache.get(prompt_key)
            if cached is not None:
                logger.info("Cache hit (saved one API call)")
                return cached

        last_error: Optional[Exception] = None

        for provider in self.PROVIDERS:
            env_key = str(provider["env_key"])
            api_key = os.getenv(env_key)
            if not api_key:
                logger.debug(
                    "Skipping %s (no %s configured)",
                    provider["name"],
                    env_key,
                )
                continue

            logger.info("Trying provider: %s", provider["name"])

            for attempt in range(1, self.max_retries + 1):
                try:
                    self.rate_limiter.wait()
                    result = self._call_provider(
                        provider=provider,
                        api_key=api_key,
                        system=system,
                        user=user,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        json_mode=json_mode,
                    )
                    logger.info(
                        "%s succeeded (attempt %d, %d chars)",
                        provider["name"],
                        attempt,
                        len(result),
                    )
                    if self.cache:
                        self.cache.set(prompt_key, result)
                    return result

                except Exception as exc:  # noqa: BLE001 - classified below
                    last_error = exc
                    response = getattr(exc, "response", None)
                    status = getattr(response, "status_code", None)

                    if status is not None:
                        if status == 429:
                            wait_sleep = 5 * attempt
                            logger.warning(
                                "%s HTTP 429 (attempt %d/%d); sleeping %ds",
                                provider["name"],
                                attempt,
                                self.max_retries,
                                wait_sleep,
                            )
                            time.sleep(wait_sleep)
                            continue
                        if 400 <= status < 500:
                            logger.warning(
                                "%s HTTP %d client error (attempt %d/%d); "
                                "moving to next provider",
                                provider["name"],
                                status,
                                attempt,
                                self.max_retries,
                            )
                            break
                        if 500 <= status < 600:
                            delay = 2 ** attempt
                            logger.warning(
                                "%s HTTP %d server error (attempt %d/%d); "
                                "backoff %ds",
                                provider["name"],
                                status,
                                attempt,
                                self.max_retries,
                                delay,
                            )
                            time.sleep(delay)
                            continue
                        logger.warning(
                            "%s unexpected HTTP status %s (attempt %d/%d)",
                            provider["name"],
                            status,
                            attempt,
                            self.max_retries,
                        )
                        time.sleep(2 ** attempt)
                        continue

                    type_name = type(exc).__name__
                    if type_name in {
                        "TimeoutException",
                        "ConnectError",
                        "ReadTimeout",
                        "ConnectTimeout",
                        "PoolTimeout",
                        "RemoteProtocolError",
                    }:
                        delay = 2 ** attempt
                        logger.warning(
                            "%s network error %s (attempt %d/%d); backoff %ds",
                            provider["name"],
                            type_name,
                            attempt,
                            self.max_retries,
                            delay,
                        )
                        time.sleep(delay)
                        continue

                    logger.exception(
                        "%s unexpected error (attempt %d/%d)",
                        provider["name"],
                        attempt,
                        self.max_retries,
                    )
                    time.sleep(2 ** attempt)
                    continue

            logger.warning("Provider %s exhausted; trying next", provider["name"])

        raise RuntimeError(f"All LLM providers failed. Last error: {last_error}")

    def _call_provider(
        self,
        provider: dict[str, object],
        api_key: str,
        system: str,
        user: str,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> str:
        """Perform one HTTP request against a single provider.

        ``httpx`` is imported lazily so the module can be loaded in lightweight
        test environments without the package installed.

        Args:
            provider: Provider metadata (url, model, headers, env key).
            api_key: Bearer token for the provider.
            system: System prompt.
            user: User prompt.
            temperature: Sampling temperature.
            max_tokens: Maximum completion tokens.
            json_mode: Whether to request JSON output.

        Returns:
            The ``content`` string of the first completion choice.

        Raises:
            httpx.HTTPStatusError: For non-2xx responses after ``raise_for_status``.
        """
        import httpx

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        headers.update(provider.get("extra_headers", {}))

        payload: dict[str, object] = {
            "model": provider["model"],
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        if json_mode and provider["name"] != "github":
            payload["response_format"] = {"type": "json_object"}

        with httpx.Client(timeout=self.timeout) as client:
            response = client.post(
                str(provider["url"]), json=payload, headers=headers
            )
            response.raise_for_status()
            data = response.json()

        return data["choices"][0]["message"]["content"]


def parse_json_response(text: str) -> dict:
    """Parse a JSON object from a raw LLM response.

    Tolerates markdown code fences (with or without the ``json`` language
    tag) and surrounding prose by extracting the first top-level JSON object.

    Args:
        text: Raw response string returned by :meth:`LLMClient.call`.

    Returns:
        Parsed JSON dictionary.

    Raises:
        ValueError: When no JSON object can be located or decoded.
    """
    cleaned = text.strip()

    if "```" in cleaned:
        candidate = ""
        for part in cleaned.split("```"):
            part = part.strip()
            if part.startswith("json"):
                part = part[4:].strip()
            if "{" in part:
                candidate = part
                break
        if candidate:
            cleaned = candidate

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end <= start:
        raise ValueError(f"No JSON object found in response: {text[:300]!r}")

    json_str = cleaned[start : end + 1]

    try:
        parsed = json.loads(json_str)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Invalid JSON in response: {exc}. Content: {json_str[:300]!r}"
        ) from exc

    if not isinstance(parsed, dict):
        raise ValueError(f"Expected JSON object, got {type(parsed).__name__}")

    return parsed
