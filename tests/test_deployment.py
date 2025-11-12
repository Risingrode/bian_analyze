"""
部署测试和验证脚本
验证微服务在生产环境中的部署状态
"""

import asyncio
import json
import logging
import time
import os
import subprocess
from typing import Dict, List, Optional, Any
from datetime import datetime
import aiohttp
import docker
import redis.asyncio as redis
from dataclasses import dataclass


@dataclass
class DeploymentConfig:
    """部署配置"""
    environment: str
    docker_compose_file: str
    redis_host: str
    redis_port: int
    services: List[str]
    health_check_timeout: int
    max_retries: int


class DeploymentTester:
    """部署测试器"""
    
    def __init__(self, config: DeploymentConfig):
        self.config = config
        self.logger = logging.getLogger(__name__)
        self.docker_client = docker.from_env()
        self.redis_client = None
        self.test_results = {}
    
    async def initialize(self):
        """初始化部署测试器"""
        self.logger.info(f"初始化部署测试器 - 环境: {self.config.environment}")
        
        # 初始化Redis连接
        try:
            self.redis_client = redis.Redis(
                host=self.config.redis_host,
                port=self.config.redis_port,
                decode_responses=True
            )
            await self.redis_client.ping()
            self.logger.info("✅ Redis连接成功")
        except Exception as e:
            self.logger.error(f"Redis连接失败: {e}")
            raise
    
    async def cleanup(self):
        """清理资源"""
        if self.redis_client:
            await self.redis_client.close()
        self.logger.info("✅ 部署测试器清理完成")
    
    async def check_docker_environment(self) -> bool:
        """检查Docker环境"""
        self.logger.info("检查Docker环境...")
        
        try:
            # 检查Docker是否运行
            docker_info = self.docker_client.info()
            self.logger.info(f"Docker版本: {docker_info.get('ServerVersion', 'Unknown')}")
            
            # 检查Docker Compose文件
            if not os.path.exists(self.config.docker_compose_file):
                self.logger.error(f"Docker Compose文件不存在: {self.config.docker_compose_file}")
                return False
            
            # 验证Docker Compose文件格式
            try:
                with open(self.config.docker_compose_file, 'r') as f:
                    import yaml
                    compose_config = yaml.safe_load(f)
                    self.logger.info(f"Docker Compose服务数量: {len(compose_config.get('services', {}))}")
            except Exception as e:
                self.logger.error(f"Docker Compose文件格式错误: {e}")
                return False
            
            self.test_results['docker_environment'] = {
                'docker_version': docker_info.get('ServerVersion'),
                'compose_file_valid': True,
                'success': True
            }
            
            return True
            
        except Exception as e:
            self.logger.error(f"Docker环境检查失败: {e}")
            self.test_results['docker_environment'] = {'success': False, 'error': str(e)}
            return False
    
    async def deploy_services(self) -> bool:
        """部署服务"""
        self.logger.info("部署微服务...")
        
        try:
            # 停止现有服务
            self.logger.info("停止现有服务...")
            subprocess.run([
                "docker-compose", "-f", self.config.docker_compose_file, "down"
            ], check=False, capture_output=True)
            
            # 构建服务镜像
            self.logger.info("构建服务镜像...")
            build_result = subprocess.run([
                "docker-compose", "-f", self.config.docker_compose_file, "build"
            ], capture_output=True, text=True)
            
            if build_result.returncode != 0:
                self.logger.error(f"服务构建失败: {build_result.stderr}")
                return False
            
            # 启动服务
            self.logger.info("启动服务...")
            up_result = subprocess.run([
                "docker-compose", "-f", self.config.docker_compose_file, "up", "-d"
            ], capture_output=True, text=True)
            
            if up_result.returncode != 0:
                self.logger.error(f"服务启动失败: {up_result.stderr}")
                return False
            
            # 等待服务完全启动
            self.logger.info("等待服务启动...")
            await asyncio.sleep(30)
            
            self.test_results['deployment'] = {
                'build_success': True,
                'start_success': True,
                'success': True
            }
            
            self.logger.info("✅ 服务部署完成")
            return True
            
        except Exception as e:
            self.logger.error(f"服务部署失败: {e}")
            self.test_results['deployment'] = {'success': False, 'error': str(e)}
            return False
    
    async def check_service_containers(self) -> bool:
        """检查服务容器状态"""
        self.logger.info("检查服务容器状态...")
        
        try:
            container_status = {}
            
            for service_name in self.config.services:
                try:
                    # 获取容器
                    containers = self.docker_client.containers.list(
                        filters={"name": service_name},
                        all=True
                    )
                    
                    if containers:
                        container = containers[0]
                        status_info = {
                            'id': container.id[:12],
                            'name': container.name,
                            'status': container.status,
                            'health': container.attrs.get('State', {}).get('Health', {}).get('Status', 'unknown'),
                            'created': container.attrs.get('Created', 'unknown'),
                            'ports': container.ports,
                            'image': container.image.tags[0] if container.image.tags else 'unknown'
                        }
                        
                        container_status[service_name] = status_info
                        
                        if container.status == 'running':
                            self.logger.info(f"✅ {service_name} 容器运行正常")
                        else:
                            self.logger.warning(f"⚠️  {service_name} 容器状态: {container.status}")
                    else:
                        self.logger.error(f"❌ {service_name} 容器未找到")
                        container_status[service_name] = {'error': 'Container not found'}
                
                except Exception as e:
                    self.logger.error(f"检查 {service_name} 容器失败: {e}")
                    container_status[service_name] = {'error': str(e)}
            
            # 检查是否有容器未运行
            failed_containers = [
                name for name, status in container_status.items()
                if status.get('status') != 'running'
            ]
            
            self.test_results['containers'] = {
                'container_status': container_status,
                'failed_containers': failed_containers,
                'success': len(failed_containers) == 0
            }
            
            return len(failed_containers) == 0
            
        except Exception as e:
            self.logger.error(f"容器状态检查失败: {e}")
            self.test_results['containers'] = {'success': False, 'error': str(e)}
            return False
    
    async def check_service_health(self) -> bool:
        """检查服务健康状态"""
        self.logger.info("检查服务健康状态...")
        
        health_results = {}
        
        # 服务健康检查端点映射
        health_endpoints = {
            'blockchain-data': 'http://localhost:8087/health',
            'ai-advisory': 'http://localhost:8088/health',
            'defi-analytics': 'http://localhost:8089/health',
            'social-sentiment': 'http://localhost:8090/health',
            'orchestration': 'http://localhost:8091/health'
        }
        
        for service_name, endpoint in health_endpoints.items():
            try:
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
                    async with session.get(endpoint) as response:
                        if response.status == 200:
                            health_data = await response.json()
                            health_results[service_name] = {
                                'status': 'healthy',
                                'response_time': response.headers.get('X-Response-Time', 'unknown'),
                                'details': health_data
                            }
                            self.logger.info(f"✅ {service_name} 健康检查通过")
                        else:
                            health_results[service_name] = {
                                'status': 'unhealthy',
                                'http_status': response.status,
                                'error': f'HTTP {response.status}'
                            }
                            self.logger.error(f"❌ {service_name} 健康检查失败: HTTP {response.status}")
            
            except Exception as e:
                health_results[service_name] = {
                    'status': 'error',
                    'error': str(e)
                }
                self.logger.error(f"❌ {service_name} 健康检查异常: {e}")
        
        # 统计健康的服务
        healthy_services = [
            name for name, result in health_results.items()
            if result.get('status') == 'healthy'
        ]
        
        self.test_results['health_check'] = {
            'health_results': health_results,
            'healthy_services': healthy_services,
            'total_services': len(health_endpoints),
            'success': len(healthy_services) == len(health_endpoints)
        }
        
        return len(healthy_services) == len(health_endpoints)
    
    async def check_redis_connectivity(self) -> bool:
        """检查Redis连接"""
        self.logger.info("检查Redis连接...")
        
        try:
            # 测试基本操作
            test_key = "deployment_test_key"
            test_value = {"test": "data", "timestamp": int(time.time())}
            
            # 写入数据
            await self.redis_client.setex(test_key, 60, json.dumps(test_value))
            
            # 读取数据
            retrieved_value = await self.redis_client.get(test_key)
            
            if retrieved_value:
                parsed_data = json.loads(retrieved_value)
                if parsed_data.get('test') == 'data':
                    self.logger.info("✅ Redis连接和读写测试通过")
                    redis_success = True
                else:
                    self.logger.error("❌ Redis数据不一致")
                    redis_success = False
            else:
                self.logger.error("❌ Redis数据读取失败")
                redis_success = False
            
            # 清理测试数据
            await self.redis_client.delete(test_key)
            
            # 检查Redis信息
            redis_info = await self.redis_client.info()
            
            self.test_results['redis'] = {
                'connection_success': redis_success,
                'redis_version': redis_info.get('redis_version', 'unknown'),
                'used_memory': redis_info.get('used_memory_human', 'unknown'),
                'connected_clients': redis_info.get('connected_clients', 0),
                'success': redis_success
            }
            
            return redis_success
            
        except Exception as e:
            self.logger.error(f"Redis连接测试失败: {e}")
            self.test_results['redis'] = {'success': False, 'error': str(e)}
            return False
    
    async def check_service_integration(self) -> bool:
        """检查服务集成"""
        self.logger.info("检查服务集成...")
        
        try:
            # 通过编排服务检查服务集成
            orchestration_endpoint = "http://localhost:8091/services"
            
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
                async with session.get(orchestration_endpoint) as response:
                    if response.status == 200:
                        services_data = await response.json()
                        
                        # 检查关键服务是否存在
                        expected_services = ['blockchain-data', 'ai-advisory', 'defi-analytics', 'social-sentiment', 'orchestration']
                        discovered_services = [service.get('service_type') for service in services_data.get('services', [])]
                        
                        missing_services = set(expected_services) - set(discovered_services)
                        
                        integration_success = len(missing_services) == 0
                        
                        self.test_results['integration'] = {
                            'orchestration_response': services_data,
                            'expected_services': expected_services,
                            'discovered_services': discovered_services,
                            'missing_services': list(missing_services),
                            'success': integration_success
                        }
                        
                        if integration_success:
                            self.logger.info("✅ 服务集成检查通过")
                        else:
                            self.logger.warning(f"⚠️  缺少服务: {missing_services}")
                        
                        return integration_success
                    else:
                        self.logger.error(f"编排服务响应异常: HTTP {response.status}")
                        return False
        
        except Exception as e:
            self.logger.error(f"服务集成检查失败: {e}")
            self.test_results['integration'] = {'success': False, 'error': str(e)}
            return False
    
    async def check_api_endpoints(self) -> bool:
        """检查API端点"""
        self.logger.info("检查API端点...")
        
        api_endpoints = {
            'blockchain-data': [
                'http://localhost:8087/health',
                'http://localhost:8087/api/blockchain/latest',
                'http://localhost:8087/api/blockchain/protocols'
            ],
            'ai-advisory': [
                'http://localhost:8088/health',
                'http://localhost:8088/api/models',
                'http://localhost:8088/api/recommendations'
            ],
            'defi-analytics': [
                'http://localhost:8089/health',
                'http://localhost:8089/api/defi/protocols',
                'http://localhost:8089/api/defi/yield-opportunities'
            ],
            'social-sentiment': [
                'http://localhost:8090/health',
                'http://localhost:8090/api/sentiment/market',
                'http://localhost:8090/api/sentiment/platforms'
            ],
            'orchestration': [
                'http://localhost:8091/health',
                'http://localhost:8091/services',
                'http://localhost:8091/workflows'
            ]
        }
        
        endpoint_results = {}
        
        for service_name, endpoints in api_endpoints.items():
            service_endpoints = {}
            
            for endpoint in endpoints:
                try:
                    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
                        async with session.get(endpoint) as response:
                            service_endpoints[endpoint] = {
                                'status': response.status,
                                'response_time': response.headers.get('X-Response-Time', 'unknown'),
                                'available': response.status == 200
                            }
                            
                            if response.status == 200:
                                self.logger.info(f"✅ {endpoint} 可用")
                            else:
                                self.logger.warning(f"⚠️  {endpoint} 响应: HTTP {response.status}")
                
                except Exception as e:
                    service_endpoints[endpoint] = {
                        'status': 'error',
                        'error': str(e),
                        'available': False
                    }
                    self.logger.error(f"❌ {endpoint} 不可用: {e}")
            
            endpoint_results[service_name] = service_endpoints
        
        # 统计可用的端点
        available_endpoints = 0
        total_endpoints = 0
        
        for service_endpoints in endpoint_results.values():
            for endpoint_result in service_endpoints.values():
                total_endpoints += 1
                if endpoint_result.get('available', False):
                    available_endpoints += 1
        
        api_success = available_endpoints == total_endpoints
        
        self.test_results['api_endpoints'] = {
            'endpoint_results': endpoint_results,
            'available_endpoints': available_endpoints,
            'total_endpoints': total_endpoints,
            'success': api_success
        }
        
        return api_success
    
    async def check_resource_usage(self) -> bool:
        """检查资源使用情况"""
        self.logger.info("检查资源使用情况...")
        
        try:
            resource_stats = {}
            
            # 获取容器资源使用
            for service_name in self.config.services:
                try:
                    containers = self.docker_client.containers.list(
                        filters={"name": service_name},
                        all=False
                    )
                    
                    if containers:
                        container = containers[0]
                        stats = container.stats(stream=False)
                        
                        # 解析资源使用数据
                        cpu_usage = self._calculate_cpu_usage(stats)
                        memory_usage = self._calculate_memory_usage(stats)
                        
                        resource_stats[service_name] = {
                            'cpu_percent': cpu_usage,
                            'memory_usage_mb': memory_usage['used_mb'],
                            'memory_limit_mb': memory_usage['limit_mb'],
                            'memory_percent': memory_usage['percent'],
                            'status': 'running'
                        }
                        
                        self.logger.info(f"{service_name} - CPU: {cpu_usage:.1f}%, 内存: {memory_usage['used_mb']:.1f}MB ({memory_usage['percent']:.1f}%)")
                
                except Exception as e:
                    self.logger.error(f"获取 {service_name} 资源使用失败: {e}")
                    resource_stats[service_name] = {
                        'error': str(e),
                        'status': 'error'
                    }
            
            # 检查资源使用是否过高
            high_resource_services = [
                name for name, stats in resource_stats.items()
                if stats.get('cpu_percent', 0) > 80 or stats.get('memory_percent', 0) > 80
            ]
            
            resource_success = len(high_resource_services) == 0
            
            self.test_results['resource_usage'] = {
                'resource_stats': resource_stats,
                'high_resource_services': high_resource_services,
                'success': resource_success
            }
            
            if resource_success:
                self.logger.info("✅ 资源使用检查通过")
            else:
                self.logger.warning(f"⚠️  高资源使用服务: {high_resource_services}")
            
            return resource_success
            
        except Exception as e:
            self.logger.error(f"资源使用检查失败: {e}")
            self.test_results['resource_usage'] = {'success': False, 'error': str(e)}
            return False
    
    def _calculate_cpu_usage(self, stats: Dict) -> float:
        """计算CPU使用率"""
        try:
            cpu_stats = stats.get('cpu_stats', {})
            precpu_stats = stats.get('precpu_stats', {})
            
            cpu_usage = cpu_stats.get('cpu_usage', {})
            precpu_usage = precpu_stats.get('cpu_usage', {})
            
            total_usage = cpu_usage.get('total_usage', 0)
            pre_total_usage = precpu_usage.get('total_usage', 0)
            
            system_cpu_usage = cpu_stats.get('system_cpu_usage', 0)
            pre_system_cpu_usage = precpu_stats.get('system_cpu_usage', 0)
            
            cpu_delta = total_usage - pre_total_usage
            system_delta = system_cpu_usage - pre_system_cpu_usage
            
            if system_delta > 0:
                return (cpu_delta / system_delta) * 100.0
            
            return 0.0
            
        except Exception as e:
            self.logger.error(f"计算CPU使用率失败: {e}")
            return 0.0
    
    def _calculate_memory_usage(self, stats: Dict) -> Dict[str, float]:
        """计算内存使用"""
        try:
            memory_stats = stats.get('memory_stats', {})
            
            used_memory = memory_stats.get('usage', 0) / (1024 * 1024)  # MB
            available_memory = memory_stats.get('limit', 1) / (1024 * 1024)  # MB
            memory_percent = (used_memory / available_memory) * 100.0 if available_memory > 0 else 0
            
            return {
                'used_mb': used_memory,
                'limit_mb': available_memory,
                'percent': memory_percent
            }
            
        except Exception as e:
            self.logger.error(f"计算内存使用失败: {e}")
            return {'used_mb': 0, 'limit_mb': 1, 'percent': 0}
    
    async def run_load_test(self) -> bool:
        """运行负载测试"""
        self.logger.info("运行负载测试...")
        
        try:
            load_test_results = {}
            
            # 测试各个服务的负载处理能力
            test_endpoints = {
                'blockchain-data': 'http://localhost:8087/api/blockchain/protocols',
                'ai-advisory': 'http://localhost:8088/api/models',
                'defi-analytics': 'http://localhost:8089/api/defi/protocols',
                'social-sentiment': 'http://localhost:8090/api/sentiment/market',
                'orchestration': 'http://localhost:8091/services'
            }
            
            concurrent_requests = 10
            
            async def make_request(session, endpoint):
                try:
                    start_time = time.time()
                    async with session.get(endpoint) as response:
                        response_time = (time.time() - start_time) * 1000
                        return {
                            'status': response.status,
                            'response_time_ms': response_time,
                            'success': response.status == 200
                        }
                except Exception as e:
                    return {
                        'status': 'error',
                        'error': str(e),
                        'success': False
                    }
            
            for service_name, endpoint in test_endpoints.items():
                try:
                    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
                        # 并发请求
                        tasks = [make_request(session, endpoint) for _ in range(concurrent_requests)]
                        results = await asyncio.gather(*tasks)
                        
                        # 统计结果
                        successful_requests = sum(1 for r in results if r.get('success', False))
                        avg_response_time = np.mean([r.get('response_time_ms', 0) for r in results if r.get('response_time_ms')])
                        max_response_time = max([r.get('response_time_ms', 0) for r in results if r.get('response_time_ms')])
                        
                        load_test_results[service_name] = {
                            'concurrent_requests': concurrent_requests,
                            'successful_requests': successful_requests,
                            'success_rate': successful_requests / concurrent_requests,
                            'avg_response_time_ms': avg_response_time,
                            'max_response_time_ms': max_response_time,
                            'results': results
                        }
                        
                        self.logger.info(f"{service_name} - 并发请求: {concurrent_requests}, 成功率: {successful_requests/concurrent_requests:.2%}, 平均响应时间: {avg_response_time:.2f}ms")
                
                except Exception as e:
                    self.logger.error(f"负载测试 {service_name} 失败: {e}")
                    load_test_results[service_name] = {
                        'error': str(e),
                        'success': False
                    }
            
            # 检查负载测试结果
            failed_services = [
                name for name, result in load_test_results.items()
                if not result.get('success', True) or result.get('success_rate', 0) < 0.8
            ]
            
            load_test_success = len(failed_services) == 0
            
            self.test_results['load_test'] = {
                'load_test_results': load_test_results,
                'failed_services': failed_services,
                'success': load_test_success
            }
            
            if load_test_success:
                self.logger.info("✅ 负载测试通过")
            else:
                self.logger.warning(f"⚠️  负载测试失败的服务: {failed_services}")
            
            return load_test_success
            
        except Exception as e:
            self.logger.error(f"负载测试失败: {e}")
            self.test_results['load_test'] = {'success': False, 'error': str(e)}
            return False
    
    def generate_deployment_report(self) -> str:
        """生成部署报告"""
        report = []
        report.append("=" * 60)
        report.append("微服务部署测试报告")
        report.append("=" * 60)
        report.append(f"测试环境: {self.config.environment}")
        report.append(f"测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report.append("")
        
        # 总体结果
        all_tests = [
            'docker_environment',
            'deployment',
            'containers',
            'health_check',
            'redis',
            'integration',
            'api_endpoints',
            'resource_usage',
            'load_test'
        ]
        
        passed_tests = sum(1 for test in all_tests if self.test_results.get(test, {}).get('success', False))
        total_tests = len(all_tests)
        success_rate = passed_tests / total_tests if total_tests > 0 else 0
        
        report.append(f"总体结果: {'通过' if success_rate == 1.0 else '部分通过' if success_rate > 0.5 else '失败'}")
        report.append(f"成功率: {success_rate:.2%} ({passed_tests}/{total_tests})")
        report.append("")
        
        # 详细结果
        report.append("详细测试结果:")
        report.append("-" * 40)
        
        for test_name in all_tests:
            result = self.test_results.get(test_name, {})
            status = "✅ 通过" if result.get('success', False) else "❌ 失败"
            report.append(f"{test_name}: {status}")
            
            if not result.get('success', False) and 'error' in result:
                report.append(f"  错误: {result['error']}")
            
            report.append("")
        
        # 关键指标
        report.append("关键指标:")
        report.append("-" * 20)
        
        # 容器状态
        container_result = self.test_results.get('containers', {})
        if container_result.get('success'):
            report.append("✅ 所有容器运行正常")
        else:
            failed = container_result.get('failed_containers', [])
            report.append(f"⚠️  异常容器: {failed}")
        
        # 健康检查
        health_result = self.test_results.get('health_check', {})
        healthy_count = len(health_result.get('healthy_services', []))
        total_services = health_result.get('total_services', 0)
        report.append(f"服务健康状态: {healthy_count}/{total_services} 健康")
        
        # API端点
        api_result = self.test_results.get('api_endpoints', {})
        available_endpoints = api_result.get('available_endpoints', 0)
        total_endpoints = api_result.get('total_endpoints', 0)
        report.append(f"API端点可用性: {available_endpoints}/{total_endpoints}")
        
        # 资源使用
        resource_result = self.test_results.get('resource_usage', {})
        high_resource_services = resource_result.get('high_resource_services', [])
        if high_resource_services:
            report.append(f"⚠️  高资源使用服务: {high_resource_services}")
        else:
            report.append("✅ 资源使用正常")
        
        # 负载测试
        load_result = self.test_results.get('load_test', {})
        if load_result.get('success'):
            report.append("✅ 负载测试通过")
        else:
            failed_services = load_result.get('failed_services', [])
            report.append(f"⚠️  负载测试失败的服务: {failed_services}")
        
        return "\n".join(report)
    
    async def run_all_deployment_tests(self) -> Dict[str, Any]:
        """运行所有部署测试"""
        self.logger.info("开始运行所有部署测试...")
        
        test_methods = [
            self.check_docker_environment,
            self.deploy_services,
            self.check_service_containers,
            self.check_service_health,
            self.check_redis_connectivity,
            self.check_service_integration,
            self.check_api_endpoints,
            self.check_resource_usage,
            self.run_load_test
        ]
        
        test_results = {}
        total_tests = len(test_methods)
        passed_tests = 0
        
        for test_method in test_methods:
            test_name = test_method.__name__
            self.logger.info(f"运行测试: {test_name}")
            
            try:
                result = await test_method()
                test_results[test_name] = {
                    'success': result,
                    'result': self.test_results.get(test_name, {})
                }
                
                if result:
                    passed_tests += 1
                    self.logger.info(f"✅ {test_name} 通过")
                else:
                    self.logger.error(f"❌ {test_name} 失败")
                    
            except Exception as e:
                self.logger.error(f"测试 {test_name} 异常: {e}")
                test_results[test_name] = {
                    'success': False,
                    'error': str(e)
                }
        
        # 计算总体结果
        overall_success = passed_tests == total_tests
        success_rate = passed_tests / total_tests if total_tests > 0 else 0
        
        final_results = {
            'overall_success': overall_success,
            'success_rate': success_rate,
            'passed_tests': passed_tests,
            'total_tests': total_tests,
            'test_details': test_results,
            'timestamp': datetime.now().isoformat()
        }
        
        self.logger.info(f"部署测试完成 - 通过率: {success_rate:.2%} ({passed_tests}/{total_tests})")
        
        return final_results


async def run_deployment_tests():
    """运行部署测试"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    print("🚀 启动微服务部署测试...")
    
    # 部署配置
    config = DeploymentConfig(
        environment="production",
        docker_compose_file="/home/bian_analyze/docker-compose.yml",
        redis_host="localhost",
        redis_port=6379,
        services=[
            'blockchain-data',
            'ai-advisory',
            'defi-analytics',
            'social-sentiment',
            'orchestration'
        ],
        health_check_timeout=30,
        max_retries=3
    )
    
    tester = DeploymentTester(config)
    
    try:
        # 初始化测试器
        await tester.initialize()
        
        print("✅ 部署测试器初始化完成")
        
        # 运行所有部署测试
        test_results = await tester.run_all_deployment_tests()
        
        # 生成测试报告
        test_report = tester.generate_deployment_report()
        print("\n" + test_report)
        
        # 保存测试结果到文件
        with open('/tmp/deployment_test_results.json', 'w') as f:
            json.dump(test_results, f, indent=2)
        
        print(f"\n📊 测试结果已保存到: /tmp/deployment_test_results.json")
        
        # 总体结果
        if test_results.get('overall_success'):
            print("\n🎉 所有部署测试通过!")
            print("✅ 微服务部署成功，系统可以正常运行")
        else:
            success_rate = test_results.get('success_rate', 0)
            print(f"\n⚠️  部分测试失败，成功率: {success_rate:.2%}")
            print("🔧 请检查失败的测试项并修复相关问题")
        
    except Exception as e:
        print(f"❌ 部署测试运行失败: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # 清理资源
        await tester.cleanup()
        print("\n✅ 部署测试完成")


if __name__ == "__main__":
    asyncio.run(run_deployment_tests())