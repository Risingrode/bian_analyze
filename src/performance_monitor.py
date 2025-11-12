"""
性能监控和指标收集系统
提供详细的性能分析、瓶颈识别、实时监控等功能
"""

import time
import threading
import logging
import json
import os
from typing import Dict, List, Optional, Callable, Any, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass, field, asdict
from collections import defaultdict, deque
import statistics
import weakref
import asyncio
from functools import wraps
import signal
import sys
from types import SimpleNamespace

try:
    import psutil  # type: ignore
except ImportError:
    psutil = None  # type: ignore

try:
    import resource  # type: ignore
except ImportError:
    resource = None  # type: ignore


def _fallback_process():
    """Provide a minimal process object when psutil is unavailable."""
    pid = os.getpid()

    def _memory_info():
        rss = 0
        if resource:
            usage = resource.getrusage(resource.RUSAGE_SELF)
            rss = usage.ru_maxrss
            if sys.platform.startswith("linux"):
                rss *= 1024
        return SimpleNamespace(rss=rss, vms=rss)

    def _num_fds():
        fd_path = f"/proc/{pid}/fd"
        try:
            return len(os.listdir(fd_path))
        except Exception:
            return 0

    return SimpleNamespace(
        pid=pid,
        cpu_percent=lambda interval=None: 0.0,
        memory_info=_memory_info,
        num_threads=lambda: threading.active_count(),
        num_fds=_num_fds
    )


def _get_process_handle():
    if psutil:
        return psutil.Process()
    return _fallback_process()


def _get_virtual_memory():
    if psutil:
        return psutil.virtual_memory()
    total = available = 0
    try:
        with open("/proc/meminfo", "r") as fh:
            for line in fh:
                if line.startswith("MemTotal"):
                    total = int(line.split(":")[1].strip().split()[0]) * 1024
                elif line.startswith("MemAvailable"):
                    available = int(line.split(":")[1].strip().split()[0]) * 1024
    except FileNotFoundError:
        pass
    percent = (1 - (available / total)) * 100 if total else 0
    return SimpleNamespace(total=total, available=available, percent=percent)


def _cpu_percent():
    if psutil:
        return psutil.cpu_percent(interval=None)
    return 0.0


def _cpu_count():
    if psutil:
        return psutil.cpu_count() or os.cpu_count() or 1
    return os.cpu_count() or 1


def _disk_usage(path: str):
    if psutil:
        return psutil.disk_usage(path)
    stat = os.statvfs(path)
    total = stat.f_blocks * stat.f_frsize
    used = (stat.f_blocks - stat.f_bfree) * stat.f_frsize
    percent = (used / total * 100) if total else 0
    return SimpleNamespace(total=total, used=used, percent=percent)


@dataclass
class PerformanceMetric:
    """性能指标数据结构"""
    name: str
    value: float
    unit: str
    timestamp: datetime
    tags: Dict = field(default_factory=dict)
    metadata: Dict = field(default_factory=dict)


@dataclass
class PerformanceSnapshot:
    """性能快照"""
    timestamp: datetime
    metrics: Dict[str, float]
    system_info: Dict[str, Any]
    duration: float


class PerformanceMonitor:
    """性能监控器"""
    
    def __init__(self, collection_interval: float = 1.0, retention_hours: int = 24):
        self.collection_interval = collection_interval
        self.retention_hours = retention_hours
        self.logger = logging.getLogger(__name__)
        
        # 指标存储
        self.metrics_history = defaultdict(lambda: deque(maxlen=int(retention_hours * 3600 / collection_interval)))
        self.current_metrics = {}
        
        # 系统监控
        self.process = _get_process_handle()
        self.initial_system_info = self._get_system_info()
        
        # 自定义指标收集器
        self.collectors = {}
        
        # 性能分析器
        self.profilers = {}
        
        # 告警配置
        self.alerts = {}
        self.alert_history = deque(maxlen=1000)
        
        # 监控状态
        self.monitoring = False
        self.monitor_thread = None
        self.start_time = datetime.now()
        
        # 统计
        self.stats = {
            'metrics_collected': 0,
            'alerts_triggered': 0,
            'snapshots_taken': 0,
            'monitoring_duration': 0
        }
        
        self.logger.info(f"✓ 性能监控器初始化完成 (采集间隔: {collection_interval}s, 保留时间: {retention_hours}h)")
    
    def _get_system_info(self) -> Dict:
        """获取系统信息"""
        memory = _get_virtual_memory()
        cpu_count = _cpu_count()
        
        return {
            'cpu_count': cpu_count,
            'total_memory_gb': memory.total / (1024**3),
            'python_version': sys.version,
            'platform': sys.platform,
            'process_id': self.process.pid,
            'start_time': self.start_time.isoformat()
        }
    
    def register_collector(self, name: str, collector_func: Callable):
        """注册自定义指标收集器"""
        self.collectors[name] = collector_func
        self.logger.info(f"✓ 注册指标收集器: {name}")
    
    def register_profiler(self, name: str, profiler_func: Callable):
        """注册性能分析器"""
        self.profilers[name] = profiler_func
        self.logger.info(f"✓ 注册性能分析器: {name}")
    
    def start_monitoring(self):
        """开始性能监控"""
        if self.monitoring:
            return
        
        self.monitoring = True
        self.monitor_thread = threading.Thread(target=self._monitoring_loop, daemon=True)
        self.monitor_thread.start()
        
        self.logger.info("✓ 性能监控已启动")
    
    def stop_monitoring(self):
        """停止性能监控"""
        self.monitoring = False
        if self.monitor_thread:
            self.monitor_thread.join(timeout=5)
        
        self.logger.info("✓ 性能监控已停止")
    
    def _monitoring_loop(self):
        """监控循环"""
        while self.monitoring:
            try:
                start_time = time.time()
                
                # 收集系统指标
                self._collect_system_metrics()
                
                # 收集自定义指标
                self._collect_custom_metrics()
                
                # 运行性能分析
                self._run_profilers()
                
                # 检查告警
                self._check_alerts()
                
                # 更新统计
                self.stats['metrics_collected'] += 1
                self.stats['monitoring_duration'] = (datetime.now() - self.start_time).total_seconds()
                
                # 计算下次采集时间
                elapsed = time.time() - start_time
                sleep_time = max(0, self.collection_interval - elapsed)
                
                time.sleep(sleep_time)
                
            except Exception as e:
                self.logger.error(f"监控循环异常: {e}")
                time.sleep(self.collection_interval)
    
    def _collect_system_metrics(self):
        """收集系统指标"""
        try:
            # CPU使用率
            cpu_percent = self.process.cpu_percent(interval=None)
            self.record_metric('system.cpu_percent', cpu_percent, '%')
            
            # 内存使用
            memory_info = self.process.memory_info()
            memory_mb = memory_info.rss / (1024 * 1024)
            self.record_metric('system.memory_mb', memory_mb, 'MB')
            
            # 线程数
            thread_count = self.process.num_threads()
            self.record_metric('system.thread_count', thread_count, 'threads')
            
            # 文件描述符
            try:
                fd_count = self.process.num_fds()
                self.record_metric('system.fd_count', fd_count, 'descriptors')
            except:
                pass  # Windows系统可能不支持
            
            # 系统级指标
            system_cpu = _cpu_percent()
            self.record_metric('system.total_cpu_percent', system_cpu, '%')
            
            system_memory = _get_virtual_memory()
            self.record_metric('system.total_memory_percent', system_memory.percent, '%')
            self.record_metric('system.available_memory_mb', system_memory.available / (1024**2), 'MB')
            
            # 磁盘使用
            disk_usage = _disk_usage('/')
            self.record_metric('system.disk_usage_percent', (disk_usage.used / disk_usage.total) * 100, '%')
            
        except Exception as e:
            self.logger.error(f"系统指标收集失败: {e}")
    
    def _collect_custom_metrics(self):
        """收集自定义指标"""
        for name, collector in self.collectors.items():
            try:
                metrics = collector()
                if isinstance(metrics, dict):
                    for metric_name, value in metrics.items():
                        self.record_metric(f"custom.{name}.{metric_name}", value)
            except Exception as e:
                self.logger.error(f"自定义指标收集失败 {name}: {e}")
    
    def _run_profilers(self):
        """运行性能分析器"""
        for name, profiler in self.profilers.items():
            try:
                profiling_result = profiler()
                if isinstance(profiling_result, dict):
                    for metric_name, value in profiling_result.items():
                        self.record_metric(f"profile.{name}.{metric_name}", value)
            except Exception as e:
                self.logger.error(f"性能分析器运行失败 {name}: {e}")
    
    def record_metric(self, name: str, value: float, unit: str = "", tags: Dict = None):
        """记录单个指标"""
        metric = PerformanceMetric(
            name=name,
            value=value,
            unit=unit,
            timestamp=datetime.now(),
            tags=tags or {}
        )
        
        self.metrics_history[name].append(metric)
        self.current_metrics[name] = value
        
        self.logger.debug(f"记录指标: {name} = {value} {unit}")
    
    def record_duration(self, name: str, tags: Dict = None):
        """记录函数执行时间的装饰器"""
        def decorator(func):
            @wraps(func)
            def wrapper(*args, **kwargs):
                start_time = time.time()
                
                try:
                    result = func(*args, **kwargs)
                    success = True
                    return result
                except Exception as e:
                    success = False
                    raise
                finally:
                    duration = time.time() - start_time
                    metric_tags = (tags or {}).copy()
                    metric_tags['function'] = func.__name__
                    metric_tags['success'] = str(success)
                    
                    self.record_metric(f"duration.{name}", duration, "seconds", metric_tags)
            
            return wrapper
        return decorator
    
    def configure_alert(self, alert_name: str, condition: Callable, 
                       severity: str = "warning", cooldown_minutes: int = 5):
        """配置告警"""
        self.alerts[alert_name] = {
            'condition': condition,
            'severity': severity,
            'cooldown_minutes': cooldown_minutes,
            'last_triggered': None,
            'trigger_count': 0
        }
        
        self.logger.info(f"✓ 配置告警: {alert_name} (严重程度: {severity})")
    
    def _check_alerts(self):
        """检查告警条件"""
        current_time = datetime.now()
        
        for alert_name, alert_config in self.alerts.items():
            try:
                # 检查冷却时间
                if alert_config['last_triggered']:
                    cooldown_expires = alert_config['last_triggered'] + timedelta(minutes=alert_config['cooldown_minutes'])
                    if current_time < cooldown_expires:
                        continue
                
                # 检查告警条件
                if alert_config['condition'](self.current_metrics):
                    self._trigger_alert(alert_name, alert_config)
                    
            except Exception as e:
                self.logger.error(f"告警检查失败 {alert_name}: {e}")
    
    def _trigger_alert(self, alert_name: str, alert_config: Dict):
        """触发告警"""
        alert_config['last_triggered'] = datetime.now()
        alert_config['trigger_count'] += 1
        self.stats['alerts_triggered'] += 1
        
        # 记录告警
        alert_record = {
            'name': alert_name,
            'severity': alert_config['severity'],
            'timestamp': datetime.now().isoformat(),
            'metrics_snapshot': self.current_metrics.copy()
        }
        
        self.alert_history.append(alert_record)
        
        # 记录日志
        if alert_config['severity'] == 'critical':
            self.logger.critical(f"🔥 严重告警触发: {alert_name}")
        elif alert_config['severity'] == 'warning':
            self.logger.warning(f"⚠️ 警告触发: {alert_name}")
        else:
            self.logger.info(f"📊 信息告警: {alert_name}")
    
    def get_metric_history(self, metric_name: str, minutes: int = 60) -> List[PerformanceMetric]:
        """获取指标历史数据"""
        cutoff_time = datetime.now() - timedelta(minutes=minutes)
        
        history = self.metrics_history.get(metric_name, [])
        return [metric for metric in history if metric.timestamp > cutoff_time]
    
    def get_current_metrics(self) -> Dict[str, float]:
        """获取当前指标值"""
        return self.current_metrics.copy()
    
    def get_performance_summary(self, minutes: int = 60) -> Dict:
        """获取性能摘要"""
        summary = {
            'period_minutes': minutes,
            'timestamp': datetime.now().isoformat(),
            'metrics': {}
        }
        
        for metric_name in self.current_metrics.keys():
            history = self.get_metric_history(metric_name, minutes)
            
            if history:
                values = [metric.value for metric in history]
                
                summary['metrics'][metric_name] = {
                    'current': values[-1] if values else 0,
                    'average': statistics.mean(values),
                    'min': min(values),
                    'max': max(values),
                    'median': statistics.median(values),
                    'std_dev': statistics.stdev(values) if len(values) > 1 else 0,
                    'samples': len(values)
                }
        
        return summary
    
    def take_snapshot(self, duration_seconds: int = 10) -> PerformanceSnapshot:
        """拍摄性能快照"""
        start_time = time.time()
        start_metrics = self.current_metrics.copy()
        
        # 等待指定时间
        time.sleep(duration_seconds)
        
        end_time = time.time()
        end_metrics = self.current_metrics.copy()
        
        # 计算变化
        metric_changes = {}
        for key in set(start_metrics.keys()) | set(end_metrics.keys()):
            start_val = start_metrics.get(key, 0)
            end_val = end_metrics.get(key, 0)
            metric_changes[key] = end_val - start_val
        
        snapshot = PerformanceSnapshot(
            timestamp=datetime.now(),
            metrics=metric_changes,
            system_info=self._get_system_info(),
            duration=end_time - start_time
        )
        
        self.stats['snapshots_taken'] += 1
        return snapshot
    
    def identify_bottlenecks(self, minutes: int = 60) -> List[Dict]:
        """识别性能瓶颈"""
        summary = self.get_performance_summary(minutes)
        bottlenecks = []
        
        # CPU瓶颈
        if 'system.cpu_percent' in summary['metrics']:
            cpu_metric = summary['metrics']['system.cpu_percent']
            if cpu_metric['average'] > 80:
                bottlenecks.append({
                    'type': 'cpu',
                    'severity': 'high' if cpu_metric['average'] > 90 else 'medium',
                    'current_value': cpu_metric['current'],
                    'average_value': cpu_metric['average'],
                    'recommendation': '考虑增加CPU资源或优化计算密集型操作'
                })
        
        # 内存瓶颈
        if 'system.memory_mb' in summary['metrics']:
            memory_metric = summary['metrics']['system.memory_mb']
            system_memory = _get_virtual_memory()
            total_mb = max(system_memory.total / (1024**2), 1)
            memory_percent = (memory_metric['average'] / total_mb) * 100
            
            if memory_percent > 80:
                bottlenecks.append({
                    'type': 'memory',
                    'severity': 'high' if memory_percent > 90 else 'medium',
                    'current_value_mb': memory_metric['current'],
                    'average_value_mb': memory_metric['average'],
                    'memory_percent': memory_percent,
                    'recommendation': '考虑优化内存使用或增加内存资源'
                })
        
        # 磁盘I/O瓶颈
        if 'system.disk_usage_percent' in summary['metrics']:
            disk_metric = summary['metrics']['system.disk_usage_percent']
            if disk_metric['average'] > 85:
                bottlenecks.append({
                    'type': 'disk',
                    'severity': 'high' if disk_metric['average'] > 95 else 'medium',
                    'current_percent': disk_metric['current'],
                    'average_percent': disk_metric['average'],
                    'recommendation': '考虑清理磁盘空间或扩展存储'
                })
        
        return sorted(bottlenecks, key=lambda x: 0 if x['severity'] == 'high' else 1)
    
    def get_monitoring_stats(self) -> Dict:
        """获取监控统计"""
        return {
            'uptime_seconds': (datetime.now() - self.start_time).total_seconds(),
            'metrics_collected': self.stats['metrics_collected'],
            'alerts_triggered': self.stats['alerts_triggered'],
            'snapshots_taken': self.stats['snapshots_taken'],
            'current_metrics_count': len(self.current_metrics),
            'collectors_registered': len(self.collectors),
            'profilers_registered': len(self.profilers),
            'alerts_configured': len(self.alerts),
            'recent_alerts': list(self.alert_history)[-10:]  # 最近10个告警
        }


class AsyncPerformanceMonitor(PerformanceMonitor):
    """异步性能监控器"""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.async_collectors = {}
        self.async_profilers = {}
    
    def register_async_collector(self, name: str, collector_func: Callable):
        """注册异步指标收集器"""
        self.async_collectors[name] = collector_func
        self.logger.info(f"✓ 注册异步指标收集器: {name}")
    
    def register_async_profiler(self, name: str, profiler_func: Callable):
        """注册异步性能分析器"""
        self.async_profilers[name] = profiler_func
        self.logger.info(f"✓ 注册异步性能分析器: {name}")
    
    async def _collect_async_metrics(self):
        """收集异步指标"""
        for name, collector in self.async_collectors.items():
            try:
                metrics = await collector()
                if isinstance(metrics, dict):
                    for metric_name, value in metrics.items():
                        self.record_metric(f"async.{name}.{metric_name}", value)
            except Exception as e:
                self.logger.error(f"异步指标收集失败 {name}: {e}")
    
    async def _run_async_profilers(self):
        """运行异步性能分析器"""
        for name, profiler in self.async_profilers.items():
            try:
                profiling_result = await profiler()
                if isinstance(profiling_result, dict):
                    for metric_name, value in profiling_result.items():
                        self.record_metric(f"async_profile.{name}.{metric_name}", value)
            except Exception as e:
                self.logger.error(f"异步性能分析器运行失败 {name}: {e}")
    
    async def monitoring_loop_async(self):
        """异步监控循环"""
        while self.monitoring:
            try:
                start_time = time.time()
                
                # 收集系统指标
                self._collect_system_metrics()
                
                # 收集异步自定义指标
                await self._collect_async_metrics()
                
                # 运行异步性能分析
                await self._run_async_profilers()
                
                # 检查告警
                self._check_alerts()
                
                # 更新统计
                self.stats['metrics_collected'] += 1
                self.stats['monitoring_duration'] = (datetime.now() - self.start_time).total_seconds()
                
                # 计算下次采集时间
                elapsed = time.time() - start_time
                sleep_time = max(0, self.collection_interval - elapsed)
                
                await asyncio.sleep(sleep_time)
                
            except Exception as e:
                self.logger.error(f"异步监控循环异常: {e}")
                await asyncio.sleep(self.collection_interval)
    
    def start_async_monitoring(self):
        """开始异步性能监控"""
        if self.monitoring:
            return
        
        self.monitoring = True
        
        # 创建异步任务
        async def run_monitoring():
            try:
                await self.monitoring_loop_async()
            except asyncio.CancelledError:
                pass
        
        # 在当前事件循环中运行
        try:
            loop = asyncio.get_event_loop()
            self.monitor_task = loop.create_task(run_monitoring())
            self.logger.info("✓ 异步性能监控已启动")
        except RuntimeError:
            # 没有事件循环，创建新的
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            self.monitor_task = loop.create_task(run_monitoring())
            self.logger.info("✓ 异步性能监控已启动 (新事件循环)")
    
    def stop_async_monitoring(self):
        """停止异步性能监控"""
        self.monitoring = False
        if hasattr(self, 'monitor_task'):
            self.monitor_task.cancel()
        
        self.logger.info("✓ 异步性能监控已停止")


# 预定义的监控函数
def create_system_metrics_collector():
    """创建系统指标收集器"""
    def collector():
        process = _get_process_handle()
        
        return {
            'cpu_percent': process.cpu_percent(interval=None),
            'memory_mb': process.memory_info().rss / (1024 * 1024),
            'thread_count': process.num_threads(),
            'fd_count': getattr(process, 'num_fds', lambda: 0)()
        }
    
    return collector


def create_api_metrics_collector(api_call_tracker):
    """创建API指标收集器"""
    def collector():
        return {
            'calls_per_second': api_call_tracker.get_call_rate(),
            'average_response_time': api_call_tracker.get_average_response_time(),
            'error_rate': api_call_tracker.get_error_rate(),
            'active_connections': api_call_tracker.get_active_connections()
        }
    
    return collector


def create_cache_metrics_collector(cache_manager):
    """创建缓存指标收集器"""
    def collector():
        stats = cache_manager.get_stats() if hasattr(cache_manager, 'get_stats') else {}
        return {
            'hit_rate': stats.get('hit_rate', 0),
            'size_mb': stats.get('size_mb', 0),
            'item_count': stats.get('item_count', 0),
            'eviction_rate': stats.get('evictions', 0) / max(1, stats.get('hits', 0) + stats.get('misses', 1))
        }
    
    return collector


def create_database_metrics_collector(db_manager):
    """创建数据库指标收集器"""
    def collector():
        stats = db_manager.get_database_stats() if hasattr(db_manager, 'get_database_stats') else {}
        return {
            'query_rate': stats.get('performance_stats', {}).get('total_queries', 0) / 3600,  # 每小时
            'connection_pool_usage': stats.get('connection_pool_size', 0),
            'cache_hit_rate': stats.get('cache_hit_rate', 0),
            'error_rate': stats.get('performance_stats', {}).get('errors', 0) / max(1, stats.get('performance_stats', {}).get('total_queries', 1))
        }
    
    return collector


def performance_monitor_decorator(monitor: PerformanceMonitor, metric_name: str = None):
    """性能监控装饰器"""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            # 确定指标名称
            name = metric_name or f"{func.__module__}.{func.__name__}"
            
            # 记录开始时间
            start_time = time.time()
            
            try:
                result = func(*args, **kwargs)
                success = True
                return result
            except Exception as e:
                success = False
                raise
            finally:
                duration = time.time() - start_time
                
                # 记录性能指标
                monitor.record_metric(f"function.{name}.duration", duration, "seconds")
                monitor.record_metric(f"function.{name}.success", 1 if success else 0, "boolean")
                
                # 记录内存使用变化
                memory_usage = monitor.process.memory_info().rss / (1024 * 1024)
                monitor.record_metric(f"function.{name}.memory_mb", memory_usage, "MB")
        
        return wrapper
    return decorator


# 使用示例和测试
async def test_performance_monitor():
    """测试性能监控器"""
    import logging
    
    # 设置日志
    logging.basicConfig(level=logging.INFO)
    
    print("📊 性能监控器测试开始...")
    
    # 创建性能监控器
    monitor = PerformanceMonitor(collection_interval=1.0, retention_hours=1)
    
    # 注册系统指标收集器
    monitor.register_collector("system", create_system_metrics_collector())
    
    # 配置告警
    monitor.configure_alert(
        "high_cpu_usage",
        lambda metrics: metrics.get('system.cpu_percent', 0) > 80,
        severity="warning",
        cooldown_minutes=1
    )
    
    monitor.configure_alert(
        "high_memory_usage",
        lambda metrics: metrics.get('system.memory_mb', 0) > 500,
        severity="critical",
        cooldown_minutes=2
    )
    
    try:
        # 测试1: 基本的性能监控
        print("\n1. 测试基本性能监控...")
        
        monitor.start_monitoring()
        
        # 等待一段时间收集指标
        print("开始收集指标...")
        for i in range(5):
            print(f"收集第 {i+1} 轮指标...")
            time.sleep(1)
        
        # 获取当前指标
        current_metrics = monitor.get_current_metrics()
        print(f"当前指标数量: {len(current_metrics)}")
        print(f"CPU使用率: {current_metrics.get('system.cpu_percent', 0):.1f}%")
        print(f"内存使用: {current_metrics.get('system.memory_mb', 0):.1f}MB")
        
        # 测试2: 性能摘要
        print("\n2. 测试性能摘要...")
        
        summary = monitor.get_performance_summary(minutes=1)
        print(f"性能摘要中的指标数量: {len(summary['metrics'])}")
        
        if 'system.cpu_percent' in summary['metrics']:
            cpu_summary = summary['metrics']['system.cpu_percent']
            print(f"CPU统计 - 平均: {cpu_summary['average']:.1f}%, 最大: {cpu_summary['max']:.1f}%")
        
        # 测试3: 性能快照
        print("\n3. 测试性能快照...")
        
        snapshot = monitor.take_snapshot(duration_seconds=3)
        print(f"性能快照持续时间: {snapshot.duration:.2f}秒")
        print(f"快照中的指标变化数量: {len(snapshot.metrics)}")
        
        # 测试4: 瓶颈识别
        print("\n4. 测试瓶颈识别...")
        
        bottlenecks = monitor.identify_bottlenecks(minutes=1)
        print(f"识别的瓶颈数量: {len(bottlenecks)}")
        
        for bottleneck in bottlenecks:
            print(f"瓶颈类型: {bottleneck['type']}, 严重程度: {bottleneck['severity']}")
        
        # 测试5: 自定义指标收集器
        print("\n5. 测试自定义指标收集器...")
        
        # 模拟API调用跟踪器
        class MockAPICallTracker:
            def __init__(self):
                self.calls = 0
                self.errors = 0
            
            def get_call_rate(self):
                self.calls += random.randint(10, 50)
                return self.calls / 3600
            
            def get_average_response_time(self):
                return random.uniform(0.1, 0.5)
            
            def get_error_rate(self):
                self.errors += random.randint(0, 2)
                return self.errors / max(1, self.calls)
            
            def get_active_connections(self):
                return random.randint(5, 20)
        
        api_tracker = MockAPICallTracker()
        monitor.register_collector("api", create_api_metrics_collector(api_tracker))
        
        # 等待收集自定义指标
        time.sleep(2)
        
        current_metrics = monitor.get_current_metrics()
        api_metrics = {k: v for k, v in current_metrics.items() if k.startswith('custom.api.')}
        print(f"API指标数量: {len(api_metrics)}")
        
        # 测试6: 性能监控装饰器
        print("\n6. 测试性能监控装饰器...")
        
        @performance_monitor_decorator(monitor, "test_function")
        def test_function(duration):
            time.sleep(duration)
            return f"函数执行完成 (耗时 {duration}s)"
        
        # 执行测试函数
        result = test_function(0.5)
        print(f"测试函数结果: {result}")
        
        # 检查记录的指标
        time.sleep(1)  # 等待指标记录
        current_metrics = monitor.get_current_metrics()
        function_metrics = {k: v for k, v in current_metrics.items() if k.startswith('function.test_function.')}
        print(f"函数性能指标数量: {len(function_metrics)}")
        
        # 测试7: 监控统计
        print("\n7. 测试监控统计...")
        
        monitoring_stats = monitor.get_monitoring_stats()
        print(f"监控运行时间: {monitoring_stats['uptime_seconds']:.1f}秒")
        print(f"收集的指标总数: {monitoring_stats['metrics_collected']}")
        print(f"触发的告警数量: {monitoring_stats['alerts_triggered']}")
        
        return True
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False
        
    finally:
        # 停止监控
        monitor.stop_monitoring()
        
        # 显示最终统计
        final_stats = monitor.get_monitoring_stats()
        print(f"\n📊 最终监控统计:")
        print(f"总运行时间: {final_stats['uptime_seconds']:.1f}秒")
        print(f"总指标收集: {final_stats['metrics_collected']}")
        print(f"总告警触发: {final_stats['alerts_triggered']}")
        print(f"性能快照数量: {final_stats['snapshots_taken']}")


if __name__ == "__main__":
    # 运行测试
    asyncio.run(test_performance_monitor())
