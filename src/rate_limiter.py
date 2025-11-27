"""
Flask 请求限流中间件

基于令牌桶算法实现的API限流保护
支持基于IP、用户和端点的多维度限流
"""

from __future__ import annotations

import time
import threading
import logging
from collections import defaultdict
from functools import wraps
from typing import Callable, Dict, Optional, Tuple

from flask import Flask, request, jsonify, g

logger = logging.getLogger(__name__)


class TokenBucket:
    """令牌桶限流器"""
    
    def __init__(self, rate: float, capacity: float):
        """
        初始化令牌桶
        
        Args:
            rate: 每秒生成的令牌数
            capacity: 桶的最大容量
        """
        self.rate = rate
        self.capacity = capacity
        self.tokens = capacity
        self.last_update = time.monotonic()
        self.lock = threading.Lock()
    
    def consume(self, tokens: float = 1.0) -> bool:
        """
        尝试消费令牌
        
        Args:
            tokens: 要消费的令牌数
        
        Returns:
            是否成功消费
        """
        with self.lock:
            now = time.monotonic()
            elapsed = now - self.last_update
            self.last_update = now
            
            # 补充令牌
            self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
            
            if tokens <= self.tokens:
                self.tokens -= tokens
                return True
            return False
    
    def get_wait_time(self, tokens: float = 1.0) -> float:
        """获取需要等待的时间（秒）"""
        with self.lock:
            if tokens <= self.tokens:
                return 0.0
            return (tokens - self.tokens) / self.rate


class RateLimiter:
    """
    多维度请求限流器
    
    支持：
    - 全局限流
    - 基于IP的限流
    - 基于端点的限流
    - 自定义键的限流
    """
    
    def __init__(
        self,
        global_rate: float = 100.0,      # 全局每秒100请求
        global_capacity: float = 200.0,
        per_ip_rate: float = 10.0,        # 每IP每秒10请求
        per_ip_capacity: float = 30.0,
        cleanup_interval: float = 300.0,  # 5分钟清理一次过期桶
    ):
        self.global_bucket = TokenBucket(global_rate, global_capacity)
        self.per_ip_rate = per_ip_rate
        self.per_ip_capacity = per_ip_capacity
        self.cleanup_interval = cleanup_interval
        
        self._ip_buckets: Dict[str, TokenBucket] = {}
        self._endpoint_buckets: Dict[str, TokenBucket] = {}
        self._custom_buckets: Dict[str, TokenBucket] = {}
        self._last_cleanup = time.monotonic()
        self._lock = threading.Lock()
        
        # 端点特定配置
        self._endpoint_configs: Dict[str, Tuple[float, float]] = {}
    
    def configure_endpoint(self, endpoint: str, rate: float, capacity: float):
        """
        为特定端点配置限流参数
        
        Args:
            endpoint: 端点名称（例如 'api.get_market_overview'）
            rate: 每秒请求数
            capacity: 最大突发请求数
        """
        self._endpoint_configs[endpoint] = (rate, capacity)
    
    def _get_ip_bucket(self, ip: str) -> TokenBucket:
        """获取或创建IP的令牌桶"""
        with self._lock:
            if ip not in self._ip_buckets:
                self._ip_buckets[ip] = TokenBucket(self.per_ip_rate, self.per_ip_capacity)
            return self._ip_buckets[ip]
    
    def _get_endpoint_bucket(self, endpoint: str) -> Optional[TokenBucket]:
        """获取端点的令牌桶"""
        if endpoint not in self._endpoint_configs:
            return None
        
        with self._lock:
            if endpoint not in self._endpoint_buckets:
                rate, capacity = self._endpoint_configs[endpoint]
                self._endpoint_buckets[endpoint] = TokenBucket(rate, capacity)
            return self._endpoint_buckets[endpoint]
    
    def _cleanup_old_buckets(self):
        """清理长时间未使用的桶"""
        now = time.monotonic()
        if now - self._last_cleanup < self.cleanup_interval:
            return
        
        with self._lock:
            self._last_cleanup = now
            # 简单策略：清空所有IP桶（它们会在需要时重新创建）
            # 生产环境可以使用更精细的LRU策略
            old_count = len(self._ip_buckets)
            self._ip_buckets.clear()
            if old_count > 0:
                logger.debug(f"清理了 {old_count} 个IP限流桶")
    
    def check(self, ip: str, endpoint: str = None) -> Tuple[bool, Optional[str]]:
        """
        检查请求是否被允许
        
        Args:
            ip: 客户端IP
            endpoint: 端点名称
        
        Returns:
            (是否允许, 拒绝原因)
        """
        # 定期清理
        self._cleanup_old_buckets()
        
        # 全局限流检查
        if not self.global_bucket.consume():
            return False, "服务繁忙，请稍后重试"
        
        # IP限流检查
        ip_bucket = self._get_ip_bucket(ip)
        if not ip_bucket.consume():
            wait_time = ip_bucket.get_wait_time()
            return False, f"请求过于频繁，请在 {wait_time:.1f} 秒后重试"
        
        # 端点限流检查
        if endpoint:
            endpoint_bucket = self._get_endpoint_bucket(endpoint)
            if endpoint_bucket and not endpoint_bucket.consume():
                return False, "该接口请求过于频繁"
        
        return True, None
    
    def get_stats(self) -> Dict:
        """获取限流统计信息"""
        return {
            'global_tokens': self.global_bucket.tokens,
            'ip_buckets_count': len(self._ip_buckets),
            'endpoint_buckets_count': len(self._endpoint_buckets),
        }


# 全局限流器实例
_rate_limiter: Optional[RateLimiter] = None


def get_rate_limiter() -> RateLimiter:
    """获取全局限流器实例"""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RateLimiter()
    return _rate_limiter


def init_rate_limiter(app: Flask, **kwargs) -> RateLimiter:
    """
    初始化并注册限流中间件
    
    Args:
        app: Flask应用实例
        **kwargs: 传递给RateLimiter的参数
    
    Returns:
        RateLimiter实例
    """
    global _rate_limiter
    _rate_limiter = RateLimiter(**kwargs)
    
    @app.before_request
    def rate_limit_middleware():
        # 获取客户端IP
        ip = request.headers.get('X-Forwarded-For', request.remote_addr)
        if ip and ',' in ip:
            ip = ip.split(',')[0].strip()
        
        # 获取端点
        endpoint = request.endpoint
        
        # 检查限流
        allowed, reason = _rate_limiter.check(ip, endpoint)
        
        if not allowed:
            logger.warning(f"请求被限流 | ip={ip} | endpoint={endpoint} | reason={reason}")
            return jsonify({
                'code': 429,
                'message': reason,
                'data': None,
            }), 429
        
        # 记录请求信息到上下文
        g.client_ip = ip
    
    logger.info("请求限流中间件已初始化")
    return _rate_limiter


def rate_limit(rate: float = None, capacity: float = None, key_func: Callable = None):
    """
    装饰器：为单个视图函数应用自定义限流
    
    Args:
        rate: 每秒请求数（默认使用全局配置）
        capacity: 最大突发数（默认使用全局配置）
        key_func: 自定义键生成函数，接收request返回字符串
    
    Example:
        @rate_limit(rate=1.0, capacity=5.0)
        def expensive_endpoint():
            ...
        
        @rate_limit(key_func=lambda r: r.headers.get('X-User-ID'))
        def user_specific_endpoint():
            ...
    """
    def decorator(f):
        # 为这个端点创建专用桶
        bucket_rate = rate or 10.0
        bucket_capacity = capacity or 30.0
        buckets: Dict[str, TokenBucket] = {}
        lock = threading.Lock()
        
        @wraps(f)
        def decorated(*args, **kwargs):
            # 确定限流键
            if key_func:
                key = key_func(request)
            else:
                key = request.headers.get('X-Forwarded-For', request.remote_addr)
                if key and ',' in key:
                    key = key.split(',')[0].strip()
            
            # 获取或创建桶
            with lock:
                if key not in buckets:
                    buckets[key] = TokenBucket(bucket_rate, bucket_capacity)
                bucket = buckets[key]
            
            # 检查限流
            if not bucket.consume():
                wait_time = bucket.get_wait_time()
                return jsonify({
                    'code': 429,
                    'message': f'请求过于频繁，请在 {wait_time:.1f} 秒后重试',
                    'data': None,
                }), 429
            
            return f(*args, **kwargs)
        
        return decorated
    return decorator
