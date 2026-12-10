"""Gemini LLM layer for Vynix Factory.

Design:
- Model chain: primary -> fallback -> extra_fallbacks (all configured in
  config/config.yml; swap names there without touching code).
- Endpoint: https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent
- Auth: sent both as `?key=` and `x-goog-api-key` header (compatible with
  both classic `AIza...` keys and newer `AQ...` keys).
- JSON mode: generationConfig.responseMimeType = application/json.
- Rate limiter: 4 seconds between calls.
- Retry: 3 attempts with backoff 2s / 4s / 8s; permanent client errors
  (400/401/403/404) skip immediately to the next model instead of burning retries.
- Cache: SHA256(system + user)[:20] -> .cache/*.json
- Total failure: caller-supplied fallback default JSON (pipeline never stops).

Defense in depth on every external call: timeout (30s) + retry (3) +
fallback + logging.warning before fallback.
"""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path

import requests

from scripts.utils import config_loader as cfg
from scripts.utils.rate_limiter import RateLimiter
from scripts.utils.response_cache import ResponseCache

log = logging.getLogger("vynix.gemini")

# Errors that will not change on retry: move to the next model immediately.
PERMANENT_STATUSES = {400, 401, 403, 404}


class PermanentGeminiError(RuntimeError):
    """Non-retryable API error (bad request / unauthorized / missing model)."""


class GeminiClient:
    def __init__(self, api_key: str | None = None, cache_dir: str | Path | None = None):
        self.api_key = api_key or os.getenv("GEMINI_API_KEY", "")
        llm_cfg = cfg.get("llm", default={}) or {}

        models: list[str] = []
        for name in (
            llm_cfg.get("primary_model", "gemini-flash-lite-latest"),
            llm_cfg.get("fallback_model", "gemini-3.1-flash-lite"),
            *(llm_cfg.get("extra_fallbacks") or []),
        ):
            if name and name not in models:
                models.append(str(name))
        self.models = models

        self.endpoint = llm_cfg.get(
            "endpoint",
            "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        )
        self.timeout = int(llm_cfg.get("timeout_seconds", 30))
        self.retries = max(1, int(llm_cfg.get("retries", 3)))
        backoff = llm_cfg.get("retry_backoff_seconds", [2, 4, 8]) or [2, 4, 8]
        self.backoff = [float(x) for x in backoff]
        self.cache_enabled = bool(llm_cfg.get("cache_enabled", True))
        cache_path = cache_dir or cfg.path(llm_cfg.get("cache_dir", ".cache"))
        self.cache = ResponseCache(cache_path)
        self.limiter = RateLimiter(float(llm_cfg.get("rate_limit_seconds", 4.0)))

    # ------------------------------------------------------------------ URLs
    def _url(self, model: str) -> str:
        return self.endpoint.format(model=model)

    def _headers(self) -> dict:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["x-goog-api-key"] = self.api_key
        return headers

    def _payload(self, system_prompt: str, user_prompt: str, json_mode: bool) -> dict:
        parts_text = f"{system_prompt}\n\n{user_prompt}".strip()
        payload: dict = {
            "contents": [{"role": "user", "parts": [{"text": parts_text}]}],
            "generationConfig": {"temperature": 0.8, "maxOutputTokens": 8192},
        }
        if system_prompt.strip():
            payload["system_instruction"] = {"parts": [{"text": system_prompt}]}
        if json_mode:
            payload["generationConfig"]["responseMimeType"] = "application/json"
        return payload

    # --------------------------------------------------------------- Requests
    def _post_once(self, model: str, system_prompt: str, user_prompt: str, json_mode: bool):
        self.limiter.acquire()
        params = {"key": self.api_key} if self.api_key else None
        resp = requests.post(
            self._url(model),
            params=params,
            headers=self._headers(),
            json=self._payload(system_prompt, user_prompt, json_mode),
            timeout=self.timeout,
        )
        if resp.status_code in PERMANENT_STATUSES:
            snippet = resp.text[:300].replace(self.api_key, "***")
            raise PermanentGeminiError(f"HTTP {resp.status_code}: {snippet}")
        resp.raise_for_status()

        data = resp.json()
        feedback = data.get("promptFeedback") or {}
        if feedback.get("blockReason"):
            raise ValueError(f"prompt blocked: {feedback.get('blockReason')}")

        candidates = data.get("candidates") or []
        if not candidates:
            raise ValueError("Gemini returned no candidates")
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict))
        if json_mode:
            parsed = json.loads(text)
            if not isinstance(parsed, dict):
                raise ValueError("Gemini JSON response was not a JSON object")
            return parsed
        return {"text": text}

    def _post_with_retries(self, model: str, system_prompt: str, user_prompt: str, json_mode: bool):
        last_error: Exception | None = None
        for attempt in range(1, self.retries + 1):
            try:
                return self._post_once(model, system_prompt, user_prompt, json_mode)
            except PermanentGeminiError:
                raise  # do not retry 4xx; next model or local fallback
            except Exception as exc:
                last_error = exc
                delay = self.backoff[min(attempt - 1, len(self.backoff) - 1)]
                log.warning(
                    "Gemini %s attempt %d/%d failed: %s", model, attempt, self.retries, exc
                )
                if attempt < self.retries:
                    time.sleep(delay)
        raise last_error  # type: ignore[misc]

    # ------------------------------------------------------------------ Public
    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        fallback=None,
        json_mode: bool = True,
        use_cache: bool = True,
    ):
        """Return parsed JSON dict. On total failure return `fallback`."""
        cache_key = ResponseCache.key_for(system_prompt, user_prompt)
        if use_cache and self.cache_enabled and json_mode:
            cached = self.cache.get(cache_key)
            if cached is not None:
                log.info("Gemini cache hit: %s", cache_key)
                return cached

        for model in self.models:
            try:
                result = self._post_with_retries(model, system_prompt, user_prompt, json_mode)
                self.cache.put(cache_key, result)
                return result
            except Exception as exc:
                log.warning("Model %s unavailable: %s", model, exc)

        log.warning("All Gemini models unavailable; returning fallback JSON")
        return fallback if fallback is not None else {}
