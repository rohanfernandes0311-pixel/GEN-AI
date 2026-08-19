"""
utils/cache.py — Simple in-memory TTL cache for prompt deduplication.
For production scale, swap backing store to Redis.
"""

import time
from threading import Lock
from typing import Any, Optional


class TTLCache:
    """Thread-safe in-memory cache with TTL expiry."""

    def __init__(self, max_size: int = 256):
        self._store: dict[str, tuple[Any, float]] = {}
        self._lock  = Lock()
        self._max   = max_size

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            entry = self._store.get(key)
            if not entry:
                return None
            value, expires_at = entry
            if time.monotonic() > expires_at:
                del self._store[key]
                return None
            return value

    def set(self, key: str, value: Any, ttl: int = 3600) -> None:
        with self._lock:
            # Evict oldest entries if at capacity
            if len(self._store) >= self._max:
                oldest = min(self._store, key=lambda k: self._store[k][1])
                del self._store[oldest]
            self._store[key] = (value, time.monotonic() + ttl)

    def delete(self, key: str) -> None:
        with self._lock:
            self._store.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


# Shared singleton
prompt_cache = TTLCache(max_size=512)
