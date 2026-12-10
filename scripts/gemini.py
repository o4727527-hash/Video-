"""Gemini LLM layer for Vynix Factory.

Stack rules:
- Primary model:   gemini-2.5-flash
- Fallback model:  gemini-2.5-flash-lite
- Endpoint:        https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={KEY}
- JSON mode:       generationConfig.responseMimeType = application/json
- Rate limiter:    4 seconds between calls
- Retry:           3 attempts, backoff 2s / 4s / 8s
- Cache:           SHA256(system + user)[:20] -> .cache/*.json
- Total failure:   caller-supplied fallback default JSON (pipeline never stops)

Defense in depth on every external call: timeout (30s) + retry (3) +
fallback + logging.warning before fallback.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import requests
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from scripts.utils import config_loader as cfg
from scripts.utils.rate_limiter import RateLimiter
from scripts.utils.response_cache import ResponseCache

log = logging.getLogger("vynix.gemini")


class GeminiClient:
    def __init__(self, api_key: str | None = None, cache_dir: str | Path | None = None):
        self.api_key = api_key or os.getenv("GEMINI_API_KEY", "")
        llm_cfg = cfg.get("llm", default={}) or {}
        self.primary = llm_cfg.get("primary_model", "gemini-2.5-flash")
        self.fallback = llm_cfg.get("fallback_model", "gemini-2.5-flash-lite")
        self.endpoint = llm_cfg.get(
            "endpoint",
            "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        )
        self.timeout = int(llm_cfg.get("timeout_seconds", 30))
        self.cache_enabled = bool(llm_cfg.get("cache_enabled", True))
        cache_path = cache_dir or cfg.path(llm_cfg.get("cache_dir", ".cache"))
        self.cache = ResponseCache(cache_path)
        self.limiter = RateLimiter(float(llm_cfg.get("rate_limit_seconds", 4.0)))

    def _url(self, model: str) -> str:
        return self.endpoint.format(model=model)

    def _request(self, model: str, system_prompt: str, user_prompt: str, json_mode: dict | None):
        self.limiter.acquire()
        parts_text = f"{system_prompt}\n\n{user_prompt}"
        generation_config = {"temperature": 0.8, "maxOutputTokens": 8192}
        if json_mode:
            generation_config["responseMimeType"] = "application/json"
        payload = {
            "contents": [{"role": "user", "parts": [{"text": parts_text}]}],
            "generationConfig": generation_config,
        }
        params = {"key": self.api_key} if self.api_key else {}
        headers = {"Content-Type": "application/json"}
        resp = requests.post(
            self._url(model),
            params=params,
            headers=headers,
            json=payload,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise ValueError("Gemini returned no candidates")
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict))
        if json_mode:
            return json.loads(text)
        return {"text": text}

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=2, max=8),
        retry=retry_if_exception_type(
            (requests.RequestException, ValueError, KeyError, json.JSONDecodeError)
        ),
        before_sleep=before_sleep_log(log, logging.WARNING),
        reraise=True,
    )
    def _attempt(self, model: str, system_prompt: str, user_prompt: str, json_mode: bool):
        return self._request(model, system_prompt, user_prompt, json_mode)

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

        last_error: Exception | None = None
        for model in (self.primary, self.fallback):
            try:
                result = self._attempt(model, system_prompt, user_prompt, json_mode)
                self.cache.put(cache_key, result)
                return result
            except Exception as exc:  # model-level fallback before global fallback
                last_error = exc
                log.warning("Gemini model %s failed: %s", model, exc)

        log.warning("Gemini unavailable entirely (%s); returning fallback JSON", last_error)
        return fallback if fallback is not None else {}
