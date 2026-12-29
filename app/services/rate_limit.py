"""Thread-safe in-memory sliding-window rate limiter."""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Deque, Dict, Tuple


class SlidingWindowRateLimiter:
    """Simple per-client sliding-window limiter suitable for single-process FastAPI deployments."""

    def __init__(self, max_requests: int = 60, window_seconds: float = 60.0) -> None:
        self.max_requests = max(1, max_requests)
        self.window_seconds = max(1.0, window_seconds)
        self._lock = threading.Lock()
        self._hits: Dict[str, Deque[float]] = {}
        self._last_cleanup = time.monotonic()

    def allow(self, key: str) -> Tuple[bool, int, int]:
        """Record a request for `key` and return (allowed, remaining, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - self.window_seconds

        with self._lock:
            if now - self._last_cleanup > self.window_seconds * 2:
                self._cleanup(cutoff)
                self._last_cleanup = now

            bucket = self._hits.get(key)
            if bucket is None:
                bucket = deque()
                self._hits[key] = bucket

            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self.max_requests:
                retry_after = max(1, int(self.window_seconds - (now - bucket[0])) + 1)
                return False, 0, retry_after

            bucket.append(now)
            remaining = max(0, self.max_requests - len(bucket))
            return True, remaining, 0

    def _cleanup(self, cutoff: float) -> None:
        stale_keys = [k for k, q in self._hits.items() if not q or q[-1] <= cutoff]
        for k in stale_keys:
            del self._hits[k]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
