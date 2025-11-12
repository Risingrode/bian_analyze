"""
内存优化管理器
减少内存占用，优化垃圾回收，提升系统性能
"""

import gc
import sys
import os
import threading
import time
import logging
import weakref
from typing import Dict, List, Optional, Any, Callable
from collections import OrderedDict
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
import signal
import functools
from contextlib import contextmanager
from types import SimpleNamespace

try:
    import psutil  # type: ignore
except ImportError:
    psutil = None  # type: ignore

try:
    import resource  # type: ignore
except ImportError:
    resource = None  # type: ignore


def _fallback_virtual_memory():
    """Fallback for environments without psutil."""
    total = 0
    available = 0
    try:
        with open("/proc/meminfo", "r") as fh:
            for line in fh:
                if line.startswith("MemTotal"):
                    total = int(line.split(":")[1].strip().split()[0]) * 1024
                elif line.startswith("MemAvailable"):
                    available = int(line.split(":")[1].strip().split()[0]) * 1024
    except FileNotFoundError:
        pass
    if available == 0:
        available = max(total - (50 * 1024 * 1024), 0)  # rough estimate 50MB reserved
    return SimpleNamespace(total=total, available=available)


def _fallback_process():
    """Return a minimal process-like object providing memory_info()."""
    def _memory_info():
        rss = 0
        if resource:
            usage = resource.getrusage(resource.RUSAGE_SELF)
            rss = usage.ru_maxrss
            if sys.platform.startswith("linux"):
                rss *= 1024  # ru_maxrss in KB on Linux
        return SimpleNamespace(rss=rss, vms=rss)
    return SimpleNamespace(memory_info=_memory_info)


def _get_process_handle():
    if psutil:
        return psutil.Process()
    return _fallback_process()


def _get_virtual_memory():
    if psutil:
        return psutil.virtual_memory()
    return _fallback_virtual_memory()


class MemoryOptimizer:
    """内存优化管理器"""
    
    def __init__(self, max_memory_mb: int = 1024, gc_threshold: int = 100):
        self.max_memory_mb = max_memory_mb
        self.gc_threshold = gc_threshold
        self.logger = logging.getLogger(__name__)
        
        # 内存使用监控
        self.process = _get_process_handle()
        self.initial_memory = self.get_memory_usage()
        self.memory_stats = {
            'peak_memory': self.initial_memory,
            'gc_collections': 0,
            'cache_evictions': 0,
            'object_releases': 0
        }
        
        # 智能缓存管理
        self.smart_cache = SmartCache(max_size_mb=max_memory_mb // 4)
        self.dataframe_cache = DataFrameCache(max_size_mb=max_memory_mb // 2)
        
        # 对象池管理
        self.object_pools = {}
        
        # 内存监控线程
        self.monitoring = False
        self.monitor_thread = None
        self.monitor_interval = 10  # 10秒检查一次
        
        # 垃圾回收配置
        self._optimize_gc_settings()
        
        self.logger.info(f"✓ 内存优化器初始化完成，最大内存限制: {max_memory_mb}MB")
    
    def _optimize_gc_settings(self):
        """优化垃圾回收设置"""
        # 获取当前GC阈值
        thresholds = gc.get_threshold()
        
        # 调整GC阈值，减少频繁回收
        new_thresholds = (
            thresholds[0] * 2,  # 第一代阈值翻倍
            thresholds[1] * 2,  # 第二代阈值翻倍
            thresholds[2] * 2   # 第三代阈值翻倍
        )
        gc.set_threshold(*new_thresholds)
        
        # 启用垃圾回收调试（可选）
        # gc.set_debug(gc.DEBUG_STATS)
        
        self.logger.debug(f"优化GC阈值: {new_thresholds}")
    
    def get_memory_usage(self) -> Dict[str, float]:
        """获取当前内存使用情况"""
        memory_info = self.process.memory_info()
        virtual_mem = _get_virtual_memory()
        available_mb = getattr(virtual_mem, 'available', 0) / (1024 * 1024)
        total_bytes = max(getattr(virtual_mem, 'total', 0), 1)
        total_mb = total_bytes / (1024 * 1024)
        percent = (
            self.process.memory_percent()
            if hasattr(self.process, 'memory_percent')
            else (memory_info.rss / total_bytes) * 100
        )
        
        usage = {
            'rss_mb': memory_info.rss / (1024 * 1024),  # 实际使用内存
            'vms_mb': memory_info.vms / (1024 * 1024),  # 虚拟内存
            'percent': percent,
            'available_mb': available_mb,
            'total_mb': total_mb
        }
        
        # 更新峰值内存
        if usage['rss_mb'] > self.memory_stats['peak_memory']:
            self.memory_stats['peak_memory'] = usage['rss_mb']
        
        return usage
    
    def start_monitoring(self):
        """开始内存监控"""
        if self.monitoring:
            return
        
        self.monitoring = True
        self.monitor_thread = threading.Thread(target=self._monitor_memory, daemon=True)
        self.monitor_thread.start()
        
        self.logger.info("✓ 内存监控已启动")
    
    def stop_monitoring(self):
        """停止内存监控"""
        self.monitoring = False
        if self.monitor_thread:
            self.monitor_thread.join(timeout=5)
        
        self.logger.info("✓ 内存监控已停止")
    
    def _monitor_memory(self):
        """内存监控线程"""
        while self.monitoring:
            try:
                memory_usage = self.get_memory_usage()
                
                # 检查是否超过内存限制
                if memory_usage['rss_mb'] > self.max_memory_mb:
                    self.logger.warning(f"内存使用超过限制: {memory_usage['rss_mb']:.1f}MB > {self.max_memory_mb}MB")
                    self._perform_memory_cleanup()
                
                # 记录内存使用趋势
                if memory_usage['rss_mb'] > self.max_memory_mb * 0.9:  # 90%阈值
                    self.logger.info(f"内存使用率较高: {memory_usage['rss_mb']:.1f}MB ({memory_usage['percent']:.1f}%)")
                
                time.sleep(self.monitor_interval)
                
            except Exception as e:
                self.logger.error(f"内存监控异常: {e}")
                time.sleep(self.monitor_interval)
    
    def _perform_memory_cleanup(self):
        """执行内存清理"""
        self.logger.info("🧹 开始内存清理...")
        
        start_memory = self.get_memory_usage()['rss_mb']
        
        # 1. 清理智能缓存
        cache_freed = self.smart_cache.cleanup_expired()
        
        # 2. 清理DataFrame缓存
        df_cache_freed = self.dataframe_cache.cleanup_lru()
        
        # 3. 清理对象池
        pool_freed = self._cleanup_object_pools()
        
        # 4. 手动触发垃圾回收
        gc.collect()
        self.memory_stats['gc_collections'] += 1
        
        end_memory = self.get_memory_usage()['rss_mb']
        freed_memory = start_memory - end_memory
        
        self.logger.info(
            f"✓ 内存清理完成，释放: {freed_memory:.1f}MB "
            f"(缓存: {cache_freed:.1f}MB, DataFrame: {df_cache_freed:.1f}MB, 对象池: {pool_freed:.1f}MB)"
        )
        
        return freed_memory
    
    def force_garbage_collect(self) -> Dict:
        """强制垃圾回收"""
        before_stats = self.get_memory_usage()
        
        # 执行完整垃圾回收
        gc.collect()
        self.memory_stats['gc_collections'] += 1
        
        after_stats = self.get_memory_usage()
        
        freed_memory = before_stats['rss_mb'] - after_stats['rss_mb']
        
        self.logger.info(f"强制垃圾回收完成，释放内存: {freed_memory:.1f}MB")
        
        return {
            'freed_memory_mb': freed_memory,
            'before': before_stats,
            'after': after_stats
        }
    
    def optimize_dataframe(self, df: pd.DataFrame, optimize_for: str = 'memory') -> pd.DataFrame:
        """优化DataFrame内存使用"""
        if df.empty:
            return df
        
        original_memory = df.memory_usage(deep=True).sum() / (1024 * 1024)
        
        # 创建副本以避免修改原数据
        optimized_df = df.copy()
        
        # 优化数值列
        for col in optimized_df.select_dtypes(include=[np.number]).columns:
            col_type = optimized_df[col].dtype
            
            if 'int' in str(col_type):
                # 优化整数类型
                c_min = optimized_df[col].min()
                c_max = optimized_df[col].max()
                
                if c_min > np.iinfo(np.int8).min and c_max < np.iinfo(np.int8).max:
                    optimized_df[col] = optimized_df[col].astype(np.int8)
                elif c_min > np.iinfo(np.int16).min and c_max < np.iinfo(np.int16).max:
                    optimized_df[col] = optimized_df[col].astype(np.int16)
                elif c_min > np.iinfo(np.int32).min and c_max < np.iinfo(np.int32).max:
                    optimized_df[col] = optimized_df[col].astype(np.int32)
                else:
                    optimized_df[col] = optimized_df[col].astype(np.int64)
            
            elif 'float' in str(col_type):
                # 优化浮点类型
                optimized_df[col] = optimized_df[col].astype(np.float32)
        
        # 优化对象类型（字符串）
        for col in optimized_df.select_dtypes(include=['object']).columns:
            num_unique_values = len(optimized_df[col].unique())
            num_total_values = len(optimized_df[col])
            
            if num_unique_values / num_total_values < 0.5:  # 低基数列
                optimized_df[col] = optimized_df[col].astype('category')
        
        # 优化日期时间类型
        for col in optimized_df.select_dtypes(include=['datetime64']).columns:
            optimized_df[col] = pd.to_datetime(optimized_df[col]).astype('datetime64[ns]')
        
        optimized_memory = optimized_df.memory_usage(deep=True).sum() / (1024 * 1024)
        memory_reduction = original_memory - optimized_memory
        
        self.logger.debug(
            f"DataFrame优化完成: {original_memory:.1f}MB -> {optimized_memory:.1f}MB "
            f"(减少: {memory_reduction/original_memory*100:.1f}%)"
        )
        
        return optimized_df
    
    def cache_dataframe(self, key: str, df: pd.DataFrame, ttl: int = 300) -> bool:
        """缓存DataFrame"""
        return self.dataframe_cache.set(key, df, ttl)
    
    def get_cached_dataframe(self, key: str) -> Optional[pd.DataFrame]:
        """获取缓存的DataFrame"""
        return self.dataframe_cache.get(key)
    
    def create_object_pool(self, pool_name: str, object_factory: Callable, 
                          max_size: int = 100, reset_func: Callable = None):
        """创建对象池"""
        if pool_name in self.object_pools:
            return self.object_pools[pool_name]
        
        pool = ObjectPool(object_factory, max_size, reset_func)
        self.object_pools[pool_name] = pool
        
        self.logger.debug(f"创建对象池: {pool_name} (最大大小: {max_size})")
        return pool
    
    def _cleanup_object_pools(self) -> float:
        """清理对象池"""
        total_freed = 0
        
        for pool_name, pool in self.object_pools.items():
            freed = pool.cleanup()
            total_freed += freed
            
            if freed > 0:
                self.logger.debug(f"清理对象池 {pool_name}: 释放 {freed} 个对象")
        
        return total_freed
    
    def get_memory_stats(self) -> Dict:
        """获取内存统计"""
        current_usage = self.get_memory_usage()
        
        return {
            'current_usage': current_usage,
            'peak_memory_mb': self.memory_stats['peak_memory'],
            'gc_collections': self.memory_stats['gc_collections'],
            'cache_stats': self.smart_cache.get_stats(),
            'dataframe_cache_stats': self.dataframe_cache.get_stats(),
            'object_pools': {name: pool.get_stats() for name, pool in self.object_pools.items()},
            'monitoring_active': self.monitoring
        }
    
    def create_memory_limited_df(self, data: List[Dict], max_rows: int = 10000, 
                                max_cols: int = 50) -> pd.DataFrame:
        """创建内存受限的DataFrame"""
        # 限制数据大小
        if len(data) > max_rows:
            data = data[-max_rows:]  # 取最新的数据
        
        # 限制列数
        if data and len(data[0]) > max_cols:
            # 选择最重要的列
            important_cols = ['timestamp', 'open', 'high', 'low', 'close', 'volume']
            filtered_data = []
            for row in data:
                filtered_row = {k: v for k, v in row.items() if k in important_cols}
                filtered_data.append(filtered_row)
            data = filtered_data
        
        # 创建DataFrame并优化
        df = pd.DataFrame(data)
        optimized_df = self.optimize_dataframe(df)
        
        return optimized_df
    
    def setup_memory_alarms(self, warning_threshold: float = 0.8, critical_threshold: float = 0.95):
        """设置内存告警"""
        def memory_alarm_handler(signum, frame):
            memory_usage = self.get_memory_usage()
            
            if memory_usage['percent'] >= critical_threshold:
                self.logger.critical(f"严重内存告警: {memory_usage['percent']:.1f}%")
                self._perform_memory_cleanup()
            elif memory_usage['percent'] >= warning_threshold:
                self.logger.warning(f"内存使用告警: {memory_usage['percent']:.1f}%")
            
            # 重新设置定时器
            signal.alarm(30)  # 30秒检查一次
        
        # 设置信号处理
        if hasattr(signal, 'SIGALRM'):
            signal.signal(signal.SIGALRM, memory_alarm_handler)
            signal.alarm(30)  # 30秒后开始检查
            
            self.logger.info(f"✓ 内存告警已设置 (警告: {warning_threshold*100}%, 严重: {critical_threshold*100}%)")


class SmartCache:
    """智能缓存 - 自动管理内存使用"""
    
    def __init__(self, max_size_mb: int = 256):
        self.max_size_mb = max_size_mb
        self.cache = OrderedDict()
        self.cache_sizes = {}  # 记录每个缓存项的大小
        self.current_size_mb = 0
        self.access_count = {}
        self._lock = threading.Lock()
        
        # 统计
        self.stats = {
            'hits': 0,
            'misses': 0,
            'evictions': 0,
            'total_size_freed': 0
        }
    
    def _estimate_size(self, obj: Any) -> float:
        """估算对象大小（MB）"""
        try:
            if isinstance(obj, pd.DataFrame):
                return obj.memory_usage(deep=True).sum() / (1024 * 1024)
            elif isinstance(obj, (dict, list)):
                return len(str(obj)) / (1024 * 1024)  # 粗略估算
            else:
                return sys.getsizeof(obj) / (1024 * 1024)
        except:
            return 0.1  # 默认100KB
    
    def get(self, key: str) -> Optional[Any]:
        """获取缓存项"""
        with self._lock:
            if key in self.cache:
                # 移动到末尾（LRU）
                self.cache.move_to_end(key)
                self.stats['hits'] += 1
                self.access_count[key] = self.access_count.get(key, 0) + 1
                return self.cache[key]
            
            self.stats['misses'] += 1
            return None
    
    def set(self, key: str, value: Any, ttl: int = 300) -> bool:
        """设置缓存项"""
        with self._lock:
            # 计算对象大小
            obj_size = self._estimate_size(value)
            
            # 检查是否会超出内存限制
            if self.current_size_mb + obj_size > self.max_size_mb:
                # 清理空间
                freed_size = self._make_space(obj_size)
                if freed_size < obj_size:
                    # 仍然不够空间，拒绝缓存
                    return False
            
            # 如果key已存在，先删除旧值
            if key in self.cache:
                old_size = self.cache_sizes[key]
                self.current_size_mb -= old_size
            
            # 添加新值
            self.cache[key] = value
            self.cache_sizes[key] = obj_size
            self.current_size_mb += obj_size
            self.access_count[key] = 0
            
            return True
    
    def _make_space(self, required_size: float) -> float:
        """清理空间"""
        freed_size = 0
        
        # 优先清理访问次数少的项目
        items_to_remove = []
        
        for key in list(self.cache.keys()):
            if freed_size >= required_size:
                break
            
            access_count = self.access_count.get(key, 0)
            if access_count == 0:  # 优先清理从未访问过的
                items_to_remove.append(key)
                freed_size += self.cache_sizes[key]
        
        # 清理选中的项目
        for key in items_to_remove:
            self._remove_item(key)
        
        # 如果还不够，继续清理最少访问的
        if freed_size < required_size:
            sorted_items = sorted(self.access_count.items(), key=lambda x: x[1])
            
            for key, _ in sorted_items:
                if freed_size >= required_size:
                    break
                
                if key in self.cache:
                    freed_size += self.cache_sizes[key]
                    self._remove_item(key)
        
        self.stats['evictions'] += len(items_to_remove)
        self.stats['total_size_freed'] += freed_size
        
        return freed_size
    
    def _remove_item(self, key: str):
        """移除缓存项"""
        if key in self.cache:
            size = self.cache_sizes[key]
            del self.cache[key]
            del self.cache_sizes[key]
            del self.access_count[key]
            self.current_size_mb -= size
    
    def cleanup_expired(self) -> float:
        """清理过期项（简化版，实际应该检查TTL）"""
        # 这里简化处理，清理一半的空间
        target_size = self.max_size_mb // 2
        freed_size = 0
        
        with self._lock:
            # 清理访问次数最少的项目
            sorted_items = sorted(self.access_count.items(), key=lambda x: x[1])
            
            for key, _ in sorted_items:
                if self.current_size_mb <= target_size:
                    break
                
                if key in self.cache:
                    freed_size += self.cache_sizes[key]
                    self._remove_item(key)
        
        return freed_size
    
    def get_stats(self) -> Dict:
        """获取缓存统计"""
        return {
            'size_mb': self.current_size_mb,
            'max_size_mb': self.max_size_mb,
            'item_count': len(self.cache),
            'hit_rate': (self.stats['hits'] / max(self.stats['hits'] + self.stats['misses'], 1) * 100),
            **self.stats
        }


class DataFrameCache:
    """DataFrame专用缓存 - 优化内存使用"""
    
    def __init__(self, max_size_mb: int = 512):
        self.max_size_mb = max_size_mb
        self.cache = {}
        self.cache_info = {}
        self.current_size_mb = 0
        self._lock = threading.Lock()
        
        # 统计
        self.stats = {
            'hits': 0,
            'misses': 0,
            'evictions': 0,
            'optimizations': 0
        }
    
    def _calculate_df_size(self, df: pd.DataFrame) -> float:
        """计算DataFrame内存使用"""
        return df.memory_usage(deep=True).sum() / (1024 * 1024)
    
    def _optimize_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """优化DataFrame内存使用"""
        from technical_analyzer_cached import CachedTechnicalAnalyzer
        analyzer = CachedTechnicalAnalyzer()
        return analyzer.optimize_dataframe(df)
    
    def get(self, key: str) -> Optional[pd.DataFrame]:
        """获取缓存的DataFrame"""
        with self._lock:
            if key in self.cache:
                self.stats['hits'] += 1
                return self.cache[key].copy()  # 返回副本避免修改
            
            self.stats['misses'] += 1
            return None
    
    def set(self, key: str, df: pd.DataFrame, ttl: int = 300) -> bool:
        """缓存DataFrame"""
        with self._lock:
            # 优化DataFrame
            optimized_df = self._optimize_dataframe(df)
            df_size = self._calculate_df_size(optimized_df)
            
            # 检查内存限制
            if self.current_size_mb + df_size > self.max_size_mb:
                # 清理空间
                self._cleanup_lru()
                
                # 再次检查
                if self.current_size_mb + df_size > self.max_size_mb:
                    return False
            
            # 移除旧值
            if key in self.cache:
                old_size = self.cache_info[key]['size']
                self.current_size_mb -= old_size
            
            # 添加新值
            self.cache[key] = optimized_df
            self.cache_info[key] = {
                'size': df_size,
                'timestamp': time.time(),
                'ttl': ttl,
                'original_shape': df.shape,
                'optimized_shape': optimized_df.shape
            }
            self.current_size_mb += df_size
            self.stats['optimizations'] += 1
            
            return True
    
    def _cleanup_lru(self):
        """清理最少使用的项目"""
        if not self.cache:
            return
        
        # 简单清理：移除最早的项目直到有足够空间
        target_size = self.max_size_mb * 0.8  # 清理到80%容量
        
        sorted_items = sorted(self.cache_info.items(), key=lambda x: x[1]['timestamp'])
        
        freed_size = 0
        for key, info in sorted_items:
            if self.current_size_mb <= target_size:
                break
            
            freed_size += info['size']
            del self.cache[key]
            del self.cache_info[key]
            self.stats['evictions'] += 1
        
        self.current_size_mb -= freed_size
    
    def cleanup_lru(self) -> float:
        """清理LRU缓存"""
        with self._lock:
            target_size = self.max_size_mb // 2
            freed_size = 0
            
            if self.current_size_mb <= target_size:
                return freed_size
            
            sorted_items = sorted(self.cache_info.items(), key=lambda x: x[1]['timestamp'])
            
            for key, info in sorted_items:
                if self.current_size_mb <= target_size:
                    break
                
                freed_size += info['size']
                del self.cache[key]
                del self.cache_info[key]
                self.stats['evictions'] += 1
            
            self.current_size_mb -= freed_size
            return freed_size
    
    def get_stats(self) -> Dict:
        """获取缓存统计"""
        total_requests = self.stats['hits'] + self.stats['misses']
        hit_rate = (self.stats['hits'] / total_requests * 100) if total_requests > 0 else 0
        
        return {
            'size_mb': self.current_size_mb,
            'max_size_mb': self.max_size_mb,
            'item_count': len(self.cache),
            'hit_rate': hit_rate,
            **self.stats
        }


class ObjectPool:
    """对象池 - 重用对象减少内存分配"""
    
    def __init__(self, object_factory: Callable, max_size: int = 100, 
                 reset_func: Callable = None):
        self.object_factory = object_factory
        self.max_size = max_size
        self.reset_func = reset_func
        self.pool = []
        self.in_use = set()
        self._lock = threading.Lock()
        
        # 统计
        self.stats = {
            'hits': 0,
            'misses': 0,
            'objects_created': 0,
            'objects_released': 0
        }
        
        # 预创建一些对象
        self._prepopulate()
    
    def _prepopulate(self):
        """预填充对象池"""
        try:
            for _ in range(min(self.max_size // 4, 10)):  # 预创建25%或最多10个
                obj = self.object_factory()
                self.pool.append(obj)
                self.stats['objects_created'] += 1
        except Exception as e:
            # 如果工厂函数失败，记录但不中断
            pass
    
    def acquire(self) -> Any:
        """获取对象"""
        with self._lock:
            if self.pool:
                obj = self.pool.pop()
                self.in_use.add(id(obj))
                self.stats['hits'] += 1
                return obj
            else:
                # 创建新对象
                obj = self.object_factory()
                self.in_use.add(id(obj))
                self.stats['misses'] += 1
                self.stats['objects_created'] += 1
                return obj

    @contextmanager
    def acquire_scoped(self):
        """
        Context-manager helper that automatically releases objects back to the pool.
        """
        obj = self.acquire()
        try:
            yield obj
        finally:
            self.release(obj)
    
    def release(self, obj: Any):
        """释放对象回池中"""
        with self._lock:
            obj_id = id(obj)
            if obj_id in self.in_use:
                self.in_use.remove(obj_id)
                
                # 重置对象状态
                if self.reset_func:
                    self.reset_func(obj)
                
                # 如果池未满，放回池中
                if len(self.pool) < self.max_size:
                    self.pool.append(obj)
                
                self.stats['objects_released'] += 1
    
    def cleanup(self) -> int:
        """清理对象池"""
        with self._lock:
            freed_count = len(self.pool)
            self.pool.clear()
            return freed_count
    
    def get_stats(self) -> Dict:
        """获取对象池统计"""
        return {
            'pool_size': len(self.pool),
            'in_use': len(self.in_use),
            'max_size': self.max_size,
            'hit_rate': (self.stats['hits'] / max(self.stats['hits'] + self.stats['misses'], 1) * 100),
            **self.stats
        }


def memory_efficient_chunked_operation(data: List[Any], chunk_size: int, 
                                     operation: Callable, max_workers: int = 4) -> List[Any]:
    """
    内存高效的批量操作
    
    Args:
        data: 输入数据列表
        chunk_size: 每批处理的数据大小
        operation: 要执行的操作函数
        max_workers: 最大工作线程数
    
    Returns:
        处理结果列表
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed
    import gc
    
    results = []
    
    # 使用线程池进行并发处理
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # 分批提交任务
        futures = []
        
        for i in range(0, len(data), chunk_size):
            chunk = data[i:i + chunk_size]
            future = executor.submit(operation, chunk)
            futures.append(future)
        
        # 收集结果
        for future in as_completed(futures):
            try:
                chunk_result = future.result()
                results.extend(chunk_result)
                
                # 定期触发垃圾回收
                if len(results) % (chunk_size * max_workers) == 0:
                    gc.collect()
                    
            except Exception as e:
                # 记录错误但不中断处理
                logging.error(f"批量操作失败: {e}")
    
    # 最终垃圾回收
    gc.collect()
    
    return results


def memory_usage_tracker(func):
    """内存使用跟踪装饰器"""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        # 获取初始内存使用
        process = _get_process_handle()
        initial_memory = process.memory_info().rss / (1024 * 1024)
        
        # 执行函数
        result = func(*args, **kwargs)
        
        # 获取最终内存使用
        process = _get_process_handle()
        final_memory = process.memory_info().rss / (1024 * 1024)
        memory_increase = final_memory - initial_memory
        
        # 记录内存使用
        logging.info(f"函数 {func.__name__} 内存使用: {initial_memory:.1f}MB -> {final_memory:.1f}MB "
                    f"(增加: {memory_increase:.1f}MB)")
        
        return result
    
    return wrapper


# 使用示例和测试
async def test_memory_optimizer():
    """测试内存优化器"""
    import logging
    
    # 设置日志
    logging.basicConfig(level=logging.INFO)
    
    print("🧠 内存优化器测试开始...")
    
    # 创建内存优化器
    optimizer = MemoryOptimizer(max_memory_mb=512, gc_threshold=50)
    
    # 开始监控
    optimizer.start_monitoring()
    
    try:
        # 测试1: DataFrame优化
        print("\n1. 测试DataFrame优化...")
        
        # 创建测试DataFrame
        np.random.seed(42)
        dates = pd.date_range(start='2023-01-01', periods=10000, freq='1min')
        test_df = pd.DataFrame({
            'timestamp': dates,
            'open': np.random.randn(10000) * 100 + 50000,
            'high': np.random.randn(10000) * 100 + 50100,
            'low': np.random.randn(10000) * 100 + 49900,
            'close': np.random.randn(10000) * 100 + 50050,
            'volume': np.random.randint(1000, 10000, 10000),
            'trades': np.random.randint(100, 1000, 10000),
            'buy_volume': np.random.randint(500, 5000, 10000),
            'sell_volume': np.random.randint(500, 5000, 10000),
            'spread': np.random.randn(10000) * 10 + 50,
            'volatility': np.random.randn(10000) * 0.01 + 0.02
        })
        
        original_memory = test_df.memory_usage(deep=True).sum() / (1024 * 1024)
        print(f"原始DataFrame内存使用: {original_memory:.2f}MB")
        
        # 优化DataFrame
        optimized_df = optimizer.optimize_dataframe(test_df)
        optimized_memory = optimized_df.memory_usage(deep=True).sum() / (1024 * 1024)
        memory_reduction = (original_memory - optimized_memory) / original_memory * 100
        
        print(f"优化后DataFrame内存使用: {optimized_memory:.2f}MB")
        print(f"内存减少: {memory_reduction:.1f}%")
        
        # 测试2: DataFrame缓存
        print("\n2. 测试DataFrame缓存...")
        
        cache_key = "test_btc_klines"
        success = optimizer.cache_dataframe(cache_key, optimized_df)
        print(f"DataFrame缓存结果: {'成功' if success else '失败'}")
        
        cached_df = optimizer.get_cached_dataframe(cache_key)
        print(f"从缓存获取DataFrame: {'成功' if cached_df is not None else '失败'}")
        
        # 测试3: 对象池
        print("\n3. 测试对象池...")
        
        # 创建DataFrame对象池
        def create_dataframe():
            return pd.DataFrame({'data': [1, 2, 3, 4, 5]})
        
        def reset_dataframe(df):
            df.drop(df.index, inplace=True)
            df['data'] = [0, 0, 0, 0, 0]
        
        df_pool = optimizer.create_object_pool(
            "dataframe_pool", 
            create_dataframe, 
            max_size=10,
            reset_func=reset_dataframe
        )
        
        # 获取和释放对象
        df1 = df_pool.acquire()
        print(f"从对象池获取DataFrame: {df1.shape}")
        
        df_pool.release(df1)
        print("释放DataFrame回对象池")
        
        # 测试4: 内存统计
        print("\n4. 内存统计...")
        
        memory_stats = optimizer.get_memory_stats()
        print(f"当前内存使用: {memory_stats['current_usage']['rss_mb']:.1f}MB")
        print(f"峰值内存使用: {memory_stats['peak_memory_mb']:.1f}MB")
        print(f"缓存命中率: {memory_stats['cache_stats']['hit_rate']:.1f}%")
        print(f"DataFrame缓存命中率: {memory_stats['dataframe_cache_stats']['hit_rate']:.1f}%")
        
        # 测试5: 强制垃圾回收
        print("\n5. 强制垃圾回收...")
        
        gc_result = optimizer.force_garbage_collect()
        print(f"垃圾回收释放内存: {gc_result['freed_memory_mb']:.1f}MB")
        
        # 测试6: 批量内存高效操作
        print("\n6. 测试批量内存高效操作...")
        
        # 创建大量数据
        large_data = []
        for i in range(10000):
            large_data.append({
                'id': i,
                'value': i * 2,
                'data': f'item_{i}'
            })
        
        def process_chunk(chunk):
            # 模拟处理
            result = []
            for item in chunk:
                item['processed'] = item['value'] * 3
                result.append(item)
            return result
        
        start_time = time.time()
        results = memory_efficient_chunked_operation(
            large_data, 
            chunk_size=1000, 
            operation=process_chunk,
            max_workers=4
        )
        processing_time = time.time() - start_time
        
        print(f"批量处理 {len(large_data)} 条数据，耗时: {processing_time:.2f}秒")
        print(f"处理结果数量: {len(results)}")
        
        return True
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False
        
    finally:
        # 停止监控
        optimizer.stop_monitoring()
        
        # 最终内存统计
        final_stats = optimizer.get_memory_stats()
        print(f"\n📊 最终内存统计:")
        print(f"最终内存使用: {final_stats['current_usage']['rss_mb']:.1f}MB")
        print(f"垃圾回收次数: {final_stats['gc_collections']}")
        print(f"缓存清理次数: {final_stats['cache_stats']['evictions']}")


if __name__ == "__main__":
    # 运行测试
    asyncio.run(test_memory_optimizer())
