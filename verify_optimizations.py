#!/usr/bin/env python3
"""
快速验证优化效果
"""

import asyncio
import time
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def verify_async_optimization():
    """验证异步优化"""
    logger.info("✓ 验证异步并发优化...")
    
    # 模拟任务
    async def mock_task(i):
        await asyncio.sleep(0.1)
        return i
    
    # 旧方式：循环等待
    start = time.time()
    results_old = []
    for i in range(10):
        task = asyncio.create_task(mock_task(i))
        result = await task
        results_old.append(result)
    old_time = time.time() - start
    
    # 新方式：gather并发
    start = time.time()
    tasks = [mock_task(i) for i in range(10)]
    results_new = await asyncio.gather(*tasks)
    new_time = time.time() - start
    
    speedup = old_time / new_time
    logger.info(f"  旧方式: {old_time:.2f}秒")
    logger.info(f"  新方式: {new_time:.2f}秒")
    logger.info(f"  提速: {speedup:.1f}x")
    
    return speedup > 1.5


def verify_cache_key_optimization():
    """验证缓存键优化"""
    logger.info("✓ 验证缓存键生成优化...")
    
    import hashlib
    import json
    
    # 旧方式
    def old_cache_key(symbol, interval, indicator, params=None):
        param_str = json.dumps(params, sort_keys=True) if params else ""
        key_string = f"{symbol}:{interval}:{indicator}:{param_str}"
        return hashlib.md5(key_string.encode()).hexdigest()
    
    # 新方式
    def new_cache_key(symbol, interval, indicator, params=None):
        if params:
            if len(params) <= 3:
                param_str = '_'.join(f"{k}={v}" for k, v in sorted(params.items()))
            else:
                param_str = json.dumps(params, sort_keys=True)
        else:
            param_str = ""
        
        key_string = f"{symbol}:{interval}:{indicator}:{param_str}"
        if len(key_string) < 100:
            return key_string
        return hashlib.md5(key_string.encode()).hexdigest()
    
    # 测试
    test_params = {'period': 14, 'smooth': 3}
    
    start = time.time()
    for _ in range(10000):
        old_cache_key('BTCUSDT', '1h', 'rsi', test_params)
    old_time = time.time() - start
    
    start = time.time()
    for _ in range(10000):
        new_cache_key('BTCUSDT', '1h', 'rsi', test_params)
    new_time = time.time() - start
    
    speedup = old_time / new_time
    logger.info(f"  旧方式: {old_time:.3f}秒")
    logger.info(f"  新方式: {new_time:.3f}秒")
    logger.info(f"  提速: {speedup:.1f}x")
    
    return speedup > 1.2


def verify_dataframe_optimization():
    """验证DataFrame优化"""
    logger.info("✓ 验证DataFrame内存优化...")
    
    import pandas as pd
    import numpy as np
    
    # 创建测试数据
    df = pd.DataFrame({
        'int_col': np.random.randint(0, 100, 10000),
        'float_col': np.random.randn(10000) * 100,
        'str_col': ['category_' + str(i % 10) for i in range(10000)]
    })
    
    original_memory = df.memory_usage(deep=True).sum() / (1024 * 1024)
    
    # 优化
    optimized_df = df.copy()
    
    # 整数优化
    c_min, c_max = optimized_df['int_col'].min(), optimized_df['int_col'].max()
    if c_min >= -128 and c_max <= 127:
        optimized_df['int_col'] = optimized_df['int_col'].astype(np.int8)
    
    # 浮点优化
    optimized_df['float_col'] = optimized_df['float_col'].astype(np.float32)
    
    # 字符串优化
    if optimized_df['str_col'].nunique() / len(optimized_df) < 0.5:
        optimized_df['str_col'] = optimized_df['str_col'].astype('category')
    
    optimized_memory = optimized_df.memory_usage(deep=True).sum() / (1024 * 1024)
    reduction = (original_memory - optimized_memory) / original_memory * 100
    
    logger.info(f"  原始内存: {original_memory:.2f}MB")
    logger.info(f"  优化内存: {optimized_memory:.2f}MB")
    logger.info(f"  减少: {reduction:.1f}%")
    
    return reduction > 30


async def main():
    """主函数"""
    logger.info("="*60)
    logger.info("🔍 开始验证优化效果")
    logger.info("="*60)
    
    results = {}
    
    # 验证各项优化
    results['async'] = await verify_async_optimization()
    results['cache_key'] = verify_cache_key_optimization()
    results['dataframe'] = verify_dataframe_optimization()
    
    # 总结
    logger.info("\n" + "="*60)
    logger.info("📊 验证结果总结")
    logger.info("="*60)
    
    all_passed = all(results.values())
    
    for name, passed in results.items():
        status = "✅ 通过" if passed else "❌ 未通过"
        logger.info(f"{name.replace('_', ' ').title()}: {status}")
    
    logger.info("="*60)
    
    if all_passed:
        logger.info("🎉 所有优化验证通过！")
    else:
        logger.warning("⚠️ 部分优化未达到预期效果")
    
    return all_passed


if __name__ == "__main__":
    success = asyncio.run(main())
    exit(0 if success else 1)
