"""Simple thread-safe rate limiter: enforces N seconds between Gemini calls."""
from __future__ import annotations

import threading
import time


class RateLimiter:
    def __init__(self, min_interval_seconds: float = 4.0):
        self.min_interval = float(min_interval_seconds)
        self._last = 0.0
        self._lock = threading.Lock()

    def acquire(self) -> None:
        with self._lock:
            now = time.monotonic()
            wait = self.min_interval - (now - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
