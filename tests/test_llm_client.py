"""Unit tests for ``utils.llm_client``: rate limiter, filesystem cache, and JSON parser.

No network access and no API key are required: the tests exercise only the
pure logic (``RateLimiter``, ``ResponseCache``, ``parse_json_response``).
``httpx`` stays lazily imported inside the production provider call.
"""

from __future__ import annotations

import json
import re

import pytest

from utils.llm_client import RateLimiter, ResponseCache, parse_json_response


class TestRateLimiter:
    """Tests for the minimum-interval gate between API calls."""

    def test_sleeps_when_interval_not_elapsed(self, monkeypatch):
        """Sleeps the missing remainder when the last call is recent."""
        limiter = RateLimiter(min_interval_seconds=3.0)
        limiter._last_call = 100.0
        slept: list[float] = []
        monkeypatch.setattr("time.time", lambda: 101.0)
        monkeypatch.setattr("time.sleep", slept.append)

        limiter.wait()

        assert len(slept) == 1
        assert slept[0] == pytest.approx(2.0)
        assert limiter._last_call == 101.0

    def test_no_sleep_when_interval_already_elapsed(self, monkeypatch):
        """Does not sleep once enough time has passed since the last call."""
        limiter = RateLimiter(min_interval_seconds=3.0)
        limiter._last_call = 100.0
        slept: list[float] = []
        monkeypatch.setattr("time.time", lambda: 200.0)
        monkeypatch.setattr("time.sleep", slept.append)

        limiter.wait()

        assert slept == []
        assert limiter._last_call == 200.0

    def test_first_call_uses_full_interval_from_epoch_zero(self, monkeypatch):
        """A fresh limiter (``_last_call = 0.0``) enforces the interval too."""
        limiter = RateLimiter(min_interval_seconds=3.0)
        slept: list[float] = []
        monkeypatch.setattr("time.time", lambda: 1.0)
        monkeypatch.setattr("time.sleep", slept.append)

        limiter.wait()

        assert slept == [pytest.approx(2.0)]


class TestResponseCache:
    """Tests for the SHA-256 filesystem cache of raw LLM responses."""

    def test_set_and_get_roundtrip(self, tmp_path):
        cache = ResponseCache(str(tmp_path))
        prompt = "system prompt\n---\nuser prompt payload"
        cache.set(prompt, '{"title": "cached"}')

        assert cache.get(prompt) == '{"title": "cached"}'

    def test_cache_file_name_is_twenty_hex_chars(self, tmp_path):
        cache = ResponseCache(str(tmp_path))
        cache.set("cache-key-prompt", "raw body")

        files = list(tmp_path.glob("*.json"))
        assert len(files) == 1
        assert re.fullmatch(r"[0-9a-f]{20}\.json", files[0].name)

        payload = json.loads(files[0].read_text(encoding="utf-8"))
        assert payload["content"] == "raw body"
        assert "timestamp" in payload

    def test_miss_returns_none(self, tmp_path):
        cache = ResponseCache(str(tmp_path))

        assert cache.get("prompt never stored") is None

    def test_corrupt_json_returns_none(self, tmp_path):
        cache = ResponseCache(str(tmp_path))
        path = cache._path("broken prompt")
        path.write_text("{this is not valid json", encoding="utf-8")

        assert cache.get("broken prompt") is None

    def test_missing_content_key_returns_none(self, tmp_path):
        cache = ResponseCache(str(tmp_path))
        path = cache._path("missing field")
        path.write_text(json.dumps({"timestamp": 123}), encoding="utf-8")

        assert cache.get("missing field") is None


class TestParseJsonResponse:
    """Tests for tolerant extraction of the first JSON object from LLM text."""

    def test_plain_object(self):
        data = parse_json_response('{"title": "Test", "count": 3}')

        assert data == {"title": "Test", "count": 3}

    def test_json_fenced_block_with_language_tag(self):
        text = '```json\n{"a": 1, "b": [2, 3]}\n```'

        assert parse_json_response(text) == {"a": 1, "b": [2, 3]}

    def test_fenced_block_without_language_tag(self):
        text = '```\n{"x": "y"}\n```'

        assert parse_json_response(text) == {"x": "y"}

    def test_json_embedded_in_prose(self):
        text = (
            "Here is the result:\n"
            '{"title": "The Dyatlov Pass Incident"}\n'
            "Let me know if you need anything else."
        )

        data = parse_json_response(text)
        assert data["title"] == "The Dyatlov Pass Incident"

    def test_invalid_text_raises_value_error(self):
        with pytest.raises(ValueError):
            parse_json_response("Sorry, I cannot produce JSON for that request.")

    def test_array_root_rejected_as_not_object(self):
        with pytest.raises(ValueError):
            parse_json_response("[1, 2, 3]")
