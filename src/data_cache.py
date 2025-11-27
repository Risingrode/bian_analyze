"""
Flexible multi-layer cache used by the Binance data layer.

Layers:
- In-memory TTL cache (thread-safe, O(1) lookups)
- Optional Redis fallback for sharing across processes

The cache stores arbitrary python objects in memory. For Redis persistence we try
to JSON-serialize the payload and silently skip Redis if it is not serializable
(e.g. pandas DataFrame).

Features:
- LRU eviction with configurable max size
- TTL-based expiration
- Cache statistics and monitoring
- Batch operations
- Cache warming support
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    import redis  # type: ignore
except Exception:  # pragma: no cover - redis is optional
    redis = None

logger = logging.getLogger(__name__)


@dataclass
class CacheStats:
    """缓存统计信息"""
    hits: int = 0
    misses: int = 0
    sets: int = 0
    deletes: int = 0
    evictions: int = 0
    redis_hits: int = 0
    redis_misses: int = 0
    
    @property
    def hit_rate(self) -> float:
        """命中率"""
        total = self.hits + self.misses
        return self.hits / total if total > 0 else 0.0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'hits': self.hits,
            'misses': self.misses,
            'sets': self.sets,
            'deletes': self.deletes,
            'evictions': self.evictions,
            'redis_hits': self.redis_hits,
            'redis_misses': self.redis_misses,
            'hit_rate': round(self.hit_rate, 4),
        }
    
    def reset(self):
        """重置统计"""
        self.hits = self.misses = self.sets = self.deletes = 0
        self.evictions = self.redis_hits = self.redis_misses = 0


class MemoryTTLCache:
    """Simple TTL cache with LRU eviction and statistics."""

    def __init__(self, maxsize: int = 1024):
        self.maxsize = maxsize
        self.store: "OrderedDict[str, Any]" = OrderedDict()
        self.expiry: Dict[str, float] = {}
        self.lock = threading.Lock()
        self.stats = CacheStats()

    def get(self, key: str) -> Optional[Any]:
        now = time.time()
        with self.lock:
            exp = self.expiry.get(key)
            if exp is None or exp < now:
                self._delete_unlocked(key)
                self.stats.misses += 1
                return None
            value = self.store.get(key)
            if value is not None:
                # mark as recently used
                self.store.move_to_end(key)
                self.stats.hits += 1
            else:
                self.stats.misses += 1
            return value

    def set(self, key: str, value: Any, ttl: float) -> bool:
        """设置缓存值，返回是否发生了淘汰"""
        expire_at = time.time() + ttl
        evicted = False
        with self.lock:
            if key in self.store:
                self.store.move_to_end(key)
            self.store[key] = value
            self.expiry[key] = expire_at
            self.stats.sets += 1
            if len(self.store) > self.maxsize:
                old_key, _ = self.store.popitem(last=False)
                self.expiry.pop(old_key, None)
                self.stats.evictions += 1
                evicted = True
        return evicted

    def delete(self, key: str):
        with self.lock:
            self._delete_unlocked(key)
            self.stats.deletes += 1

    def _delete_unlocked(self, key: str):
        self.store.pop(key, None)
        self.expiry.pop(key, None)
    
    def clear(self):
        """清空缓存"""
        with self.lock:
            self.store.clear()
            self.expiry.clear()
    
    def size(self) -> int:
        """当前缓存大小"""
        return len(self.store)
    
    def keys(self) -> List[str]:
        """获取所有键"""
        with self.lock:
            return list(self.store.keys())
    
    def cleanup_expired(self) -> int:
        """清理过期键，返回清理数量"""
        now = time.time()
        cleaned = 0
        with self.lock:
            expired_keys = [k for k, exp in self.expiry.items() if exp < now]
            for key in expired_keys:
                self._delete_unlocked(key)
                cleaned += 1
        return cleaned


class DataCache:
    """
    Composite cache exposing namespace-aware get/set helpers.
    
    Features:
    - Multi-layer caching (memory + Redis)
    - Namespace-based TTL configuration
    - Batch operations for efficiency
    - Cache warming support
    - Statistics and monitoring
    """

    def __init__(
        self,
        ttl_map: Optional[Dict[str, float]] = None,
        maxsize: int = 2048,
        redis_client: Optional["redis.Redis"] = None,
    ):
        self.ttl_map = ttl_map or {}
        self.memory = MemoryTTLCache(maxsize=maxsize)
        self.redis = redis_client
        self._stats = CacheStats()

    def ttl(self, namespace: str) -> float:
        return self.ttl_map.get(namespace, 5.0)

    def _build_key(self, namespace: str, key: str) -> str:
        return f"{namespace}:{key}"

    def get(self, namespace: str, key: str) -> Optional[Any]:
        full_key = self._build_key(namespace, key)
        value = self.memory.get(full_key)
        if value is not None:
            self._stats.hits += 1
            return value
        
        # Memory miss, try Redis
        if self.redis:
            try:
                payload = self.redis.get(full_key)
                if payload:
                    decoded = json.loads(payload)
                    self.memory.set(full_key, decoded, self.ttl(namespace))
                    self._stats.redis_hits += 1
                    return decoded
                self._stats.redis_misses += 1
            except Exception as e:
                logger.debug(f"Redis get failed: {e}")
        
        self._stats.misses += 1
        return None

    def set(self, namespace: str, key: str, value: Any, ttl: Optional[float] = None):
        ttl = ttl or self.ttl(namespace)
        full_key = self._build_key(namespace, key)
        self.memory.set(full_key, value, ttl)
        self._stats.sets += 1
        
        if self.redis:
            try:
                payload = json.dumps(value, default=str)
                self.redis.setex(full_key, int(ttl), payload)
            except (TypeError, Exception) as e:
                # Value not serializable or Redis error -> skip Redis layer
                logger.debug(f"Redis set skipped: {e}")

    def delete(self, namespace: str, key: str):
        full_key = self._build_key(namespace, key)
        self.memory.delete(full_key)
        self._stats.deletes += 1
        if self.redis:
            try:
                self.redis.delete(full_key)
            except Exception as e:
                logger.debug(f"Redis delete failed: {e}")
    
    # ============== 批量操作 ==============
    
    def mget(self, namespace: str, keys: List[str]) -> Dict[str, Any]:
        """
        批量获取多个键
        
        Returns:
            键值对字典，只包含存在的键
        """
        result = {}
        missing_keys = []
        
        # 先从内存获取
        for key in keys:
            full_key = self._build_key(namespace, key)
            value = self.memory.get(full_key)
            if value is not None:
                result[key] = value
                self._stats.hits += 1
            else:
                missing_keys.append(key)
        
        # 内存未命中的从Redis获取
        if missing_keys and self.redis:
            try:
                full_keys = [self._build_key(namespace, k) for k in missing_keys]
                redis_values = self.redis.mget(full_keys)
                
                for key, payload in zip(missing_keys, redis_values):
                    if payload:
                        try:
                            decoded = json.loads(payload)
                            result[key] = decoded
                            # 回填内存缓存
                            full_key = self._build_key(namespace, key)
                            self.memory.set(full_key, decoded, self.ttl(namespace))
                            self._stats.redis_hits += 1
                        except json.JSONDecodeError:
                            self._stats.redis_misses += 1
                    else:
                        self._stats.redis_misses += 1
            except Exception as e:
                logger.debug(f"Redis mget failed: {e}")
        
        # 统计未命中
        self._stats.misses += len(keys) - len(result)
        return result
    
    def mset(self, namespace: str, items: Dict[str, Any], ttl: Optional[float] = None):
        """批量设置多个键值对"""
        ttl = ttl or self.ttl(namespace)
        
        for key, value in items.items():
            full_key = self._build_key(namespace, key)
            self.memory.set(full_key, value, ttl)
            self._stats.sets += 1
        
        if self.redis:
            try:
                pipe = self.redis.pipeline()
                for key, value in items.items():
                    full_key = self._build_key(namespace, key)
                    payload = json.dumps(value, default=str)
                    pipe.setex(full_key, int(ttl), payload)
                pipe.execute()
            except Exception as e:
                logger.debug(f"Redis mset failed: {e}")
    
    # ============== 缓存预热 ==============
    
    def warm(
        self,
        namespace: str,
        keys: List[str],
        loader: Callable[[str], Any],
        ttl: Optional[float] = None
    ) -> int:
        """
        预热缓存
        
        Args:
            namespace: 命名空间
            keys: 要预热的键列表
            loader: 加载函数，接收key返回value
            ttl: 缓存过期时间
        
        Returns:
            成功预热的数量
        """
        ttl = ttl or self.ttl(namespace)
        warmed = 0
        
        for key in keys:
            try:
                value = loader(key)
                if value is not None:
                    self.set(namespace, key, value, ttl)
                    warmed += 1
            except Exception as e:
                logger.warning(f"Cache warm failed for {namespace}:{key}: {e}")
        
        logger.info(f"缓存预热完成 | namespace={namespace} | warmed={warmed}/{len(keys)}")
        return warmed
    
    # ============== 统计与管理 ==============
    
    def get_stats(self) -> Dict[str, Any]:
        """获取缓存统计信息"""
        stats = self._stats.to_dict()
        stats['memory_size'] = self.memory.size()
        stats['memory_maxsize'] = self.memory.maxsize
        stats['memory_stats'] = self.memory.stats.to_dict()
        return stats
    
    def reset_stats(self):
        """重置统计信息"""
        self._stats.reset()
        self.memory.stats.reset()
    
    def clear(self, namespace: Optional[str] = None):
        """
        清空缓存
        
        Args:
            namespace: 如果指定，只清空该命名空间的缓存
        """
        if namespace is None:
            self.memory.clear()
            logger.info("缓存已全部清空")
        else:
            # 清空指定命名空间
            prefix = f"{namespace}:"
            keys_to_delete = [k for k in self.memory.keys() if k.startswith(prefix)]
            for key in keys_to_delete:
                self.memory.delete(key)
            logger.info(f"命名空间 {namespace} 缓存已清空 | count={len(keys_to_delete)}")
    
    def cleanup(self) -> int:
        """清理过期缓存"""
        return self.memory.cleanup_expired()

