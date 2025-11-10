"""
Flexible multi-layer cache used by the Binance data layer.

Layers:
- In-memory TTL cache (thread-safe, O(1) lookups)
- Optional Redis fallback for sharing across processes

The cache stores arbitrary python objects in memory. For Redis persistence we try
to JSON-serialize the payload and silently skip Redis if it is not serializable
(e.g. pandas DataFrame).
"""

from __future__ import annotations

import json
import threading
import time
from collections import OrderedDict
from typing import Any, Dict, Optional

try:
    import redis  # type: ignore
except Exception:  # pragma: no cover - redis is optional
    redis = None


class MemoryTTLCache:
    """Simple TTL cache with LRU eviction."""

    def __init__(self, maxsize: int = 1024):
        self.maxsize = maxsize
        self.store: "OrderedDict[str, Any]" = OrderedDict()
        self.expiry: Dict[str, float] = {}
        self.lock = threading.Lock()

    def get(self, key: str) -> Optional[Any]:
        now = time.time()
        with self.lock:
            exp = self.expiry.get(key)
            if exp is None or exp < now:
                self._delete_unlocked(key)
                return None
            value = self.store.get(key)
            if value is not None:
                # mark as recently used
                self.store.move_to_end(key)
            return value

    def set(self, key: str, value: Any, ttl: float):
        expire_at = time.time() + ttl
        with self.lock:
            if key in self.store:
                self.store.move_to_end(key)
            self.store[key] = value
            self.expiry[key] = expire_at
            if len(self.store) > self.maxsize:
                old_key, _ = self.store.popitem(last=False)
                self.expiry.pop(old_key, None)

    def delete(self, key: str):
        with self.lock:
            self._delete_unlocked(key)

    def _delete_unlocked(self, key: str):
        self.store.pop(key, None)
        self.expiry.pop(key, None)


class DataCache:
    """Composite cache exposing namespace-aware get/set helpers."""

    def __init__(
        self,
        ttl_map: Optional[Dict[str, float]] = None,
        maxsize: int = 2048,
        redis_client: Optional["redis.Redis"] = None,
    ):
        self.ttl_map = ttl_map or {}
        self.memory = MemoryTTLCache(maxsize=maxsize)
        self.redis = redis_client

    def ttl(self, namespace: str) -> float:
        return self.ttl_map.get(namespace, 5.0)

    def _build_key(self, namespace: str, key: str) -> str:
        return f"{namespace}:{key}"

    def get(self, namespace: str, key: str) -> Optional[Any]:
        full_key = self._build_key(namespace, key)
        value = self.memory.get(full_key)
        if value is not None:
            return value
        if self.redis:
            payload = self.redis.get(full_key)
            if payload:
                try:
                    decoded = json.loads(payload)
                    self.memory.set(full_key, decoded, self.ttl(namespace))
                    return decoded
                except Exception:
                    return None
        return None

    def set(self, namespace: str, key: str, value: Any, ttl: Optional[float] = None):
        ttl = ttl or self.ttl(namespace)
        full_key = self._build_key(namespace, key)
        self.memory.set(full_key, value, ttl)
        if self.redis:
            try:
                payload = json.dumps(value, default=str)
                self.redis.setex(full_key, int(ttl), payload)
            except TypeError:
                # Value not serializable -> skip Redis layer
                pass

    def delete(self, namespace: str, key: str):
        full_key = self._build_key(namespace, key)
        self.memory.delete(full_key)
        if self.redis:
            self.redis.delete(full_key)

