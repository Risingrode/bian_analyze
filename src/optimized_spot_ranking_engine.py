"""
超高性能现货排行榜引擎
整合异步数据获取、缓存优化、增量计算等技术
"""

import asyncio
import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional, Any, TYPE_CHECKING
from datetime import datetime, timedelta
import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock
import json
import hashlib

if TYPE_CHECKING:
    from performance_monitor import PerformanceMonitor

from .binance_client_async import AsyncBinanceDataCollector
from .technical_analyzer_cached import CachedTechnicalAnalyzer, IncrementalTechnicalAnalyzer
from .advanced_scoring import AdvancedScoringEngine
from .error_handler import retry_on_failure, safe_execute, error_handler
from .data_validator import data_validator
from .data_cache import DataCache
from .alert_system import AlertSystem # 导入报警系统


class UltraFastSpotRankingEngine:
    """超高性能现货排行榜分析引擎"""
    
    def __init__(
        self,
        max_workers: int = 16,
        enable_async: bool = True,
        performance_monitor: Optional["PerformanceMonitor"] = None,
    ):
        self.max_workers = max_workers
        self.enable_async = enable_async
        self.logger = logging.getLogger(__name__)
        self.performance_monitor = performance_monitor
        
        # 异步数据收集器
        self.async_collector = None
        self.collector = None  # 同步收集器作为备选
        
        # 技术分析器
        self.technical_analyzer = IncrementalTechnicalAnalyzer()
        self.advanced_scorer = AdvancedScoringEngine()
        
        # 多层缓存系统
        self.data_cache = DataCache()
        self._kline_cache = {}  # K线数据缓存
        self._analysis_cache = {}  # 分析结果缓存
        self._cache_ttl = 300  # 5分钟缓存
        self._analysis_cache_ttl = 180  # 3分钟缓存
        
        # 并发控制
        self._semaphore = asyncio.Semaphore(max_workers) if enable_async else None
        self._thread_pool = ThreadPoolExecutor(max_workers=max_workers)
        self._cache_lock = Lock()
        
        # 进度追踪
        self.scan_progress = {
            'total': 0,
            'completed': 0,
            'failed': 0,
            'current': '',
            'start_time': None,
            'status': 'idle',
            'eta_seconds': 0,
            'performance': {
                'api_calls': 0,
                'cache_hits': 0,
                'cache_misses': 0,
                'analysis_time': 0,
                'avg_analysis_time': 0
            }
        }
        self._progress_lock = Lock()
        
        # 性能统计
        self.performance_stats = {
            'total_scans': 0,
            'total_analysis_time': 0,
            'avg_scan_time': 0,
            'cache_hit_rate': 0,
            'api_efficiency': 0,
            'symbols_per_second': 0
        }
        
        # 批量处理配置
        self.batch_size = 50  # 每批处理的币种数量
        self.analysis_batch_size = 20  # 每批分析的数量
        
        # 智能降级策略
        self.circuit_breaker = CircuitBreaker(failure_threshold=10, timeout=60)

        # 报警系统
        self.alert_configs = {
            "BTCUSDT": 0.6,  # BTC 5分钟上涨0.6%报警
            "ETHUSDT": 1.0,  # ETH 5分钟上涨1.0%报警
            "BNBUSDT": 0.8,  # BNB 5分钟上涨0.8%报警
        }
        self.alert_system = AlertSystem(self.alert_configs)

    def _record_metric(self, name: str, value: float, unit: str = "", tags: Optional[Dict[str, Any]] = None):
        """Send metrics to the optional performance monitor."""
        if not self.performance_monitor:
            return
        try:
            self.performance_monitor.record_metric(name, value, unit, tags or {})
        except Exception as exc:
            self.logger.debug(f"性能监控记录失败: {exc}")
        
    async def initialize(self):
        """初始化引擎"""
        if self.enable_async:
            self.async_collector = AsyncBinanceDataCollector(
                max_concurrent_requests=self.max_workers * 2
            )
            await self.async_collector._init_session()
            self.logger.info(f"✓ 异步引擎初始化完成，最大工作线程: {self.max_workers}")
        else:
            # 初始化同步收集器
            from binance_client import BinanceDataCollector
            self.collector = BinanceDataCollector()
            self.logger.info(f"✓ 同步引擎初始化完成，最大工作线程: {self.max_workers}")
    
    async def cleanup(self):
        """清理资源"""
        if self.async_collector:
            await self.async_collector.close()
        if self._thread_pool:
            self._thread_pool.shutdown(wait=True)
        self.logger.info("✓ 引擎资源清理完成")
    
    def update_progress(self, **kwargs):
        """更新扫描进度"""
        with self._progress_lock:
            self.scan_progress.update(kwargs)
            
            # 计算百分比
            if self.scan_progress['total'] > 0:
                self.scan_progress['percentage'] = (self.scan_progress['completed'] / self.scan_progress['total']) * 100
            else:
                self.scan_progress['percentage'] = 0
            
            # 计算ETA
            if (self.scan_progress['start_time'] and 
                self.scan_progress['completed'] > 0 and
                self.scan_progress['status'] == 'running'):
                elapsed = time.time() - self.scan_progress['start_time']
                rate = self.scan_progress['completed'] / elapsed
                remaining = (self.scan_progress['total'] - self.scan_progress['completed']) / rate if rate > 0 else 0
                self.scan_progress['eta_seconds'] = int(remaining)
    
    def get_progress(self) -> Dict:
        """获取当前进度"""
        with self._progress_lock:
            return self.scan_progress.copy()
    
    async def get_all_usdt_symbols(self, use_cache: bool = True) -> List[str]:
        """获取所有USDT交易对"""
        cache_key = "usdt_symbols"
        
        if use_cache:
            cached_symbols = self.data_cache.get("symbols", cache_key)
            if cached_symbols:
                self.logger.debug(f"交易对缓存命中，返回 {len(cached_symbols)} 个币种")
                return cached_symbols
        
        try:
            if self.enable_async and self.async_collector:
                symbols = await self.async_collector.get_all_usdt_symbols()
            else:
                symbols = await asyncio.get_event_loop().run_in_executor(
                    self._thread_pool, self.collector.get_all_usdt_symbols
                )
            
            # 缓存结果
            self.data_cache.set("symbols", cache_key, symbols, ttl=3600)  # 1小时缓存
            self.logger.info(f"✓ 获取到 {len(symbols)} 个USDT交易对")
            return symbols
            
        except Exception as e:
            self.logger.error(f"获取交易对失败: {e}")
            return []
    
    async def get_klines_data_batch(self, symbols: List[str], interval: str, 
                                   limit: int = 500) -> Dict[str, pd.DataFrame]:
        """批量获取K线数据"""
        results = {}
        uncached_symbols = []
        
        # 检查缓存
        for symbol in symbols:
            cache_key = f"kline:{symbol}:{interval}:{limit}"
            cached_df = self._kline_cache.get(cache_key)
            
            if cached_df is not None and self._is_cache_valid(cached_df):
                results[symbol] = cached_df['data']
                self.scan_progress['performance']['cache_hits'] += 1
            else:
                uncached_symbols.append(symbol)
                self.scan_progress['performance']['cache_misses'] += 1
        
        # 获取未缓存的数据
        if uncached_symbols:
            try:
                if self.enable_async and self.async_collector:
                    klines_data = await self.async_collector.get_klines_batch(
                        uncached_symbols, interval, limit
                    )
                else:
                    # 同步批量获取
                    klines_data = await self._get_klines_sync_batch(uncached_symbols, interval, limit)
                
                # 缓存结果
                for symbol, df in klines_data.items():
                    if df is not None and not df.empty:
                        cache_key = f"kline:{symbol}:{interval}:{limit}"
                        self._kline_cache[cache_key] = {
                            'data': df,
                            'timestamp': time.time()
                        }
                        results[symbol] = df
                        
                        # 更新API调用统计
                        self.scan_progress['performance']['api_calls'] += 1
                
                self.logger.debug(f"批量获取 {len(uncached_symbols)} 个币种K线数据完成")
                
            except Exception as e:
                self.logger.error(f"批量获取K线数据失败: {e}")
        
        return results
    
    async def _get_klines_sync_batch(self, symbols: List[str], interval: str, 
                                    limit: int) -> Dict[str, pd.DataFrame]:
        """同步批量获取K线数据"""
        def fetch_klines(symbol):
            try:
                return self.collector.get_klines(symbol, interval, limit)
            except Exception as e:
                self.logger.error(f"获取 {symbol} K线数据失败: {e}")
                return None
        
        # 使用线程池并发获取
        loop = asyncio.get_event_loop()
        tasks = [
            loop.run_in_executor(self._thread_pool, fetch_klines, symbol)
            for symbol in symbols
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        klines_data = {}
        for symbol, result in zip(symbols, results):
            if isinstance(result, Exception):
                self.logger.error(f"获取 {symbol} K线数据异常: {result}")
            elif result is not None:
                klines_data[symbol] = result
        
        return klines_data
    
    def _is_cache_valid(self, cached_item: Dict) -> bool:
        """检查缓存是否有效"""
        if 'timestamp' not in cached_item:
            return False
        
        age = time.time() - cached_item['timestamp']
        return age < self._cache_ttl
    
    async def analyze_symbol_batch(self, symbols_batch: List[str], klines_data: Dict[str, pd.DataFrame]) -> List[Dict]:
        """批量分析币种 - 优化版本"""
        # 一次性创建所有任务
        analysis_tasks = [
            self._analyze_symbol_async(symbol, klines_data[symbol])
            for symbol in symbols_batch
            if symbol in klines_data and klines_data[symbol] is not None
        ]
        
        # 使用 gather 并发执行所有任务，return_exceptions=True 避免单个失败影响整体
        results = await asyncio.gather(*analysis_tasks, return_exceptions=True)
        
        # 过滤异常和None结果
        valid_results = []
        failed_count = 0
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                self.logger.error(f"分析失败: {result}")
                failed_count += 1
            elif result is not None:
                valid_results.append(result)
        
        if failed_count > 0:
            self.update_progress(failed=self.scan_progress['failed'] + failed_count)
        
        return valid_results
    
    async def _analyze_symbol_async(self, symbol: str, klines_df: pd.DataFrame) -> Optional[Dict]:
        """异步分析单个币种"""
        try:
            # 检查分析缓存
            cache_key = f"analysis:{symbol}"
            cached_analysis = self._analysis_cache.get(cache_key)
            
            if cached_analysis and self._is_cache_valid(cached_analysis):
                self.logger.debug(f"分析缓存命中: {symbol}")
                return cached_analysis['data']
            
            # 更新进度
            self.update_progress(current=symbol)
            
            # 执行技术分析
            start_time = time.time()
            
            # 多时间框架分析
            timeframes = ['1h', '4h', '1d']
            multi_timeframe_analysis = {}
            
            for tf in timeframes:
                if tf == '1h':  # 当前数据
                    tf_df = klines_df
                else:
                    # 需要获取其他时间框架的数据
                    tf_df = await self._get_cached_klines_for_timeframe(symbol, tf)
                    if tf_df is None:
                        continue
                
                # 检查并触发报警
                if tf == '1h': # 只在最小时间框架 (5分钟) 上检查报警
                    self.alert_system.check_and_trigger_alerts(symbol, tf_df)
                
                # 技术分析
                technical_data = self.technical_analyzer.analyze_technical_indicators(
                    symbol, tf, tf_df
                )
                
                # 获取最新指标值
                latest_indicators = self.technical_analyzer.get_latest_indicators(
                    symbol, tf, tf_df
                )
                
                multi_timeframe_analysis[tf] = {
                    'df': tf_df, # 存储原始DataFrame
                    'technical': technical_data,
                    'latest': latest_indicators
                }
            
            # 高级评分
            klines_1h_df = multi_timeframe_analysis.get('1h', {'df': pd.DataFrame()}).get('df')
            klines_4h_df = multi_timeframe_analysis.get('4h', {'df': pd.DataFrame()}).get('df')
            klines_1d_df = multi_timeframe_analysis.get('1d', {'df': pd.DataFrame()}).get('df')
            
            tech_1h = multi_timeframe_analysis.get('1h', {}).get('technical', {})
            tech_4h = multi_timeframe_analysis.get('4h', {}).get('technical', {})
            tech_1d = multi_timeframe_analysis.get('1d', {}).get('technical', {})
            
            # ticker_24h 数据在此上下文不可用，使用空字典作为占位符
            ticker_24h = {}
            
            score_result = self.advanced_scorer.calculate_comprehensive_score(
                symbol, klines_1h_df, klines_4h_df, klines_1d_df, 
                tech_1h, tech_4h, tech_1d, ticker_24h
            )
            
            # 生成交易信号
            trading_signals = self.technical_analyzer.generate_trading_signals(
                symbol, '1h', klines_df
            )
            
            analysis_time = time.time() - start_time
            
            # 构建结果
            result = {
                'symbol': symbol,
                'score': score_result['score'],
                'score_breakdown': score_result['breakdown'],
                'technical_signals': trading_signals,
                'multi_timeframe': multi_timeframe_analysis,
                'analysis_time': analysis_time,
                'timestamp': datetime.now()
            }
            
            # 缓存分析结果
            self._analysis_cache[cache_key] = {
                'data': result,
                'timestamp': time.time()
            }
            
            # 更新性能统计
            self.update_progress(
                completed=self.scan_progress['completed'] + 1,
                performance={
                    **self.scan_progress['performance'],
                    'analysis_time': self.scan_progress['performance']['analysis_time'] + analysis_time,
                    'avg_analysis_time': (self.scan_progress['performance']['analysis_time'] + analysis_time) / 
                                       max(self.scan_progress['completed'], 1)
                }
            )
            
            return result
            
        except Exception as e:
            self.logger.error(f"分析币种 {symbol} 失败: {e}")
            self.update_progress(failed=self.scan_progress['failed'] + 1)
            return None
    
    async def _get_cached_klines_for_timeframe(self, symbol: str, interval: str) -> Optional[pd.DataFrame]:
        """获取指定时间框架的K线数据（带缓存）"""
        cache_key = f"kline:{symbol}:{interval}:500"
        
        # 检查内存缓存
        cached_item = self._kline_cache.get(cache_key)
        if cached_item and self._is_cache_valid(cached_item):
            return cached_item['data']
        
        # 异步获取数据
        try:
            if self.enable_async and self.async_collector:
                klines_data = await self.async_collector.get_klines_batch([symbol], interval, 500)
                df = klines_data.get(symbol)
            else:
                # 同步获取
                loop = asyncio.get_event_loop()
                df = await loop.run_in_executor(
                    self._thread_pool, 
                    self.collector.get_klines, 
                    symbol, interval, 500
                )
            
            if df is not None and not df.empty:
                # 缓存结果
                self._kline_cache[cache_key] = {
                    'data': df,
                    'timestamp': time.time()
                }
                return df
            
        except Exception as e:
            self.logger.error(f"获取 {symbol} {interval} K线数据失败: {e}")
        
        return None
    
    async def scan_rankings_optimized(self, limit: int = 50) -> List[Dict]:
        """
        优化的排行榜扫描
        
        Args:
            limit: 返回前N个币种
        
        Returns:
            排序后的币种分析结果
        """
        self.logger.info(f"🚀 启动优化排行榜扫描，目标: {limit} 个币种")
        
        # 重置进度
        self.update_progress(
            total=limit,
            completed=0,
            failed=0,
            current='',
            start_time=time.time(),
            status='running',
            performance={
                'api_calls': 0,
                'cache_hits': 0,
                'cache_misses': 0,
                'analysis_time': 0,
                'avg_analysis_time': 0
            }
        )
        
        # 获取所有USDT交易对
        all_symbols = await self.get_all_usdt_symbols()
        if not all_symbols:
            self.logger.error("无法获取交易对列表")
            return []
        
        # 限制扫描数量
        symbols_to_scan = all_symbols[:limit * 2]  # 扫描更多，以便后续筛选
        
        self.logger.info(f"📊 准备扫描 {len(symbols_to_scan)} 个币种")
        
        try:
            # 批量获取K线数据
            klines_start = time.time()
            klines_data = await self.get_klines_data_batch(symbols_to_scan, '1h', 500)
            klines_time = time.time() - klines_start
            
            self.logger.info(f"⏱️ K线数据获取耗时: {klines_time:.2f}秒，成功获取 {len(klines_data)} 个币种")
            self._record_metric(
                'engine.klines_fetch_seconds',
                klines_time,
                'seconds',
                {'symbols': len(klines_data)}
            )
            
            # 分批分析
            all_results = []
            batch_size = self.analysis_batch_size
            
            analysis_start = time.time()
            
            for i in range(0, len(list(klines_data.keys())), batch_size):
                batch_symbols = list(klines_data.keys())[i:i + batch_size]
                self.logger.debug(f"分析批次 {i//batch_size + 1}: {len(batch_symbols)} 个币种")
                
                # 批量分析
                batch_results = await self.analyze_symbol_batch(batch_symbols, klines_data)
                all_results.extend(batch_results)
                
                # 更新进度
                self.update_progress(
                    completed=len(all_results),
                    total=min(limit, len(symbols_to_scan))
                )
            
            analysis_time = time.time() - analysis_start
            self._record_metric(
                'engine.analysis_seconds',
                analysis_time,
                'seconds',
                {'batches': max(1, len(klines_data) // max(batch_size, 1))}
            )
            
            # 排序并返回前N个
            all_results.sort(key=lambda x: x.get('score', 0), reverse=True)
            top_results = all_results[:limit]
            
            # 更新最终进度
            self.update_progress(
                status='completed',
                completed=len(top_results),
                total=len(top_results)
            )
            
            # 更新性能统计
            total_time = time.time() - self.scan_progress['start_time']
            self._update_performance_stats(total_time, len(top_results))
            self._record_metric(
                'engine.total_scan_seconds',
                total_time,
                'seconds',
                {'limit': limit, 'results': len(top_results)}
            )
            
            self.logger.info(
                f"✅ 排行榜扫描完成！"
                f"总耗时: {total_time:.2f}秒, "
                f"分析币种: {len(all_results)}, "
                f"K线获取: {klines_time:.2f}秒, "
                f"分析耗时: {analysis_time:.2f}秒"
            )
            
            # 记录详细性能统计
            perf_stats = self.get_performance_stats()
            self.logger.info(f"📈 性能统计: {perf_stats}")
            
            return top_results
            
        except Exception as e:
            self.logger.error(f"排行榜扫描失败: {e}")
            self.update_progress(status='failed')
            return []
    
    def _update_performance_stats(self, total_time: float, result_count: int):
        """更新性能统计"""
        perf = self.performance_stats
        
        # 基础统计
        perf['total_scans'] += 1
        perf['total_analysis_time'] += total_time
        perf['avg_scan_time'] = perf['total_analysis_time'] / perf['total_scans']
        perf['symbols_per_second'] = result_count / total_time if total_time > 0 else 0
        
        # 缓存命中率
        cache_hits = self.scan_progress['performance']['cache_hits']
        cache_misses = self.scan_progress['performance']['cache_misses']
        total_cache_requests = cache_hits + cache_misses
        
        if total_cache_requests > 0:
            perf['cache_hit_rate'] = (cache_hits / total_cache_requests) * 100
        
        # API效率
        api_calls = self.scan_progress['performance']['api_calls']
        perf['api_efficiency'] = result_count / api_calls if api_calls > 0 else 0

        # 记录关键指标
        self._record_metric('engine.cache_hit_rate', perf.get('cache_hit_rate', 0), 'percent')
        self._record_metric('engine.symbols_per_second', perf.get('symbols_per_second', 0), 'ops')
        self._record_metric('engine.api_efficiency', perf.get('api_efficiency', 0), 'ratio')
    
    def get_performance_stats(self) -> Dict:
        """获取性能统计"""
        base_stats = self.performance_stats.copy()
        
        # 添加详细统计
        base_stats['current_scan'] = {
            'cache_hit_rate': round(self.scan_progress['performance']['cache_hits'] / 
                                  max(self.scan_progress['performance']['cache_hits'] + 
                                      self.scan_progress['performance']['cache_misses'], 1) * 100, 2),
            'api_calls': self.scan_progress['performance']['api_calls'],
            'avg_analysis_time': round(self.scan_progress['performance']['avg_analysis_time'], 3),
            'cache_hits': self.scan_progress['performance']['cache_hits'],
            'cache_misses': self.scan_progress['performance']['cache_misses']
        }
        
        # 技术分析器统计
        analyzer_stats = self.technical_analyzer.get_cache_stats()
        base_stats['technical_analyzer'] = analyzer_stats
        
        # 异步收集器统计
        if self.async_collector:
            collector_stats = self.async_collector.get_performance_stats()
            base_stats['data_collector'] = collector_stats
        
        return base_stats
    
    def get_system_status(self) -> Dict:
        """获取系统状态"""
        return {
            'engine_status': self.scan_progress['status'],
            'progress_percentage': self.scan_progress.get('percentage', 0),
            'eta_seconds': self.scan_progress.get('eta_seconds', 0),
            'performance_stats': self.get_performance_stats(),
            'cache_stats': {
                'kline_cache_size': len(self._kline_cache),
                'analysis_cache_size': len(self._analysis_cache),
                'data_cache_stats': 'connected' if self.data_cache else 'disconnected'
            },
            'resource_usage': {
                'thread_pool_workers': self.max_workers,
                'async_enabled': self.enable_async,
                'semaphore_limit': self.max_workers if self._semaphore else 0
            }
        }


class CircuitBreaker:
    """熔断器 - 防止系统过载"""
    
    def __init__(self, failure_threshold: int = 10, timeout: int = 60):
        self.failure_threshold = failure_threshold
        self.timeout = timeout
        self.failure_count = 0
        self.last_failure_time = 0
        self.state = 'closed'  # closed, open, half-open
        self._lock = Lock()
    
    def can_execute(self) -> bool:
        """检查是否可以执行"""
        with self._lock:
            if self.state == 'closed':
                return True
            elif self.state == 'open':
                # 检查是否超时
                if time.time() - self.last_failure_time > self.timeout:
                    self.state = 'half-open'
                    return True
                return False
            else:  # half-open
                return True
    
    def record_success(self):
        """记录成功"""
        with self._lock:
            self.failure_count = 0
            self.state = 'closed'
    
    def record_failure(self):
        """记录失败"""
        with self._lock:
            self.failure_count += 1
            self.last_failure_time = time.time()
            
            if self.failure_count >= self.failure_threshold:
                self.state = 'open'


# 使用示例和测试
async def test_ultra_fast_engine():
    """测试超高性能引擎"""
    import logging
    
    # 设置日志
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # 创建引擎
    engine = UltraFastSpotRankingEngine(max_workers=16, enable_async=True)
    
    try:
        # 初始化
        await engine.initialize()
        
        # 运行扫描
        start_time = time.time()
        results = await engine.scan_rankings_optimized(limit=20)  # 测试20个币种
        total_time = time.time() - start_time
        
        # 输出结果
        print(f"\n{'='*60}")
        print(f"🏆 排行榜扫描结果")
        print(f"{'='*60}")
        print(f"扫描耗时: {total_time:.2f}秒")
        print(f"成功分析: {len(results)} 个币种")
        print(f"平均速度: {len(results)/total_time:.2f} 币种/秒")
        
        # 显示前10名
        print(f"\n📊 前10名币种:")
        for i, result in enumerate(results[:10], 1):
            print(f"{i:2d}. {result['symbol']:<10} 评分: {result['score']:.1f}")
        
        # 性能统计
        perf_stats = engine.get_performance_stats()
        print(f"\n📈 性能统计:")
        print(f"缓存命中率: {perf_stats['cache_hit_rate']:.1f}%")
        print(f"API效率: {perf_stats['api_efficiency']:.2f} 币种/API调用")
        print(f"平均扫描时间: {perf_stats['avg_scan_time']:.2f}秒")
        print(f"币种处理速度: {perf_stats['symbols_per_second']:.2f} 币种/秒")
        
        # 系统状态
        system_status = engine.get_system_status()
        print(f"\n🔧 系统状态:")
        print(f"引擎状态: {system_status['engine_status']}")
        print(f"进度: {system_status['progress_percentage']:.1f}%")
        print(f"K线缓存: {system_status['cache_stats']['kline_cache_size']} 条")
        print(f"分析缓存: {system_status['cache_stats']['analysis_cache_size']} 条")
        
        return results
        
    finally:
        # 清理资源
        await engine.cleanup()


if __name__ == "__main__":
    # 运行测试
    asyncio.run(test_ultra_fast_engine())
