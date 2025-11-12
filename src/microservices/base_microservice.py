"""
微服务基础架构
提供通用的微服务功能，包括服务发现、健康检查、配置管理等
"""

import asyncio
import aiohttp
import json
import logging
import time
import uuid
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from enum import Enum
import redis.asyncio as redis
from abc import ABC, abstractmethod
import signal
import sys
import os
from pathlib import Path


class ServiceStatus(Enum):
    """服务状态"""
    STARTING = "starting"
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    STOPPING = "stopping"
    STOPPED = "stopped"


@dataclass
class ServiceConfig:
    """微服务配置"""
    service_name: str
    service_id: str
    host: str = "localhost"
    port: int = 8080
    version: str = "1.0.0"
    description: str = ""
    health_check_interval: int = 30
    service_discovery_url: str = "http://localhost:8500"  # Consul默认地址
    redis_url: str = "redis://localhost:6379"
    log_level: str = "INFO"
    max_memory_mb: int = 512
    cpu_limit: float = 2.0
    restart_policy: str = "always"
    dependencies: List[str] = field(default_factory=list)
    tags: Dict[str, str] = field(default_factory=dict)


@dataclass
class HealthCheck:
    """健康检查信息"""
    service_id: str
    status: ServiceStatus
    timestamp: datetime
    checks: Dict[str, Any] = field(default_factory=dict)
    message: str = ""
    latency_ms: float = 0.0


@dataclass
class ServiceMetrics:
    """服务指标"""
    requests_total: int = 0
    requests_success: int = 0
    requests_error: int = 0
    avg_response_time_ms: float = 0.0
    cpu_usage_percent: float = 0.0
    memory_usage_mb: float = 0.0
    active_connections: int = 0
    uptime_seconds: float = 0.0
    error_rate: float = 0.0


class ServiceRegistry:
    """服务注册中心"""
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.logger = logging.getLogger(__name__)
        self._service_cache = {}
        self._cache_ttl = 60  # 60秒缓存
    
    async def register_service(self, config: ServiceConfig) -> bool:
        """注册服务"""
        try:
            service_key = f"service:{config.service_name}:{config.service_id}"
            service_data = {
                'name': config.service_name,
                'id': config.service_id,
                'host': config.host,
                'port': config.port,
                'version': config.version,
                'description': config.description,
                'status': ServiceStatus.STARTING.value,
                'registered_at': datetime.now().isoformat(),
                'last_heartbeat': datetime.now().isoformat(),
                'tags': json.dumps(config.tags),
                'dependencies': json.dumps(config.dependencies)
            }
            
            await self.redis.hset(service_key, mapping=service_data)
            await self.redis.expire(service_key, 300)  # 5分钟过期
            
            # 添加到服务列表
            services_key = f"services:{config.service_name}"
            await self.redis.sadd(services_key, config.service_id)
            
            self.logger.info(f"✓ 服务注册成功: {config.service_name} ({config.service_id})")
            return True
            
        except Exception as e:
            self.logger.error(f"服务注册失败: {e}")
            return False
    
    async def deregister_service(self, service_name: str, service_id: str) -> bool:
        """注销服务"""
        try:
            service_key = f"service:{service_name}:{service_id}"
            await self.redis.delete(service_key)
            
            services_key = f"services:{service_name}"
            await self.redis.srem(services_key, service_id)
            
            self.logger.info(f"✓ 服务注销成功: {service_name} ({service_id})")
            return True
            
        except Exception as e:
            self.logger.error(f"服务注销失败: {e}")
            return False
    
    async def update_service_status(self, service_name: str, service_id: str, 
                                   status: ServiceStatus, metrics: Optional[Dict] = None) -> bool:
        """更新服务状态"""
        try:
            service_key = f"service:{service_name}:{service_id}"
            
            update_data = {
                'status': status.value,
                'last_heartbeat': datetime.now().isoformat()
            }
            
            if metrics:
                update_data['metrics'] = json.dumps(metrics)
            
            await self.redis.hset(service_key, mapping=update_data)
            await self.redis.expire(service_key, 300)
            
            return True
            
        except Exception as e:
            self.logger.error(f"服务状态更新失败: {e}")
            return False
    
    async def discover_service(self, service_name: str) -> List[Dict]:
        """发现服务实例"""
        try:
            services_key = f"services:{service_name}"
            service_ids = await self.redis.smembers(services_key)
            
            services = []
            for service_id in service_ids:
                service_key = f"service:{service_name}:{service_id.decode()}"
                service_data = await self.redis.hgetall(service_key)
                
                if service_data:
                    service_info = {k.decode(): v.decode() for k, v in service_data.items()}
                    
                    # 解析JSON字段
                    if 'tags' in service_info:
                        service_info['tags'] = json.loads(service_info['tags'])
                    if 'dependencies' in service_info:
                        service_info['dependencies'] = json.loads(service_info['dependencies'])
                    if 'metrics' in service_info:
                        service_info['metrics'] = json.loads(service_info['metrics'])
                    
                    services.append(service_info)
            
            # 按健康状态排序
            status_order = {
                ServiceStatus.HEALTHY.value: 0,
                ServiceStatus.DEGRADED.value: 1,
                ServiceStatus.STARTING.value: 2,
                ServiceStatus.UNHEALTHY.value: 3
            }
            
            services.sort(key=lambda x: status_order.get(x.get('status', ''), 4))
            
            return services
            
        except Exception as e:
            self.logger.error(f"服务发现失败: {e}")
            return []
    
    async def get_service_health(self, service_name: str, service_id: str) -> Optional[HealthCheck]:
        """获取服务健康状态"""
        try:
            service_key = f"service:{service_name}:{service_id}"
            service_data = await self.redis.hgetall(service_key)
            
            if service_data:
                data = {k.decode(): v.decode() for k, v in service_data.items()}
                
                return HealthCheck(
                    service_id=service_id,
                    status=ServiceStatus(data.get('status', 'unknown')),
                    timestamp=datetime.fromisoformat(data.get('last_heartbeat', datetime.now().isoformat())),
                    message=data.get('message', ''),
                    latency_ms=float(data.get('latency_ms', 0))
                )
            
            return None
            
        except Exception as e:
            self.logger.error(f"获取服务健康状态失败: {e}")
            return None


class CircuitBreaker:
    """熔断器模式实现"""
    
    def __init__(self, failure_threshold: int = 5, recovery_timeout: int = 60,
                 success_threshold: int = 3):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.success_threshold = success_threshold
        self.logger = logging.getLogger(__name__)
        
        # 状态管理
        self._states = {}  # service_id -> state
        self._failure_counts = {}  # service_id -> count
        self._success_counts = {}  # service_id -> count
        self._last_failure_time = {}  # service_id -> timestamp
        self._state_locks = {}
    
    def _get_lock(self, service_id: str):
        """获取服务锁"""
        if service_id not in self._state_locks:
            self._state_locks[service_id] = asyncio.Lock()
        return self._state_locks[service_id]
    
    async def can_execute(self, service_id: str) -> bool:
        """检查是否可以执行"""
        async with self._get_lock(service_id):
            current_state = self._states.get(service_id, 'closed')
            
            if current_state == 'closed':
                return True
            
            elif current_state == 'open':
                # 检查是否过了恢复时间
                last_failure = self._last_failure_time.get(service_id, 0)
                if time.time() - last_failure > self.recovery_timeout:
                    # 转换到半开状态
                    self._states[service_id] = 'half-open'
                    self._success_counts[service_id] = 0
                    self.logger.info(f"熔断器半开: {service_id}")
                    return True
                return False
            
            elif current_state == 'half-open':
                # 半开状态下允许有限调用
                return True
            
            return False
    
    async def record_success(self, service_id: str):
        """记录成功"""
        async with self._get_lock(service_id):
            current_state = self._states.get(service_id, 'closed')
            
            if current_state == 'half-open':
                self._success_counts[service_id] = self._success_counts.get(service_id, 0) + 1
                
                if self._success_counts[service_id] >= self.success_threshold:
                    # 关闭熔断器
                    self._states[service_id] = 'closed'
                    self._failure_counts[service_id] = 0
                    self.logger.info(f"熔断器关闭: {service_id}")
            
            elif current_state == 'closed':
                # 重置失败计数
                self._failure_counts[service_id] = 0
    
    async def record_failure(self, service_id: str):
        """记录失败"""
        async with self._get_lock(service_id):
            current_state = self._states.get(service_id, 'closed')
            
            if current_state == 'closed':
                self._failure_counts[service_id] = self._failure_counts.get(service_id, 0) + 1
                self._last_failure_time[service_id] = time.time()
                
                if self._failure_counts[service_id] >= self.failure_threshold:
                    # 打开熔断器
                    self._states[service_id] = 'open'
                    self.logger.warning(f"熔断器打开: {service_id}")
            
            elif current_state == 'half-open':
                # 半开状态下失败，重新打开熔断器
                self._states[service_id] = 'open'
                self._last_failure_time[service_id] = time.time()
                self.logger.warning(f"熔断器重新打开: {service_id}")
    
    def get_state(self, service_id: str) -> str:
        """获取熔断器状态"""
        return self._states.get(service_id, 'closed')


class BaseMicroservice(ABC):
    """微服务基类"""
    
    def __init__(self, config: ServiceConfig):
        self.config = config
        self.logger = logging.getLogger(f"{config.service_name}")
        
        # 组件初始化
        self.redis_client = None
        self.service_registry = None
        self.circuit_breaker = None
        self.metrics = ServiceMetrics()
        
        # 状态管理
        self.status = ServiceStatus.STARTING
        self.start_time = datetime.now()
        self.last_heartbeat = datetime.now()
        
        # 任务管理
        self._tasks = []
        self._shutdown_event = asyncio.Event()
        
        # 设置日志
        self._setup_logging()
        
        self.logger.info(f"🚀 初始化微服务: {config.service_name} v{config.version}")
    
    def _setup_logging(self):
        """设置日志配置"""
        logging.basicConfig(
            level=getattr(logging, self.config.log_level.upper()),
            format=f'%(asctime)s - {self.config.service_name} - %(levelname)s - %(message)s',
            handlers=[
                logging.StreamHandler(),
                logging.FileHandler(f"logs/{self.config.service_name}.log")
            ]
        )
    
    async def initialize(self):
        """初始化服务组件"""
        try:
            # 初始化Redis连接
            self.redis_client = redis.from_url(self.config.redis_url)
            await self.redis_client.ping()
            
            # 初始化服务注册
            self.service_registry = ServiceRegistry(self.redis_client)
            
            # 初始化熔断器
            self.circuit_breaker = CircuitBreaker()
            
            # 注册自定义指标收集器
            await self._register_metrics_collectors()
            
            # 初始化具体业务组件
            await self._initialize_components()
            
            # 注册服务
            await self.service_registry.register_service(self.config)
            
            self.status = ServiceStatus.HEALTHY
            self.logger.info("✅ 微服务初始化完成")
            
        except Exception as e:
            self.status = ServiceStatus.UNHEALTHY
            self.logger.error(f"❌ 微服务初始化失败: {e}")
            raise
    
    @abstractmethod
    async def _initialize_components(self):
        """初始化具体业务组件（子类实现）"""
        pass
    
    async def _register_metrics_collectors(self):
        """注册指标收集器"""
        # 基础系统指标
        async def system_metrics_collector():
            import psutil
            process = psutil.Process()
            memory_info = process.memory_info()
            
            return {
                'cpu_usage_percent': process.cpu_percent(),
                'memory_usage_mb': memory_info.rss / (1024 * 1024),
                'thread_count': process.num_threads(),
                'uptime_seconds': (datetime.now() - self.start_time).total_seconds()
            }
        
        # 业务指标
        async def business_metrics_collector():
            return {
                'requests_total': self.metrics.requests_total,
                'requests_success': self.metrics.requests_success,
                'requests_error': self.metrics.requests_error,
                'error_rate': self.metrics.error_rate,
                'avg_response_time_ms': self.metrics.avg_response_time_ms
            }
        
        # 注册收集器（具体实现可以在子类中覆盖）
        self._system_metrics_collector = system_metrics_collector
        self._business_metrics_collector = business_metrics_collector
    
    async def start(self):
        """启动微服务"""
        try:
            self.logger.info("🚀 启动微服务...")
            
            # 启动后台任务
            self._tasks.extend([
                asyncio.create_task(self._heartbeat_loop()),
                asyncio.create_task(self._metrics_collection_loop()),
                asyncio.create_task(self._health_check_loop()),
                asyncio.create_task(self._business_logic_loop())
            ])
            
            # 启动具体业务逻辑
            await self._start_business_logic()
            
            self.logger.info("✅ 微服务启动完成")
            
            # 等待关闭信号
            await self._shutdown_event.wait()
            
        except Exception as e:
            self.logger.error(f"❌ 微服务启动失败: {e}")
            raise
    
    @abstractmethod
    async def _start_business_logic(self):
        """启动具体业务逻辑（子类实现）"""
        pass
    
    @abstractmethod
    async def _business_logic_loop(self):
        """业务逻辑主循环（子类实现）"""
        pass
    
    async def _heartbeat_loop(self):
        """心跳循环"""
        while not self._shutdown_event.is_set():
            try:
                await self._send_heartbeat()
                await asyncio.sleep(30)  # 30秒心跳
            except Exception as e:
                self.logger.error(f"心跳发送失败: {e}")
                await asyncio.sleep(5)
    
    async def _send_heartbeat(self):
        """发送心跳"""
        try:
            self.last_heartbeat = datetime.now()
            
            # 收集当前指标
            system_metrics = await self._system_metrics_collector()
            business_metrics = await self._business_metrics_collector()
            
            all_metrics = {**system_metrics, **business_metrics}
            
            # 更新服务状态
            await self.service_registry.update_service_status(
                self.config.service_name,
                self.config.service_id,
                self.status,
                all_metrics
            )
            
            self.logger.debug(f"💓 心跳发送成功: {self.config.service_id}")
            
        except Exception as e:
            self.logger.error(f"心跳发送异常: {e}")
    
    async def _metrics_collection_loop(self):
        """指标收集循环"""
        while not self._shutdown_event.is_set():
            try:
                # 收集系统指标
                system_metrics = await self._system_metrics_collector()
                
                # 更新内存指标
                self.metrics.memory_usage_mb = system_metrics.get('memory_usage_mb', 0)
                self.metrics.cpu_usage_percent = system_metrics.get('cpu_usage_percent', 0)
                self.metrics.uptime_seconds = system_metrics.get('uptime_seconds', 0)
                
                # 检查内存限制
                if self.metrics.memory_usage_mb > self.config.max_memory_mb:
                    self.logger.warning(f"内存使用超过限制: {self.metrics.memory_usage_mb}MB > {self.config.max_memory_mb}MB")
                    await self._handle_memory_pressure()
                
                await asyncio.sleep(10)  # 10秒收集一次
                
            except Exception as e:
                self.logger.error(f"指标收集异常: {e}")
                await asyncio.sleep(5)
    
    async def _health_check_loop(self):
        """健康检查循环"""
        while not self._shutdown_event.is_set():
            try:
                await self._perform_health_check()
                await asyncio.sleep(self.config.health_check_interval)
            except Exception as e:
                self.logger.error(f"健康检查异常: {e}")
                await asyncio.sleep(5)
    
    async def _perform_health_check(self):
        """执行健康检查"""
        try:
            start_time = time.time()
            
            # 检查依赖服务
            dependencies_healthy = await self._check_dependencies()
            
            # 检查自身健康状态
            self_healthy = await self._check_self_health()
            
            # 检查资源使用
            resource_healthy = await self._check_resource_usage()
            
            latency_ms = (time.time() - start_time) * 1000
            
            # 确定整体状态
            if not dependencies_healthy:
                new_status = ServiceStatus.DEGRADED
                message = "依赖服务异常"
            elif not self_healthy:
                new_status = ServiceStatus.UNHEALTHY
                message = "服务自身异常"
            elif not resource_healthy:
                new_status = ServiceStatus.DEGRADED
                message = "资源使用异常"
            else:
                new_status = ServiceStatus.HEALTHY
                message = "服务健康"
            
            # 更新状态
            if new_status != self.status:
                self.status = new_status
                self.logger.info(f"服务状态变更: {self.status.value} - {message}")
            
            # 记录健康检查信息
            health_info = {
                'dependencies_healthy': dependencies_healthy,
                'self_healthy': self_healthy,
                'resource_healthy': resource_healthy,
                'latency_ms': latency_ms,
                'message': message
            }
            
            # 可以在这里添加更多的健康检查逻辑
            await self._additional_health_checks(health_info)
            
        except Exception as e:
            self.logger.error(f"健康检查执行失败: {e}")
            self.status = ServiceStatus.UNHEALTHY
    
    async def _check_dependencies(self) -> bool:
        """检查依赖服务"""
        if not self.config.dependencies:
            return True
        
        for dependency in self.config.dependencies:
            try:
                services = await self.service_registry.discover_service(dependency)
                healthy_services = [s for s in services if s.get('status') == ServiceStatus.HEALTHY.value]
                
                if not healthy_services:
                    self.logger.warning(f"依赖服务异常: {dependency}")
                    return False
                    
            except Exception as e:
                self.logger.error(f"检查依赖服务失败 {dependency}: {e}")
                return False
        
        return True
    
    async def _check_self_health(self) -> bool:
        """检查自身健康状态"""
        # 这里可以添加具体的业务健康检查逻辑
        try:
            # 检查关键组件状态
            if self.redis_client is None:
                return False
            
            # 检查Redis连接
            await self.redis_client.ping()
            
            return True
            
        except Exception as e:
            self.logger.error(f"自身健康检查失败: {e}")
            return False
    
    async def _check_resource_usage(self) -> bool:
        """检查资源使用情况"""
        try:
            # 检查内存使用
            if self.metrics.memory_usage_mb > self.config.max_memory_mb * 0.9:  # 90%阈值
                self.logger.warning(f"内存使用过高: {self.metrics.memory_usage_mb}MB")
                return False
            
            # 检查CPU使用
            if self.metrics.cpu_usage_percent > 95:  # 95%阈值
                self.logger.warning(f"CPU使用过高: {self.metrics.cpu_usage_percent}%")
                return False
            
            return True
            
        except Exception as e:
            self.logger.error(f"资源使用检查失败: {e}")
            return False
    
    async def _additional_health_checks(self, health_info: Dict):
        """额外的健康检查（子类可覆盖）"""
        pass
    
    async def _handle_memory_pressure(self):
        """处理内存压力"""
        self.logger.warning("处理内存压力...")
        # 这里可以实现内存清理逻辑
        # 例如：清理缓存、释放资源等
    
    async def shutdown(self, graceful: bool = True):
        """关闭服务"""
        self.logger.info(f"🛑 正在关闭微服务 (优雅: {graceful})...")
        
        self.status = ServiceStatus.STOPPING
        
        try:
            # 注销服务
            await self.service_registry.deregister_service(
                self.config.service_name,
                self.config.service_id
            )
            
            if graceful:
                # 优雅关闭
                await self._graceful_shutdown()
            else:
                # 强制关闭
                await self._force_shutdown()
            
            self.status = ServiceStatus.STOPPED
            self._shutdown_event.set()
            
            self.logger.info("✅ 微服务关闭完成")
            
        except Exception as e:
            self.logger.error(f"微服务关闭失败: {e}")
    
    async def _graceful_shutdown(self):
        """优雅关闭"""
        # 等待正在进行的请求完成
        wait_time = 30  # 最多等待30秒
        start_time = time.time()
        
        while (self.metrics.active_connections > 0 and 
               time.time() - start_time < wait_time):
            self.logger.info(f"等待活跃连接完成: {self.metrics.active_connections}")
            await asyncio.sleep(1)
        
        # 取消所有后台任务
        for task in self._tasks:
            if not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        
        # 关闭连接
        if self.redis_client:
            await self.redis_client.close()
    
    async def _force_shutdown(self):
        """强制关闭"""
        # 立即取消所有任务
        for task in self._tasks:
            if not task.done():
                task.cancel()
        
        # 关闭连接
        if self.redis_client:
            await self.redis_client.close()


# 使用示例
class ExampleMicroservice(BaseMicroservice):
    """示例微服务"""
    
    def __init__(self):
        config = ServiceConfig(
            service_name="example-service",
            service_id=f"example-{uuid.uuid4().hex[:8]}",
            host="localhost",
            port=8081,
            version="1.0.0",
            description="示例微服务",
            dependencies=["redis", "database"]
        )
        
        super().__init__(config)
    
    async def _initialize_components(self):
        """初始化示例组件"""
        self.logger.info("初始化示例组件...")
        # 这里可以初始化具体的业务组件
    
    async def _start_business_logic(self):
        """启动业务逻辑"""
        self.logger.info("启动示例业务逻辑...")
        # 这里可以启动具体的业务逻辑
    
    async def _business_logic_loop(self):
        """业务逻辑主循环"""
        self.logger.info("示例业务逻辑循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 模拟业务处理
                self.logger.info("处理业务逻辑...")
                
                # 更新指标
                self.metrics.requests_total += 1
                self.metrics.requests_success += 1
                
                await asyncio.sleep(10)  # 每10秒处理一次
                
            except Exception as e:
                self.logger.error(f"业务逻辑处理失败: {e}")
                self.metrics.requests_error += 1
                await asyncio.sleep(5)


async def main():
    """主函数"""
    # 设置日志
    logging.basicConfig(level=logging.INFO)
    
    # 创建示例微服务
    service = ExampleMicroservice()
    
    try:
        # 初始化
        await service.initialize()
        
        # 启动服务
        await service.start()
        
    except KeyboardInterrupt:
        print("\n收到中断信号，正在关闭服务...")
        await service.shutdown(graceful=True)
    
    except Exception as e:
        print(f"服务运行错误: {e}")
        await service.shutdown(graceful=False)


if __name__ == "__main__":
    asyncio.run(main())