"""
微服务编排服务
协调所有微服务的运行、监控服务健康状况、处理服务间通信
"""

import asyncio
import json
import logging
import time
from typing import Dict, List, Optional, Any, Callable
from datetime import datetime, timedelta
from dataclasses import dataclass
from enum import Enum
import redis.asyncio as redis
import aiohttp
from collections import defaultdict, deque
import uuid

from microservices.base_microservice import BaseMicroservice, ServiceConfig, ServiceStatus


class OrchestrationStatus(Enum):
    """编排状态"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ServiceHealthStatus(Enum):
    """服务健康状态"""
    HEALTHY = "healthy"
    UNHEALTHY = "unhealthy"
    DEGRADED = "degraded"
    UNKNOWN = "unknown"


@dataclass
class ServiceInstance:
    """服务实例"""
    service_id: str
    service_name: str
    service_type: str
    host: str
    port: int
    status: ServiceStatus
    health_status: ServiceHealthStatus
    last_heartbeat: int
    startup_time: int
    dependencies: List[str]
    metadata: Dict[str, Any]


@dataclass
class WorkflowDefinition:
    """工作流定义"""
    workflow_id: str
    name: str
    description: str
    tasks: List[Dict[str, Any]]
    dependencies: Dict[str, List[str]]
    timeout: int
    retry_policy: Dict[str, Any]
    created_at: int


@dataclass
class WorkflowExecution:
    """工作流执行"""
    execution_id: str
    workflow_id: str
    status: OrchestrationStatus
    current_tasks: List[str]
    completed_tasks: List[str]
    failed_tasks: List[str]
    start_time: int
    end_time: Optional[int]
    context: Dict[str, Any]
    results: Dict[str, Any]


class ServiceDiscovery:
    """服务发现"""
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.logger = logging.getLogger(__name__)
        self.services: Dict[str, ServiceInstance] = {}
    
    async def initialize(self):
        """初始化服务发现"""
        self.logger.info("初始化服务发现...")
    
    async def register_service(self, service_instance: ServiceInstance) -> bool:
        """注册服务"""
        try:
            key = f"service_registry:{service_instance.service_id}"
            value = json.dumps({
                'service_id': service_instance.service_id,
                'service_name': service_instance.service_name,
                'service_type': service_instance.service_type,
                'host': service_instance.host,
                'port': service_instance.port,
                'status': service_instance.status.value,
                'health_status': service_instance.health_status.value,
                'last_heartbeat': service_instance.last_heartbeat,
                'startup_time': service_instance.startup_time,
                'dependencies': service_instance.dependencies,
                'metadata': service_instance.metadata
            })
            
            await self.redis.setex(key, 60, value)  # 60秒过期，需要定期心跳
            
            self.services[service_instance.service_id] = service_instance
            
            self.logger.info(f"✅ 服务注册成功: {service_instance.service_name} ({service_instance.service_id})")
            return True
            
        except Exception as e:
            self.logger.error(f"服务注册失败: {e}")
            return False
    
    async def unregister_service(self, service_id: str) -> bool:
        """注销服务"""
        try:
            key = f"service_registry:{service_id}"
            await self.redis.delete(key)
            
            if service_id in self.services:
                del self.services[service_id]
            
            self.logger.info(f"✅ 服务注销成功: {service_id}")
            return True
            
        except Exception as e:
            self.logger.error(f"服务注销失败: {e}")
            return False
    
    async def discover_services(self, service_type: Optional[str] = None) -> List[ServiceInstance]:
        """发现服务"""
        try:
            # 获取所有注册的服务
            pattern = "service_registry:*"
            keys = await self.redis.keys(pattern)
            
            discovered_services = []
            
            for key in keys:
                value = await self.redis.get(key)
                if value:
                    data = json.loads(value.decode())
                    
                    # 过滤指定类型的服务
                    if service_type and data.get('service_type') != service_type:
                        continue
                    
                    service_instance = ServiceInstance(
                        service_id=data['service_id'],
                        service_name=data['service_name'],
                        service_type=data['service_type'],
                        host=data['host'],
                        port=data['port'],
                        status=ServiceStatus(data['status']),
                        health_status=ServiceHealthStatus(data['health_status']),
                        last_heartbeat=data['last_heartbeat'],
                        startup_time=data['startup_time'],
                        dependencies=data['dependencies'],
                        metadata=data.get('metadata', {})
                    )
                    
                    discovered_services.append(service_instance)
            
            return discovered_services
            
        except Exception as e:
            self.logger.error(f"服务发现失败: {e}")
            return []
    
    async def get_service_by_id(self, service_id: str) -> Optional[ServiceInstance]:
        """根据ID获取服务"""
        return self.services.get(service_id)
    
    async def get_healthy_services(self, service_type: Optional[str] = None) -> List[ServiceInstance]:
        """获取健康的服务"""
        all_services = await self.discover_services(service_type)
        
        healthy_services = [
            service for service in all_services
            if service.health_status == ServiceHealthStatus.HEALTHY 
            and service.status == ServiceStatus.RUNNING
        ]
        
        return healthy_services


class LoadBalancer:
    """负载均衡器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.algorithm = "round_robin"
        self.current_index = defaultdict(int)
    
    async def select_service(self, services: List[ServiceInstance], 
                           algorithm: str = "round_robin") -> Optional[ServiceInstance]:
        """选择服务实例"""
        try:
            if not services:
                return None
            
            if algorithm == "round_robin":
                return await self._round_robin_selection(services)
            elif algorithm == "least_connections":
                return await self._least_connections_selection(services)
            elif algorithm == "random":
                return await self._random_selection(services)
            else:
                return await self._round_robin_selection(services)
                
        except Exception as e:
            self.logger.error(f"服务选择失败: {e}")
            return None
    
    async def _round_robin_selection(self, services: List[ServiceInstance]) -> ServiceInstance:
        """轮询选择"""
        service_type = services[0].service_type
        
        # 获取当前索引
        index = self.current_index.get(service_type, 0)
        
        # 选择服务
        selected_service = services[index % len(services)]
        
        # 更新索引
        self.current_index[service_type] = (index + 1) % len(services)
        
        return selected_service
    
    async def _least_connections_selection(self, services: List[ServiceInstance]) -> ServiceInstance:
        """最少连接数选择"""
        # 简化实现，选择第一个健康的服务
        return services[0] if services else None
    
    async def _random_selection(self, services: List[ServiceInstance]) -> ServiceInstance:
        """随机选择"""
        import random
        return random.choice(services) if services else None


class HealthChecker:
    """健康检查器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.health_checks: Dict[str, Dict[str, Any]] = {}
    
    async def check_service_health(self, service_instance: ServiceInstance) -> ServiceHealthStatus:
        """检查服务健康状态"""
        try:
            # 构建健康检查URL
            health_url = f"http://{service_instance.host}:{service_instance.port}/health"
            
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
                async with session.get(health_url) as response:
                    if response.status == 200:
                        health_data = await response.json()
                        
                        # 解析健康状态
                        if health_data.get('status') == 'healthy':
                            return ServiceHealthStatus.HEALTHY
                        elif health_data.get('status') == 'degraded':
                            return ServiceHealthStatus.DEGRADED
                        else:
                            return ServiceHealthStatus.UNHEALTHY
                    else:
                        return ServiceHealthStatus.UNHEALTHY
                        
        except Exception as e:
            self.logger.error(f"健康检查失败 {service_instance.service_id}: {e}")
            return ServiceHealthStatus.UNKNOWN
    
    async def perform_deep_health_check(self, service_instance: ServiceInstance) -> Dict[str, Any]:
        """执行深度健康检查"""
        try:
            health_result = {
                'service_id': service_instance.service_id,
                'timestamp': int(time.time() * 1000),
                'basic_health': await self.check_service_health(service_instance),
                'dependency_health': await self._check_dependencies(service_instance),
                'performance_metrics': await self._check_performance_metrics(service_instance),
                'resource_usage': await self._check_resource_usage(service_instance)
            }
            
            # 综合健康评估
            health_score = self._calculate_health_score(health_result)
            health_result['overall_score'] = health_score
            health_result['recommendations'] = self._generate_health_recommendations(health_result)
            
            return health_result
            
        except Exception as e:
            self.logger.error(f"深度健康检查失败 {service_instance.service_id}: {e}")
            return {
                'service_id': service_instance.service_id,
                'timestamp': int(time.time() * 1000),
                'error': str(e),
                'overall_score': 0.0
            }
    
    async def _check_dependencies(self, service_instance: ServiceInstance) -> Dict[str, Any]:
        """检查依赖项健康状态"""
        try:
            dependency_health = {}
            
            for dependency in service_instance.dependencies:
                # 简化实现，假设可以检查依赖项
                dependency_health[dependency] = {
                    'status': 'healthy',
                    'latency': np.random.uniform(10, 100),  # 模拟延迟
                    'availability': 0.99
                }
            
            return dependency_health
            
        except Exception as e:
            self.logger.error(f"检查依赖项失败: {e}")
            return {}
    
    async def _check_performance_metrics(self, service_instance: ServiceInstance) -> Dict[str, Any]:
        """检查性能指标"""
        try:
            # 获取性能指标
            metrics_url = f"http://{service_instance.host}:{service_instance.port}/metrics"
            
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
                async with session.get(metrics_url) as response:
                    if response.status == 200:
                        metrics = await response.json()
                        return {
                            'response_time': metrics.get('response_time', 100),
                            'throughput': metrics.get('throughput', 100),
                            'error_rate': metrics.get('error_rate', 0.01),
                            'cpu_usage': metrics.get('cpu_usage', 0.5),
                            'memory_usage': metrics.get('memory_usage', 0.6)
                        }
                    else:
                        # 返回模拟数据
                        return {
                            'response_time': np.random.uniform(50, 200),
                            'throughput': np.random.uniform(50, 200),
                            'error_rate': np.random.uniform(0.001, 0.1),
                            'cpu_usage': np.random.uniform(0.2, 0.8),
                            'memory_usage': np.random.uniform(0.3, 0.9)
                        }
                        
        except Exception as e:
            self.logger.error(f"检查性能指标失败: {e}")
            return {
                'response_time': 999,
                'throughput': 0,
                'error_rate': 1.0,
                'cpu_usage': 1.0,
                'memory_usage': 1.0
            }
    
    async def _check_resource_usage(self, service_instance: ServiceInstance) -> Dict[str, Any]:
        """检查资源使用情况"""
        try:
            # 模拟资源使用数据
            return {
                'cpu_usage': np.random.uniform(0.2, 0.8),
                'memory_usage': np.random.uniform(0.3, 0.9),
                'disk_usage': np.random.uniform(0.4, 0.8),
                'network_io': np.random.uniform(100, 1000)
            }
            
        except Exception as e:
            self.logger.error(f"检查资源使用失败: {e}")
            return {}
    
    def _calculate_health_score(self, health_result: Dict[str, Any]) -> float:
        """计算健康分数"""
        try:
            score = 1.0
            
            # 基础健康状态
            basic_health = health_result.get('basic_health', ServiceHealthStatus.UNKNOWN)
            if basic_health == ServiceHealthStatus.HEALTHY:
                score *= 1.0
            elif basic_health == ServiceHealthStatus.DEGRADED:
                score *= 0.7
            elif basic_health == ServiceHealthStatus.UNHEALTHY:
                score *= 0.3
            else:
                score *= 0.5
            
            # 性能指标
            metrics = health_result.get('performance_metrics', {})
            
            # 响应时间 (分数越高越好)
            response_time = metrics.get('response_time', 1000)
            if response_time < 100:
                score *= 1.0
            elif response_time < 500:
                score *= 0.9
            else:
                score *= 0.7
            
            # 错误率 (分数越高越好)
            error_rate = metrics.get('error_rate', 0.1)
            if error_rate < 0.01:
                score *= 1.0
            elif error_rate < 0.05:
                score *= 0.9
            else:
                score *= 0.6
            
            # 资源使用 (适度使用最好)
            resource_usage = health_result.get('resource_usage', {})
            cpu_usage = resource_usage.get('cpu_usage', 0.5)
            memory_usage = resource_usage.get('memory_usage', 0.5)
            
            # CPU使用率评分
            if cpu_usage < 0.8:
                score *= 1.0
            elif cpu_usage < 0.9:
                score *= 0.9
            else:
                score *= 0.7
            
            # 内存使用率评分
            if memory_usage < 0.8:
                score *= 1.0
            elif memory_usage < 0.9:
                score *= 0.9
            else:
                score *= 0.7
            
            return max(0.0, min(1.0, score))
            
        except Exception as e:
            self.logger.error(f"计算健康分数失败: {e}")
            return 0.0
    
    def _generate_health_recommendations(self, health_result: Dict[str, Any]) -> List[str]:
        """生成健康建议"""
        recommendations = []
        
        try:
            # 基础健康状态建议
            basic_health = health_result.get('basic_health', ServiceHealthStatus.UNKNOWN)
            if basic_health != ServiceHealthStatus.HEALTHY:
                recommendations.append("Check service logs for errors")
            
            # 性能建议
            metrics = health_result.get('performance_metrics', {})
            
            response_time = metrics.get('response_time', 1000)
            if response_time > 500:
                recommendations.append("High response time detected - consider scaling")
            
            error_rate = metrics.get('error_rate', 0.1)
            if error_rate > 0.05:
                recommendations.append("High error rate - investigate error patterns")
            
            # 资源使用建议
            resource_usage = health_result.get('resource_usage', {})
            
            cpu_usage = resource_usage.get('cpu_usage', 0.5)
            if cpu_usage > 0.8:
                recommendations.append("High CPU usage - optimize code or scale horizontally")
            
            memory_usage = resource_usage.get('memory_usage', 0.5)
            if memory_usage > 0.8:
                recommendations.append("High memory usage - check for memory leaks")
            
            # 依赖项建议
            dependency_health = health_result.get('dependency_health', {})
            for dep, health in dependency_health.items():
                if health.get('status') != 'healthy':
                    recommendations.append(f"Dependency {dep} is unhealthy")
            
            return recommendations
            
        except Exception as e:
            self.logger.error(f"生成健康建议失败: {e}")
            return ["Health check failed - manual investigation required"]


class WorkflowEngine:
    """工作流引擎"""
    
    def __init__(self, service_discovery: ServiceDiscovery):
        self.service_discovery = service_discovery
        self.logger = logging.getLogger(__name__)
        self.workflows: Dict[str, WorkflowDefinition] = {}
        self.executions: Dict[str, WorkflowExecution] = {}
    
    async def register_workflow(self, workflow: WorkflowDefinition) -> bool:
        """注册工作流"""
        try:
            self.workflows[workflow.workflow_id] = workflow
            self.logger.info(f"✅ 工作流注册成功: {workflow.name} ({workflow.workflow_id})")
            return True
            
        except Exception as e:
            self.logger.error(f"工作流注册失败: {e}")
            return False
    
    async def execute_workflow(self, workflow_id: str, context: Dict[str, Any] = None) -> Optional[str]:
        """执行工作流"""
        try:
            workflow = self.workflows.get(workflow_id)
            
            if not workflow:
                self.logger.error(f"工作流未找到: {workflow_id}")
                return None
            
            # 创建执行实例
            execution_id = str(uuid.uuid4())
            execution = WorkflowExecution(
                execution_id=execution_id,
                workflow_id=workflow_id,
                status=OrchestrationStatus.PENDING,
                current_tasks=[],
                completed_tasks=[],
                failed_tasks=[],
                start_time=int(time.time() * 1000),
                end_time=None,
                context=context or {},
                results={}
            )
            
            self.executions[execution_id] = execution
            
            # 启动工作流执行
            asyncio.create_task(self._execute_workflow_tasks(execution_id, workflow))
            
            self.logger.info(f"工作流执行启动: {execution_id}")
            return execution_id
            
        except Exception as e:
            self.logger.error(f"工作流执行失败: {e}")
            return None
    
    async def _execute_workflow_tasks(self, execution_id: str, workflow: WorkflowDefinition):
        """执行工作流任务"""
        try:
            execution = self.executions.get(execution_id)
            
            if not execution:
                return
            
            execution.status = OrchestrationStatus.RUNNING
            
            # 按依赖关系排序任务
            sorted_tasks = self._topological_sort(workflow.tasks, workflow.dependencies)
            
            for task in sorted_tasks:
                try:
                    # 检查任务是否可以执行（依赖项是否完成）
                    if not await self._can_execute_task(task, execution):
                        continue
                    
                    # 执行任务
                    task_result = await self._execute_task(task, execution)
                    
                    if task_result.get('success'):
                        execution.completed_tasks.append(task['task_id'])
                        execution.results[task['task_id']] = task_result
                        self.logger.info(f"任务执行成功: {task['task_id']} (执行ID: {execution_id})")
                    else:
                        execution.failed_tasks.append(task['task_id'])
                        self.logger.error(f"任务执行失败: {task['task_id']} (执行ID: {execution_id})")
                        
                        # 根据重试策略处理失败
                        if not await self._handle_task_failure(task, execution, workflow.retry_policy):
                            execution.status = OrchestrationStatus.FAILED
                            execution.end_time = int(time.time() * 1000)
                            return
                    
                except Exception as e:
                    self.logger.error(f"执行任务 {task['task_id']} 异常: {e}")
                    execution.failed_tasks.append(task['task_id'])
                    execution.status = OrchestrationStatus.FAILED
                    execution.end_time = int(time.time() * 1000)
                    return
            
            # 工作流执行完成
            execution.status = OrchestrationStatus.COMPLETED
            execution.end_time = int(time.time() * 1000)
            
            self.logger.info(f"工作流执行完成: {execution_id}")
            
        except Exception as e:
            self.logger.error(f"工作流执行任务异常: {e}")
            if execution:
                execution.status = OrchestrationStatus.FAILED
                execution.end_time = int(time.time() * 1000)
    
    async def _execute_task(self, task: Dict[str, Any], execution: WorkflowExecution) -> Dict[str, Any]:
        """执行单个任务"""
        try:
            task_type = task.get('type')
            
            if task_type == 'api_call':
                return await self._execute_api_task(task, execution)
            elif task_type == 'data_processing':
                return await self._execute_data_processing_task(task, execution)
            elif task_type == 'notification':
                return await self._execute_notification_task(task, execution)
            else:
                return {'success': False, 'error': f'Unknown task type: {task_type}'}
                
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    async def _execute_api_task(self, task: Dict[str, Any], execution: WorkflowExecution) -> Dict[str, Any]:
        """执行API任务"""
        try:
            service_type = task.get('service_type')
            endpoint = task.get('endpoint')
            method = task.get('method', 'GET')
            payload = task.get('payload', {})
            
            # 发现健康的服务实例
            healthy_services = await self.service_discovery.get_healthy_services(service_type)
            
            if not healthy_services:
                return {'success': False, 'error': f'No healthy services found for type: {service_type}'}
            
            # 选择服务实例（简单的轮询）
            service_instance = healthy_services[0]
            
            # 构建请求URL
            url = f"http://{service_instance.host}:{service_instance.port}{endpoint}"
            
            # 发送请求
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
                if method.upper() == 'GET':
                    async with session.get(url, params=payload) as response:
                        if response.status == 200:
                            result = await response.json()
                            return {'success': True, 'data': result}
                        else:
                            return {'success': False, 'error': f'HTTP {response.status}'}
                
                elif method.upper() == 'POST':
                    async with session.post(url, json=payload) as response:
                        if response.status == 200:
                            result = await response.json()
                            return {'success': True, 'data': result}
                        else:
                            return {'success': False, 'error': f'HTTP {response.status}'}
                
                else:
                    return {'success': False, 'error': f'Unsupported method: {method}'}
                    
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    async def _execute_data_processing_task(self, task: Dict[str, Any], execution: WorkflowExecution) -> Dict[str, Any]:
        """执行数据处理任务"""
        try:
            # 简化的数据处理任务
            operation = task.get('operation')
            input_data = task.get('input_data', {})
            
            if operation == 'aggregate':
                # 聚合数据
                result = {'aggregated': True, 'count': len(input_data)}
                return {'success': True, 'data': result}
            
            elif operation == 'filter':
                # 过滤数据
                result = {'filtered': True, 'original_count': len(input_data), 'filtered_count': len(input_data)}
                return {'success': True, 'data': result}
            
            else:
                return {'success': False, 'error': f'Unknown operation: {operation}'}
                
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    async def _execute_notification_task(self, task: Dict[str, Any], execution: WorkflowExecution) -> Dict[str, Any]:
        """执行通知任务"""
        try:
            notification_type = task.get('notification_type')
            message = task.get('message')
            recipients = task.get('recipients', [])
            
            # 模拟通知发送
            self.logger.info(f"发送通知: {message} 到 {recipients}")
            
            return {'success': True, 'message': 'Notification sent'}
            
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def _topological_sort(self, tasks: List[Dict], dependencies: Dict[str, List[str]]) -> List[Dict]:
        """拓扑排序任务"""
        try:
            # 构建任务映射
            task_map = {task['task_id']: task for task in tasks}
            
            # 计算入度
            in_degree = defaultdict(int)
            for task in tasks:
                task_id = task['task_id']
                in_degree[task_id] = 0
            
            for task_id, deps in dependencies.items():
                for dep in deps:
                    in_degree[task_id] += 1
            
            # 找到入度为0的任务
            queue = [task for task in tasks if in_degree[task['task_id']] == 0]
            result = []
            
            while queue:
                current_task = queue.pop(0)
                result.append(current_task)
                
                # 减少依赖当前任务的入度
                current_id = current_task['task_id']
                for task_id, deps in dependencies.items():
                    if current_id in deps:
                        in_degree[task_id] -= 1
                        if in_degree[task_id] == 0:
                            queue.append(task_map[task_id])
            
            return result
            
        except Exception as e:
            self.logger.error(f"拓扑排序失败: {e}")
            return tasks
    
    async def _can_execute_task(self, task: Dict[str, Any], execution: WorkflowExecution) -> bool:
        """检查任务是否可以执行"""
        try:
            task_id = task['task_id']
            dependencies = task.get('dependencies', [])
            
            # 检查所有依赖项是否已完成
            for dep in dependencies:
                if dep not in execution.completed_tasks:
                    return False
            
            return True
            
        except Exception as e:
            self.logger.error(f"检查任务执行条件失败: {e}")
            return False
    
    async def _handle_task_failure(self, task: Dict[str, Any], execution: WorkflowExecution, 
                                 retry_policy: Dict[str, Any]) -> bool:
        """处理任务失败"""
        try:
            max_retries = retry_policy.get('max_retries', 3)
            retry_delay = retry_policy.get('retry_delay', 1000)
            
            # 获取当前重试次数
            task_id = task['task_id']
            retry_count = execution.context.get(f"retry_count_{task_id}", 0)
            
            if retry_count < max_retries:
                # 增加重试计数
                execution.context[f"retry_count_{task_id}"] = retry_count + 1
                
                # 延迟重试
                await asyncio.sleep(retry_delay / 1000)
                
                self.logger.info(f"任务重试: {task_id} (第 {retry_count + 1} 次)")
                return True
            else:
                self.logger.error(f"任务重试次数已达上限: {task_id}")
                return False
                
        except Exception as e:
            self.logger.error(f"处理任务失败异常: {e}")
            return False
    
    async def get_workflow_status(self, execution_id: str) -> Optional[WorkflowExecution]:
        """获取工作流执行状态"""
        return self.executions.get(execution_id)


class OrchestrationService(BaseMicroservice):
    """编排服务"""
    
    def __init__(self):
        service_id = f"orchestration-{uuid.uuid4().hex[:8]}"
        config = ServiceConfig(
            service_name="orchestration",
            service_id=service_id,
            host="localhost",
            port=8091,
            version="2.0.0",
            description="微服务编排服务 - 服务发现、负载均衡、健康检查、工作流编排",
            dependencies=["redis"],
            tags={
                "type": "orchestration",
                "capabilities": "service_discovery,load_balancing,health_checking,workflow_orchestration",
                "service_management": "registration,monitoring,failover"
            }
        )
        
        super().__init__(config)
        
        # 服务发现
        self.service_discovery = ServiceDiscovery(self.redis_client)
        
        # 负载均衡器
        self.load_balancer = LoadBalancer()
        
        # 健康检查器
        self.health_checker = HealthChecker()
        
        # 工作流引擎
        self.workflow_engine = WorkflowEngine(self.service_discovery)
        
        # 配置参数
        self.health_check_interval = 30  # 30秒
        self.service_cleanup_interval = 60  # 60秒
        self.heartbeat_timeout = 120  # 120秒
    
    async def _initialize_components(self):
        """初始化编排组件"""
        self.logger.info("初始化编排组件...")
        
        # 初始化服务发现
        await self.service_discovery.initialize()
        
        # 初始化负载均衡器
        # 无需特殊初始化
        
        # 初始化健康检查器
        # 无需特殊初始化
        
        # 初始化工作流引擎
        await self._initialize_workflows()
        
        self.logger.info("✅ 编排组件初始化完成")
    
    async def _initialize_workflows(self):
        """初始化工作流"""
        self.logger.info("初始化工作流...")
        
        # 创建示例工作流
        example_workflow = WorkflowDefinition(
            workflow_id="crypto_analysis_workflow",
            name="加密货币分析工作流",
            description="完整的加密货币分析工作流，包括数据收集、分析和报告",
            tasks=[
                {
                    'task_id': 'collect_market_data',
                    'type': 'api_call',
                    'service_type': 'data_collector',
                    'endpoint': '/api/market_data',
                    'method': 'GET',
                    'payload': {'symbols': ['BTC', 'ETH', 'BNB']},
                    'dependencies': []
                },
                {
                    'task_id': 'analyze_sentiment',
                    'type': 'api_call',
                    'service_type': 'sentiment_analyzer',
                    'endpoint': '/api/analyze_sentiment',
                    'method': 'POST',
                    'payload': {'assets': ['BTC', 'ETH', 'BNB']},
                    'dependencies': ['collect_market_data']
                },
                {
                    'task_id': 'generate_report',
                    'type': 'data_processing',
                    'operation': 'aggregate',
                    'input_data': {},
                    'dependencies': ['analyze_sentiment']
                },
                {
                    'task_id': 'send_notification',
                    'type': 'notification',
                    'notification_type': 'email',
                    'message': 'Crypto analysis report generated',
                    'recipients': ['admin@example.com'],
                    'dependencies': ['generate_report']
                }
            ],
            dependencies={
                'analyze_sentiment': ['collect_market_data'],
                'generate_report': ['analyze_sentiment'],
                'send_notification': ['generate_report']
            },
            timeout=300000,  # 5分钟
            retry_policy={
                'max_retries': 3,
                'retry_delay': 5000  # 5秒
            },
            created_at=int(time.time() * 1000)
        )
        
        await self.workflow_engine.register_workflow(example_workflow)
        
        self.logger.info("✅ 工作流初始化完成")
    
    async def _start_business_logic(self):
        """启动业务逻辑"""
        self.logger.info("启动编排服务业务逻辑...")
        
        # 启动后台任务
        tasks = [
            asyncio.create_task(self._health_monitoring_loop()),
            asyncio.create_task(self._service_discovery_loop()),
            asyncio.create_task(self._load_balancing_loop()),
            asyncio.create_task(self._service_cleanup_loop()),
            asyncio.create_task(self._workflow_monitoring_loop())
        ]
        
        # 等待所有任务完成
        await asyncio.gather(*tasks, return_exceptions=True)
    
    async def _business_logic_loop(self):
        """业务逻辑主循环"""
        self.logger.info("编排服务主循环启动...")
        
        # 启动各种后台任务
        tasks = [
            asyncio.create_task(self._health_monitoring_loop()),
            asyncio.create_task(self._service_discovery_loop()),
            asyncio.create_task(self._load_balancing_loop()),
            asyncio.create_task(self._service_cleanup_loop()),
            asyncio.create_task(self._workflow_monitoring_loop())
        ]
        
        # 等待所有任务完成
        await asyncio.gather(*tasks, return_exceptions=True)
    
    async def _health_monitoring_loop(self):
        """健康监控循环"""
        self.logger.info("健康监控循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每30秒执行一次健康检查
                await asyncio.sleep(self.health_check_interval)
                
                # 获取所有注册的服务
                all_services = await self.service_discovery.discover_services()
                
                for service in all_services:
                    try:
                        # 执行健康检查
                        health_status = await self.health_checker.check_service_health(service)
                        
                        # 更新服务健康状态
                        service.health_status = health_status
                        service.last_heartbeat = int(time.time() * 1000)
                        
                        # 重新注册服务（更新状态）
                        await self.service_discovery.register_service(service)
                        
                        # 如果服务不健康，执行深度健康检查
                        if health_status != ServiceHealthStatus.HEALTHY:
                            deep_health_result = await self.health_checker.perform_deep_health_check(service)
                            
                            self.logger.warning(f"服务健康检查异常: {service.service_name} - 健康分数: {deep_health_result.get('overall_score', 0):.2f}")
                            
                            # 可以在这里触发自动修复或告警
                            await self._handle_unhealthy_service(service, deep_health_result)
                        
                    except Exception as e:
                        self.logger.error(f"健康检查服务 {service.service_name} 失败: {e}")
                
            except Exception as e:
                self.logger.error(f"健康监控循环异常: {e}")
                await asyncio.sleep(10)
    
    async def _service_discovery_loop(self):
        """服务发现循环"""
        self.logger.info("服务发现循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每60秒执行一次服务发现
                await asyncio.sleep(60)
                
                # 发现所有服务
                discovered_services = await self.service_discovery.discover_services()
                
                # 按类型分组服务
                services_by_type = defaultdict(list)
                for service in discovered_services:
                    services_by_type[service.service_type].append(service)
                
                # 记录服务统计
                for service_type, services in services_by_type.items():
                    healthy_count = sum(1 for s in services if s.health_status == ServiceHealthStatus.HEALTHY)
                    
                    self.logger.info(f"服务发现统计: {service_type} - 总计: {len(services)}, 健康: {healthy_count}")
                
            except Exception as e:
                self.logger.error(f"服务发现循环异常: {e}")
                await asyncio.sleep(30)
    
    async def _load_balancing_loop(self):
        """负载均衡循环"""
        self.logger.info("负载均衡循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每30秒执行一次负载均衡分析
                await asyncio.sleep(30)
                
                # 获取所有服务类型
                all_services = await self.service_discovery.discover_services()
                service_types = set(service.service_type for service in all_services)
                
                for service_type in service_types:
                    # 获取该类型的健康服务
                    healthy_services = await self.service_discovery.get_healthy_services(service_type)
                    
                    if len(healthy_services) > 1:
                        # 负载分布分析
                        load_distribution = await self._analyze_load_distribution(healthy_services)
                        
                        # 如果需要，建议负载均衡调整
                        if self._needs_load_balancing_adjustment(load_distribution):
                            self.logger.info(f"建议调整负载均衡: {service_type}")
                            # 可以在这里实现自动负载均衡调整
                
            except Exception as e:
                self.logger.error(f"负载均衡循环异常: {e}")
                await asyncio.sleep(15)
    
    async def _service_cleanup_loop(self):
        """服务清理循环"""
        self.logger.info("服务清理循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每60秒执行一次服务清理
                await asyncio.sleep(self.service_cleanup_interval)
                
                # 获取所有服务
                all_services = await self.service_discovery.discover_services()
                current_time = int(time.time() * 1000)
                
                for service in all_services:
                    # 检查心跳超时
                    if current_time - service.last_heartbeat > self.heartbeat_timeout * 1000:
                        self.logger.warning(f"服务心跳超时: {service.service_name} ({service.service_id})")
                        
                        # 注销超时服务
                        await self.service_discovery.unregister_service(service.service_id)
                        
                        # 可以在这里触发服务重启或其他恢复机制
                        await self._handle_service_timeout(service)
                
            except Exception as e:
                self.logger.error(f"服务清理循环异常: {e}")
                await asyncio.sleep(30)
    
    async def _workflow_monitoring_loop(self):
        """工作流监控循环"""
        self.logger.info("工作流监控循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每30秒监控一次工作流
                await asyncio.sleep(30)
                
                # 获取所有工作流执行
                active_executions = [
                    execution for execution in self.workflow_engine.executions.values()
                    if execution.status in [OrchestrationStatus.RUNNING, OrchestrationStatus.PENDING]
                ]
                
                for execution in active_executions:
                    # 检查工作流是否超时
                    current_time = int(time.time() * 1000)
                    workflow = self.workflow_engine.workflows.get(execution.workflow_id)
                    
                    if workflow and (current_time - execution.start_time) > workflow.timeout:
                        self.logger.warning(f"工作流执行超时: {execution.execution_id}")
                        execution.status = OrchestrationStatus.FAILED
                        execution.end_time = current_time
                
                # 记录工作流统计
                total_executions = len(self.workflow_engine.executions)
                active_count = len(active_executions)
                completed_count = len([
                    e for e in self.workflow_engine.executions.values()
                    if e.status == OrchestrationStatus.COMPLETED
                ])
                
                self.logger.info(f"工作流统计: 总计: {total_executions}, 活跃: {active_count}, 完成: {completed_count}")
                
            except Exception as e:
                self.logger.error(f"工作流监控循环异常: {e}")
                await asyncio.sleep(15)
    
    async def _handle_unhealthy_service(self, service: ServiceInstance, health_result: Dict[str, Any]):
        """处理不健康服务"""
        try:
            self.logger.warning(f"处理不健康服务: {service.service_name}")
            
            recommendations = health_result.get('recommendations', [])
            
            for recommendation in recommendations:
                self.logger.info(f"健康建议: {recommendation}")
            
            # 可以在这里实现自动修复逻辑
            # 例如：重启服务、切换到备用实例、发送告警等
            
            # 发布服务健康异常事件
            event_data = {
                'service_id': service.service_id,
                'service_name': service.service_name,
                'health_score': health_result.get('overall_score', 0),
                'recommendations': recommendations,
                'timestamp': int(time.time() * 1000)
            }
            
            await self.redis.publish("orchestration:service_unhealthy", json.dumps(event_data))
            
        except Exception as e:
            self.logger.error(f"处理不健康服务失败: {e}")
    
    async def _handle_service_timeout(self, service: ServiceInstance):
        """处理服务超时"""
        try:
            self.logger.warning(f"处理服务超时: {service.service_name}")
            
            # 可以在这里实现服务恢复逻辑
            # 例如：尝试重启服务、通知运维团队等
            
            # 发布服务超时事件
            event_data = {
                'service_id': service.service_id,
                'service_name': service.service_name,
                'last_heartbeat': service.last_heartbeat,
                'timestamp': int(time.time() * 1000)
            }
            
            await self.redis.publish("orchestration:service_timeout", json.dumps(event_data))
            
        except Exception as e:
            self.logger.error(f"处理服务超时失败: {e}")
    
    async def _analyze_load_distribution(self, services: List[ServiceInstance]) -> Dict[str, Any]:
        """分析负载分布"""
        try:
            # 获取每个服务的负载指标
            load_metrics = []
            
            for service in services:
                metrics = await self.health_checker._check_performance_metrics(service)
                load_metrics.append({
                    'service_id': service.service_id,
                    'throughput': metrics.get('throughput', 0),
                    'response_time': metrics.get('response_time', 0),
                    'cpu_usage': metrics.get('cpu_usage', 0)
                })
            
            # 计算负载分布统计
            if load_metrics:
                throughputs = [m['throughput'] for m in load_metrics]
                response_times = [m['response_time'] for m in load_metrics]
                cpu_usages = [m['cpu_usage'] for m in load_metrics]
                
                return {
                    'load_metrics': load_metrics,
                    'throughput_std': np.std(throughputs),
                    'response_time_std': np.std(response_times),
                    'cpu_usage_std': np.std(cpu_usages),
                    'load_balance_score': 1.0 - (np.std(throughputs) / np.mean(throughputs)) if np.mean(throughputs) > 0 else 0
                }
            
            return {'load_metrics': [], 'load_balance_score': 0}
            
        except Exception as e:
            self.logger.error(f"分析负载分布失败: {e}")
            return {'error': str(e), 'load_balance_score': 0}
    
    def _needs_load_balancing_adjustment(self, load_distribution: Dict[str, Any]) -> bool:
        """判断是否需要负载均衡调整"""
        try:
            load_balance_score = load_distribution.get('load_balance_score', 0)
            
            # 如果负载均衡分数低于阈值，需要调整
            return load_balance_score < 0.7
            
        except Exception as e:
            self.logger.error(f"判断负载均衡调整需求失败: {e}")
            return False


# 使用示例和测试
async def test_orchestration_service():
    """测试编排服务"""
    logging.basicConfig(level=logging.INFO)
    
    print("🎭 启动编排服务测试...")
    
    # 创建服务
    service = OrchestrationService()
    
    try:
        # 初始化服务
        await service.initialize()
        
        # 启动服务（在后台运行）
        service_task = asyncio.create_task(service.start())
        
        print("✅ 编排服务已启动，运行30秒...")
        
        # 运行一段时间让服务启动
        await asyncio.sleep(5)
        
        # 测试服务发现
        print("\n🔍 测试服务发现...")
        
        # 注册一些测试服务
        test_services = [
            ServiceInstance(
                service_id="test_service_1",
                service_name="数据收集服务",
                service_type="data_collector",
                host="localhost",
                port=8082,
                status=ServiceStatus.RUNNING,
                health_status=ServiceHealthStatus.HEALTHY,
                last_heartbeat=int(time.time() * 1000),
                startup_time=int(time.time() * 1000) - 60000,
                dependencies=["redis"],
                metadata={"version": "1.0.0"}
            ),
            ServiceInstance(
                service_id="test_service_2",
                service_name="情绪分析服务",
                service_type="sentiment_analyzer",
                host="localhost",
                port=8083,
                status=ServiceStatus.RUNNING,
                health_status=ServiceHealthStatus.HEALTHY,
                last_heartbeat=int(time.time() * 1000),
                startup_time=int(time.time() * 1000) - 120000,
                dependencies=["redis", "ai_models"],
                metadata={"version": "2.0.0"}
            )
        ]
        
        for test_service in test_services:
            success = await service.service_discovery.register_service(test_service)
            if success:
                print(f"✅ 注册测试服务: {test_service.service_name}")
        
        # 发现服务
        discovered_services = await service.service_discovery.discover_services()
        print(f"发现服务数量: {len(discovered_services)}")
        
        for svc in discovered_services:
            print(f"  {svc.service_name}: {svc.service_type} - {svc.health_status.value}")
        
        # 测试负载均衡
        print("\n⚖️ 测试负载均衡...")
        
        data_collectors = await service.service_discovery.get_healthy_services("data_collector")
        if data_collectors:
            selected_service = await service.load_balancer.select_service(data_collectors, "round_robin")
            if selected_service:
                print(f"选择的负载均衡服务: {selected_service.service_name} ({selected_service.service_id})")
        
        # 测试健康检查
        print("\n🏥 测试健康检查...")
        
        if discovered_services:
            test_service = discovered_services[0]
            health_status = await service.health_checker.check_service_health(test_service)
            print(f"服务 {test_service.service_name} 健康状态: {health_status.value}")
            
            # 深度健康检查
            deep_health = await service.health_checker.perform_deep_health_check(test_service)
            print(f"深度健康检查分数: {deep_health.get('overall_score', 0):.2f}")
            print(f"健康建议: {deep_health.get('recommendations', [])}")
        
        # 测试工作流引擎
        print("\n🔄 测试工作流引擎...")
        
        # 执行示例工作流
        execution_id = await service.workflow_engine.execute_workflow(
            "crypto_analysis_workflow",
            {"user_id": "test_user", "assets": ["BTC", "ETH"]}
        )
        
        if execution_id:
            print(f"工作流执行启动: {execution_id}")
            
            # 等待工作流执行
            await asyncio.sleep(10)
            
            # 检查工作流状态
            execution = await service.workflow_engine.get_workflow_status(execution_id)
            if execution:
                print(f"工作流状态: {execution.status.value}")
                print(f"完成任务: {len(execution.completed_tasks)}")
                print(f"失败任务: {len(execution.failed_tasks)}")
        
        # 运行更多时间让后台任务工作
        await asyncio.sleep(15)
        
        # 获取最终统计
        print("\n📊 获取最终统计...")
        
        all_services = await service.service_discovery.discover_services()
        workflows = len(service.workflow_engine.workflows)
        executions = len(service.workflow_engine.executions)
        
        print(f"注册服务数量: {len(all_services)}")
        print(f"工作流定义数量: {workflows}")
        print(f"工作流执行数量: {executions}")
        
        print("\n🛑 停止编排服务...")
        
        # 停止服务
        await service.shutdown(graceful=True)
        
        # 等待服务完全停止
        await service_task
        
        print("✅ 编排服务测试完成")
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # 确保服务被正确关闭
        if service.status != ServiceStatus.STOPPED:
            await service.shutdown(graceful=False)


if __name__ == "__main__":
    asyncio.run(test_orchestration_service())