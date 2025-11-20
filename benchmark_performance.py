#!/usr/bin/env python3
"""
性能基准测试脚本
对比优化前后的性能差异
"""

import asyncio
import time
import logging
import pandas as pd
import numpy as np
from datetime import datetime
from typing import Dict, List

# 设置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class PerformanceBenchmark:
    """性能基准测试"""
    
    def __init__(self):
        self.results = {}
    
    async def benchmark_async_data_collection(self, symbol_count: int = 50):
        """测试异步数据收集性能"""
        from src.binance_client_async import AsyncBinanceDataCollector
        
        logger.info(f"🔬 测试异步数据收集 ({symbol_count}个币种)...")
        
        async with AsyncBinanceDataCollector(max_concurrent_requests=30) as collector:
            # 获取交易对
            symbols = await collector.get_all_usdt_symbols()
            test_symbols = symbols[:symbol_count]
            
            # 测试批量获取
            start_time = time.time()
            klines_data = await collector.get_klines_batch(test_symbols, '1h', 500)
            elapsed = time.time() - start_time
            
            success_count = len(klines_data)
            
            self.results['async_data_collection'] = {
                'symbols_requested': symbol_count,
                'symbols_received': success_count,
                'elapsed_seconds': elapsed,
                'symbols_per_second': success_count / elapsed if elapsed > 0 else 0,
                'avg_time_per_symbol_ms': (elapsed / success_count * 1000) if success_count > 0 else 0
            }
            
            logger.info(f"✓ 异步数据收集: {elapsed:.2f}秒, {success_count}个币种, {success_count/elapsed:.2f}币种/秒")
    
    async def benchmark_technical_analysis(self, iterations: int = 100):
        """测试技术分析性能"""
        from src.technical_analyzer_cached import CachedTechnicalAnalyzer, IncrementalTechnicalAnalyzer
        
        logger.info(f"🔬 测试技术分析性能 ({iterations}次迭代)...")
        
        # 生成测试数据
        dates = pd.date_range(start='2023-01-01', periods=1000, freq='1h')
        test_df = pd.DataFrame({
            'open': np.random.randn(1000) * 100 + 50000,
            'high': np.random.randn(1000) * 100 + 50100,
            'low': np.random.randn(1000) * 100 + 49900,
            'close': np.random.randn(1000) * 100 + 50050,
            'volume': np.random.randint(1000, 10000, 1000)
        }, index=dates)
        
        # 测试缓存版本
        cached_analyzer = CachedTechnicalAnalyzer()
        
        start_time = time.time()
        for _ in range(iterations):
            cached_analyzer.analyze_technical_indicators("BTCUSDT", "1h", test_df)
        cached_elapsed = time.time() - start_time
        
        # 测试增量版本
        incremental_analyzer = IncrementalTechnicalAnalyzer()
        
        start_time = time.time()
        chunk_size = 100
        for i in range(0, len(test_df), chunk_size):
            chunk = test_df.iloc[i:i+chunk_size]
            incremental_analyzer.analyze_technical_indicators("BTCUSDT", "1h", chunk)
        incremental_elapsed = time.time() - start_time
        
        self.results['technical_analysis'] = {
            'iterations': iterations,
            'cached_elapsed_seconds': cached_elapsed,
            'cached_avg_ms': (cached_elapsed / iterations * 1000),
            'incremental_elapsed_seconds': incremental_elapsed,
            'speedup_factor': cached_elapsed / incremental_elapsed if incremental_elapsed > 0 else 0,
            'cache_stats': cached_analyzer.get_cache_stats()
        }
        
        logger.info(f"✓ 缓存版本: {cached_elapsed:.2f}秒, 平均{cached_elapsed/iterations*1000:.2f}ms/次")
        logger.info(f"✓ 增量版本: {incremental_elapsed:.2f}秒, 提速{cached_elapsed/incremental_elapsed:.1f}x")
    
    async def benchmark_database_operations(self, record_count: int = 10000):
        """测试数据库操作性能"""
        from src.optimized_database import OptimizedDatabaseManager
        
        logger.info(f"🔬 测试数据库操作 ({record_count}条记录)...")
        
        db_manager = OptimizedDatabaseManager("data/benchmark.db", max_connections=20)
        
        try:
            # 生成测试数据
            base_time = int(datetime.now().timestamp() * 1000)
            test_klines = []
            
            for i in range(record_count):
                test_klines.append({
                    'market': 'binance',
                    'symbol': f'TEST{i%100}USDT',
                    'interval': '1h',
                    'ts': base_time + i * 3600000,
                    'close_time': base_time + (i + 1) * 3600000 - 1,
                    'open': 50000 + i * 10,
                    'high': 50100 + i * 10,
                    'low': 49900 + i * 10,
                    'close': 50050 + i * 10,
                    'volume': 1000 + i,
                    'quote_volume': 50000000 + i * 1000,
                    'trades': 1000 + i,
                    'taker_buy_base': 500 + i,
                    'taker_buy_quote': 25000000 + i
                })
            
            # 测试批量插入
            start_time = time.time()
            inserted = db_manager.batch_insert_klines(test_klines)
            insert_elapsed = time.time() - start_time
            
            # 测试查询
            start_time = time.time()
            for i in range(100):
                db_manager.get_klines(f'TEST{i}USDT', '1h', limit=100)
            query_elapsed = time.time() - start_time
            
            self.results['database_operations'] = {
                'records_inserted': inserted,
                'insert_elapsed_seconds': insert_elapsed,
                'insert_rate_per_second': inserted / insert_elapsed if insert_elapsed > 0 else 0,
                'query_count': 100,
                'query_elapsed_seconds': query_elapsed,
                'avg_query_ms': (query_elapsed / 100 * 1000),
                'db_stats': db_manager.get_database_stats()
            }
            
            logger.info(f"✓ 插入: {inserted}条记录, {insert_elapsed:.2f}秒, {inserted/insert_elapsed:.0f}条/秒")
            logger.info(f"✓ 查询: 100次, {query_elapsed:.2f}秒, 平均{query_elapsed/100*1000:.2f}ms/次")
            
        finally:
            db_manager.close()
    
    async def benchmark_memory_optimization(self):
        """测试内存优化性能"""
        from src.memory_optimizer import MemoryOptimizer
        
        logger.info("🔬 测试内存优化...")
        
        optimizer = MemoryOptimizer(max_memory_mb=1024)
        
        # 创建大型DataFrame
        dates = pd.date_range(start='2023-01-01', periods=50000, freq='1min')
        large_df = pd.DataFrame({
            'timestamp': dates,
            'open': np.random.randn(50000) * 100 + 50000,
            'high': np.random.randn(50000) * 100 + 50100,
            'low': np.random.randn(50000) * 100 + 49900,
            'close': np.random.randn(50000) * 100 + 50050,
            'volume': np.random.randint(1000, 10000, 50000),
            'trades': np.random.randint(100, 1000, 50000)
        })
        
        original_memory = large_df.memory_usage(deep=True).sum() / (1024 * 1024)
        
        # 测试优化
        start_time = time.time()
        optimized_df = optimizer.optimize_dataframe(large_df)
        optimize_elapsed = time.time() - start_time
        
        optimized_memory = optimized_df.memory_usage(deep=True).sum() / (1024 * 1024)
        memory_reduction = (original_memory - optimized_memory) / original_memory * 100
        
        self.results['memory_optimization'] = {
            'original_memory_mb': original_memory,
            'optimized_memory_mb': optimized_memory,
            'memory_reduction_percent': memory_reduction,
            'optimization_time_seconds': optimize_elapsed,
            'memory_stats': optimizer.get_memory_stats()
        }
        
        logger.info(f"✓ 内存优化: {original_memory:.1f}MB -> {optimized_memory:.1f}MB, 减少{memory_reduction:.1f}%")
    
    async def benchmark_full_ranking_scan(self, limit: int = 30):
        """测试完整排行榜扫描"""
        from src.optimized_spot_ranking_engine import UltraFastSpotRankingEngine
        
        logger.info(f"🔬 测试完整排行榜扫描 (前{limit}个币种)...")
        
        engine = UltraFastSpotRankingEngine(max_workers=16, enable_async=True)
        
        try:
            await engine.initialize()
            
            start_time = time.time()
            results = await engine.scan_rankings_optimized(limit=limit)
            elapsed = time.time() - start_time
            
            self.results['full_ranking_scan'] = {
                'limit': limit,
                'results_count': len(results),
                'elapsed_seconds': elapsed,
                'symbols_per_second': len(results) / elapsed if elapsed > 0 else 0,
                'performance_stats': engine.get_performance_stats(),
                'system_status': engine.get_system_status()
            }
            
            logger.info(f"✓ 排行榜扫描: {elapsed:.2f}秒, {len(results)}个币种, {len(results)/elapsed:.2f}币种/秒")
            
        finally:
            await engine.cleanup()
    
    def print_summary(self):
        """打印测试摘要"""
        print("\n" + "="*80)
        print("📊 性能基准测试摘要")
        print("="*80)
        
        for test_name, result in self.results.items():
            print(f"\n🔹 {test_name.replace('_', ' ').title()}")
            print("-" * 80)
            
            for key, value in result.items():
                if isinstance(value, dict):
                    print(f"  {key}:")
                    for sub_key, sub_value in value.items():
                        if isinstance(sub_value, float):
                            print(f"    {sub_key}: {sub_value:.2f}")
                        else:
                            print(f"    {sub_key}: {sub_value}")
                elif isinstance(value, float):
                    print(f"  {key}: {value:.2f}")
                else:
                    print(f"  {key}: {value}")
        
        print("\n" + "="*80)
    
    def save_results(self, filename: str = "benchmark_results.json"):
        """保存测试结果"""
        import json
        
        # 转换不可序列化的对象
        def convert_to_serializable(obj):
            if isinstance(obj, (np.integer, np.floating)):
                return float(obj)
            elif isinstance(obj, np.ndarray):
                return obj.tolist()
            elif isinstance(obj, pd.DataFrame):
                return obj.to_dict()
            elif isinstance(obj, datetime):
                return obj.isoformat()
            return obj
        
        serializable_results = {}
        for key, value in self.results.items():
            if isinstance(value, dict):
                serializable_results[key] = {
                    k: convert_to_serializable(v) for k, v in value.items()
                }
            else:
                serializable_results[key] = convert_to_serializable(value)
        
        with open(filename, 'w') as f:
            json.dump(serializable_results, f, indent=2, default=str)
        
        logger.info(f"✓ 测试结果已保存到: {filename}")


async def main():
    """主函数"""
    benchmark = PerformanceBenchmark()
    
    try:
        # 运行所有基准测试
        await benchmark.benchmark_async_data_collection(symbol_count=50)
        await benchmark.benchmark_technical_analysis(iterations=50)
        await benchmark.benchmark_database_operations(record_count=5000)
        await benchmark.benchmark_memory_optimization()
        await benchmark.benchmark_full_ranking_scan(limit=20)
        
        # 打印摘要
        benchmark.print_summary()
        
        # 保存结果
        benchmark.save_results()
        
    except Exception as e:
        logger.error(f"基准测试失败: {e}", exc_info=True)


if __name__ == "__main__":
    asyncio.run(main())
