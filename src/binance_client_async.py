"""
异步币安数据收集器
使用aiohttp实现高性能异步API调用
"""

import asyncio
import aiohttp
import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
import logging
import time
from collections import defaultdict
import hashlib
import json

from binance.client import Client
from binance.exceptions import BinanceAPIException


class AsyncBinanceDataCollector:
    """高性能异步币安数据收集器"""
    
    def __init__(self, api_key: str = None, api_secret: str = None, 
                 max_concurrent_requests: int = 20, timeout: int = 30):
        self.api_key = api_key
        self.api_secret = api_secret
        self.max_concurrent_requests = max_concurrent_requests
        self.timeout = timeout
        self.logger = logging.getLogger(__name__)
        
        # 会话配置
        self.session = None
        self.connector = None
        
        # 限流控制
        self.request_semaphore = asyncio.Semaphore(max_concurrent_requests)
        self.rate_limiter = RateLimiter(requests_per_minute=1200, requests_per_second=20)
        
        # 缓存机制
        self.cache = AsyncDataCache(ttl=300)  # 5分钟缓存
        self.symbol_cache = {}  # 交易对信息缓存
        self.symbol_cache_ttl = 3600  # 1小时
        
        # 性能统计
        self.stats = {
            'api_calls': 0,
            'cache_hits': 0,
            'cache_misses': 0,
            'total_latency': 0,
            'error_count': 0
        }
        
        # Binance API配置
        self.base_url = "https://api.binance.com"
        self.exchange_info_url = f"{self.base_url}/api/v3/exchangeInfo"
        self.klines_url = f"{self.base_url}/api/v3/klines"
        self.ticker_url = f"{self.base_url}/api/v3/ticker/24hr"
        self.depth_url = f"{self.base_url}/api/v3/depth"
        
    async def __aenter__(self):
        """异步上下文管理器入口"""
        await self._init_session()
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """异步上下文管理器出口"""
        await self.close()
        
    async def _init_session(self):
        """初始化aiohttp会话"""
        if self.session is None:
            self.connector = aiohttp.TCPConnector(
                limit=self.max_concurrent_requests,
                limit_per_host=self.max_concurrent_requests,
                ttl_dns_cache=300,
                use_dns_cache=True,
                keepalive_timeout=30
            )
            
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            self.session = aiohttp.ClientSession(
                connector=self.connector,
                timeout=timeout,
                headers={
                    'User-Agent': 'AsyncBinanceCollector/1.0',
                    'X-MBX-APIKEY': self.api_key or ''
                }
            )
            self.logger.info(f"✓ 异步会话初始化完成，最大并发请求: {self.max_concurrent_requests}")
    
    async def close(self):
        """关闭会话"""
        if self.session:
            await self.session.close()
        if self.connector:
            await self.connector.close()
        self.logger.info("✓ 异步会话已关闭")
    
    async def get_exchange_info(self, use_cache: bool = True) -> Dict:
        """获取交易所信息"""
        cache_key = "exchange_info"
        
        # 检查缓存
        if use_cache:
            cached_data = await self.cache.get(cache_key)
            if cached_data:
                self.stats['cache_hits'] += 1
                return cached_data
        
        async with self.request_semaphore:
            await self.rate_limiter.acquire()
            
            try:
                start_time = time.time()
                async with self.session.get(self.exchange_info_url) as response:
                    data = await response.json()
                    
                    # 缓存结果
                    await self.cache.set(cache_key, data, ttl=self.symbol_cache_ttl)
                    
                    # 更新统计
                    self.stats['api_calls'] += 1
                    self.stats['cache_misses'] += 1
                    self.stats['total_latency'] += time.time() - start_time
                    
                    return data
                    
            except Exception as e:
                self.stats['error_count'] += 1
                self.logger.error(f"获取交易所信息失败: {e}")
                raise
    
    async def get_all_usdt_symbols(self, use_cache: bool = True) -> List[str]:
        """获取所有USDT交易对"""
        cache_key = "usdt_symbols"
        
        # 检查缓存
        if use_cache:
            cached_data = await self.cache.get(cache_key)
            if cached_data:
                self.stats['cache_hits'] += 1
                return cached_data
        
        # 获取交易所信息
        exchange_info = await self.get_exchange_info(use_cache)
        
        symbols = []
        for symbol_info in exchange_info['symbols']:
            symbol = symbol_info['symbol']
            # 只获取USDT交易对且状态为TRADING的
            if (symbol.endswith('USDT') and 
                symbol_info['status'] == 'TRADING' and
                not any(x in symbol for x in ['UP', 'DOWN', 'BULL', 'BEAR', '3L', '3S'])):
                symbols.append(symbol)
        
        # 缓存结果
        await self.cache.set(cache_key, symbols, ttl=self.symbol_cache_ttl)
        self.stats['cache_misses'] += 1
        
        return symbols
    
    async def get_klines_batch(self, symbols: List[str], interval: str, 
                              limit: int = 500) -> Dict[str, pd.DataFrame]:
        """批量获取K线数据"""
        # 分批处理，避免一次性请求过多
        batch_size = 100
        results = {}
        
        # 创建所有任务
        tasks = []
        for i in range(0, len(symbols), batch_size):
            batch_symbols = symbols[i:i + batch_size]
            for symbol in batch_symbols:
                task = asyncio.create_task(
                    self._get_klines_single(symbol, interval, limit)
                )
                tasks.append((symbol, task))
        
        # 等待所有任务完成
        for symbol, task in tasks:
            try:
                df = await task
                if df is not None:
                    results[symbol] = df
            except Exception as e:
                self.logger.error(f"获取 {symbol} K线数据失败: {e}")
        
        return results
    
    async def _get_klines_single(self, symbol: str, interval: str, 
                                limit: int = 500) -> Optional[pd.DataFrame]:
        """获取单个币种的K线数据"""
        cache_key = f"klines:{symbol}:{interval}:{limit}"
        
        # 检查缓存
        cached_df = await self.cache.get(cache_key)
        if cached_df is not None:
            self.stats['cache_hits'] += 1
            return cached_df
        
        async with self.request_semaphore:
            await self.rate_limiter.acquire()
            
            try:
                start_time = time.time()
                params = {
                    'symbol': symbol,
                    'interval': interval,
                    'limit': limit
                }
                
                async with self.session.get(self.klines_url, params=params) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        raise BinanceAPIException(response, response.status, error_text)
                    
                    data = await response.json()
                    
                    # 转换为DataFrame
                    df = self._klines_to_dataframe(data)
                    
                    # 缓存结果
                    await self.cache.set(cache_key, df)
                    
                    # 更新统计
                    self.stats['api_calls'] += 1
                    self.stats['cache_misses'] += 1
                    self.stats['total_latency'] += time.time() - start_time
                    
                    return df
                    
            except Exception as e:
                self.stats['error_count'] += 1
                self.logger.error(f"获取 {symbol} K线数据失败: {e}")
                return None
    
    def _klines_to_dataframe(self, klines_data: List) -> pd.DataFrame:
        """将K线数据转换为DataFrame"""
        if not klines_data:
            return pd.DataFrame()
        
        df = pd.DataFrame(klines_data, columns=[
            'open_time', 'open', 'high', 'low', 'close', 'volume',
            'close_time', 'quote_volume', 'trades', 'taker_buy_base',
            'taker_buy_quote', 'ignore'
        ])
        
        # 转换数据类型
        df['open_time'] = pd.to_datetime(df['open_time'], unit='ms')
        df['close_time'] = pd.to_datetime(df['close_time'], unit='ms')
        
        numeric_columns = ['open', 'high', 'low', 'close', 'volume', 
                          'quote_volume', 'trades', 'taker_buy_base', 'taker_buy_quote']
        for col in numeric_columns:
            df[col] = pd.to_numeric(df[col], errors='coerce')
        
        # 设置索引
        df.set_index('open_time', inplace=True)
        df.sort_index(inplace=True)
        
        return df
    
    async def get_24hr_ticker_batch(self, symbols: List[str]) -> Dict[str, Dict]:
        """批量获取24小时ticker数据"""
        # 分批处理
        batch_size = 100
        results = {}
        
        tasks = []
        for i in range(0, len(symbols), batch_size):
            batch_symbols = symbols[i:i + batch_size]
            task = asyncio.create_task(
                self._get_24hr_ticker_single(batch_symbols)
            )
            tasks.append(task)
        
        # 等待所有任务完成
        for task in tasks:
            try:
                batch_results = await task
                results.update(batch_results)
            except Exception as e:
                self.logger.error(f"批量获取ticker数据失败: {e}")
        
        return results
    
    async def _get_24hr_ticker_single(self, symbols: List[str]) -> Dict[str, Dict]:
        """获取一批币种的ticker数据"""
        async with self.request_semaphore:
            await self.rate_limiter.acquire()
            
            try:
                start_time = time.time()
                # 币安支持批量查询，symbols参数用JSON数组格式
                params = {
                    'symbols': json.dumps(symbols)
                }
                
                async with self.session.get(self.ticker_url, params=params) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        raise BinanceAPIException(response, response.status, error_text)
                    
                    data = await response.json()
                    
                    # 转换为字典格式
                    result = {}
                    for ticker in data:
                        symbol = ticker['symbol']
                        result[symbol] = ticker
                    
                    # 更新统计
                    self.stats['api_calls'] += 1
                    self.stats['total_latency'] += time.time() - start_time
                    
                    return result
                    
            except Exception as e:
                self.stats['error_count'] += 1
                self.logger.error(f"获取ticker数据失败 {symbols}: {e}")
                return {}
    
    async def get_order_book_batch(self, symbols: List[str], limit: int = 100) -> Dict[str, Dict]:
        """批量获取订单簿数据"""
        # 分批处理
        batch_size = 50
        results = {}
        
        tasks = []
        for i in range(0, len(symbols), batch_size):
            batch_symbols = symbols[i:i + batch_size]
            for symbol in batch_symbols:
                task = asyncio.create_task(
                    self._get_order_book_single(symbol, limit)
                )
                tasks.append((symbol, task))
        
        # 等待所有任务完成
        for symbol, task in tasks:
            try:
                order_book = await task
                if order_book:
                    results[symbol] = order_book
            except Exception as e:
                self.logger.error(f"获取 {symbol} 订单簿数据失败: {e}")
        
        return results
    
    async def _get_order_book_single(self, symbol: str, limit: int = 100) -> Optional[Dict]:
        """获取单个币种的订单簿数据"""
        async with self.request_semaphore:
            await self.rate_limiter.acquire()
            
            try:
                start_time = time.time()
                params = {
                    'symbol': symbol,
                    'limit': limit
                }
                
                async with self.session.get(self.depth_url, params=params) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        raise BinanceAPIException(response, response.status, error_text)
                    
                    data = await response.json()
                    
                    # 更新统计
                    self.stats['api_calls'] += 1
                    self.stats['total_latency'] += time.time() - start_time
                    
                    return data
                    
            except Exception as e:
                self.stats['error_count'] += 1
                self.logger.error(f"获取 {symbol} 订单簿数据失败: {e}")
                return None
    
    def get_performance_stats(self) -> Dict:
        """获取性能统计"""
        total_requests = self.stats['api_calls']
        avg_latency = (self.stats['total_latency'] / total_requests 
                      if total_requests > 0 else 0)
        
        cache_hit_rate = (self.stats['cache_hits'] / 
                         (self.stats['cache_hits'] + self.stats['cache_misses']) * 100
                         if (self.stats['cache_hits'] + self.stats['cache_misses']) > 0 else 0)
        
        return {
            'total_api_calls': total_requests,
            'cache_hit_rate': round(cache_hit_rate, 2),
            'cache_hits': self.stats['cache_hits'],
            'cache_misses': self.stats['cache_misses'],
            'average_latency_ms': round(avg_latency * 1000, 2),
            'error_count': self.stats['error_count'],
            'error_rate': round(self.stats['error_count'] / max(total_requests, 1) * 100, 2)
        }


class RateLimiter:
    """异步限流器"""
    
    def __init__(self, requests_per_minute: int = 1200, requests_per_second: int = 20):
        self.requests_per_minute = requests_per_minute
        self.requests_per_second = requests_per_second
        self.minute_bucket = AsyncTokenBucket(requests_per_minute, 60)
        self.second_bucket = AsyncTokenBucket(requests_per_second, 1)
    
    async def acquire(self):
        """获取请求令牌"""
        await self.minute_bucket.acquire()
        await self.second_bucket.acquire()


class AsyncTokenBucket:
    """异步令牌桶算法"""
    
    def __init__(self, capacity: int, refill_period: int):
        self.capacity = capacity
        self.tokens = capacity
        self.refill_period = refill_period
        self.last_refill = time.time()
        self.lock = asyncio.Lock()
    
    async def acquire(self):
        """获取一个令牌"""
        async with self.lock:
            await self._refill()
            
            if self.tokens >= 1:
                self.tokens -= 1
                return
            
            # 等待令牌补充
            wait_time = (1 - self.tokens) * (self.refill_period / self.capacity)
            await asyncio.sleep(wait_time)
            self.tokens -= 1
    
    async def _refill(self):
        """补充令牌"""
        now = time.time()
        elapsed = now - self.last_refill
        
        if elapsed >= self.refill_period:
            self.tokens = self.capacity
            self.last_refill = now
        else:
            # 按比例补充
            refill_tokens = (elapsed / self.refill_period) * self.capacity
            self.tokens = min(self.capacity, self.tokens + refill_tokens)


class AsyncDataCache:
    """异步数据缓存"""
    
    def __init__(self, ttl: int = 300):
        self.cache = {}
        self.timestamps = {}
        self.ttl = ttl
        self.lock = asyncio.Lock()
    
    async def get(self, key: str) -> Optional[Dict]:
        """获取缓存数据"""
        async with self.lock:
            if key in self.cache:
                if time.time() - self.timestamps[key] < self.ttl:
                    return self.cache[key]
                else:
                    # 过期，删除
                    del self.cache[key]
                    del self.timestamps[key]
            return None
    
    async def set(self, key: str, value: Dict, ttl: int = None):
        """设置缓存数据"""
        ttl = ttl or self.ttl
        async with self.lock:
            self.cache[key] = value
            self.timestamps[key] = time.time()
    
    async def clear(self):
        """清空缓存"""
        async with self.lock:
            self.cache.clear()
            self.timestamps.clear()


# 使用示例和测试代码
async def test_async_collector():
    """测试异步收集器"""
    async with AsyncBinanceDataCollector() as collector:
        # 获取所有USDT交易对
        symbols = await collector.get_all_usdt_symbols()
        print(f"找到 {len(symbols)} 个USDT交易对")
        
        # 测试批量获取K线数据
        test_symbols = symbols[:10]  # 先测试10个
        start_time = time.time()
        
        klines_data = await collector.get_klines_batch(test_symbols, '1h', 100)
        elapsed = time.time() - start_time
        
        print(f"批量获取 {len(test_symbols)} 个币种K线数据耗时: {elapsed:.2f}秒")
        print(f"成功获取: {len(klines_data)} 个币种")
        
        # 获取性能统计
        stats = collector.get_performance_stats()
        print(f"性能统计: {stats}")


if __name__ == "__main__":
    # 运行测试
    asyncio.run(test_async_collector())