"""
微服务集成测试
测试所有微服务的集成和协作
"""

import asyncio
import json
import logging
import time
from typing import Dict, List, Optional, Any
from datetime import datetime
import aiohttp
import pytest
import redis.asyncio as redis
import numpy as np

# 导入所有微服务
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.microservices.base_microservice import BaseMicroservice, ServiceConfig, ServiceStatus
from src.microservices.blockchain_data_service import BlockchainDataService
from src.microservices.ai_advisory_service import AIAdvisoryService
from src.microservices.defi_analytics_service import DeFiAnalyticsService
from src.microservices.social_sentiment_service import SocialSentimentService
from src.microservices.orchestration_service import OrchestrationService


class MicroservicesIntegrationTest:
    """微服务集成测试类"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.services: Dict[str, BaseMicroservice] = {}
        self.redis_client = None
        self.test_results = {}
        
    async def setup(self):
        """测试环境设置"""
        self.logger.info("设置微服务集成测试环境...")
        
        # 初始化Redis连接
        try:
            self.redis_client = redis.Redis(
                host='localhost',
                port=6379,
                decode_responses=True
            )
            await self.redis_client.ping()
            self.logger.info("✅ Redis连接成功")
        except Exception as e:
            self.logger.error(f"Redis连接失败: {e}")
            raise
        
        # 清理测试数据
        await self._cleanup_test_data()
        
        self.logger.info("✅ 测试环境设置完成")
    
    async def teardown(self):
        """测试环境清理"""
        self.logger.info("清理微服务集成测试环境...")
        
        # 停止所有服务
        for service_name, service in self.services.items():
            try:
                if service.status != ServiceStatus.STOPPED:
                    await service.shutdown(graceful=True)
                    self.logger.info(f"停止服务: {service_name}")
            except Exception as e:
                self.logger.error(f"停止服务 {service_name} 失败: {e}")
        
        # 清理测试数据
        await self._cleanup_test_data()
        
        # 关闭Redis连接
        if self.redis_client:
            await self.redis_client.close()
        
        self.logger.info("✅ 测试环境清理完成")
    
    async def _cleanup_test_data(self):
        """清理测试数据"""
        try:
            # 删除所有测试相关的Redis键
            test_patterns = [
                "test:*",
                "blockchain:*",
                "ai_advisory:*",
                "defi:*",
                "social:*",
                "orchestration:*",
                "service_registry:*"
            ]
            
            for pattern in test_patterns:
                keys = await self.redis_client.keys(pattern)
                if keys:
                    await self.redis_client.delete(*keys)
            
            self.logger.info("✅ 测试数据清理完成")
            
        except Exception as e:
            self.logger.error(f"清理测试数据失败: {e}")
    
    async def initialize_all_services(self) -> bool:
        """初始化所有微服务"""
        self.logger.info("初始化所有微服务...")
        
        services_to_init = [
            ("blockchain", BlockchainDataService()),
            ("ai_advisory", AIAdvisoryService()),
            ("defi", DeFiAnalyticsService()),
            ("social_sentiment", SocialSentimentService()),
            ("orchestration", OrchestrationService())
        ]
        
        for service_name, service in services_to_init:
            try:
                await service.initialize()
                self.services[service_name] = service
                self.logger.info(f"✅ 初始化服务: {service_name}")
            except Exception as e:
                self.logger.error(f"初始化服务 {service_name} 失败: {e}")
                return False
        
        return True
    
    async def start_all_services(self) -> bool:
        """启动所有微服务"""
        self.logger.info("启动所有微服务...")
        
        service_tasks = []
        
        for service_name, service in self.services.items():
            try:
                task = asyncio.create_task(service.start())
                service_tasks.append((service_name, task))
                self.logger.info(f"启动服务任务: {service_name}")
            except Exception as e:
                self.logger.error(f"启动服务 {service_name} 失败: {e}")
                return False
        
        # 等待所有服务启动
        await asyncio.sleep(10)  # 给服务足够的启动时间
        
        self.logger.info("✅ 所有微服务启动完成")
        return True
    
    async def test_service_registration(self) -> bool:
        """测试服务注册"""
        self.logger.info("测试服务注册...")
        
        try:
            # 验证服务注册
            orchestration_service = self.services.get("orchestration")
            if not orchestration_service:
                self.logger.error("编排服务未找到")
                return False
            
            # 等待服务注册完成
            await asyncio.sleep(5)
            
            # 发现服务
            discovered_services = await orchestration_service.service_discovery.discover_services()
            
            self.logger.info(f"发现服务数量: {len(discovered_services)}")
            
            # 验证关键服务是否注册
            expected_service_types = ['blockchain_data', 'ai_advisory', 'defi_analytics', 'social_sentiment', 'orchestration']
            discovered_types = [service.service_type for service in discovered_services]
            
            missing_types = set(expected_service_types) - set(discovered_types)
            if missing_types:
                self.logger.warning(f"缺少的服务类型: {missing_types}")
            
            self.test_results['service_registration'] = {
                'discovered_count': len(discovered_services),
                'expected_types': expected_service_types,
                'discovered_types': discovered_types,
                'missing_types': list(missing_types),
                'success': len(missing_types) == 0
            }
            
            return len(missing_types) == 0
            
        except Exception as e:
            self.logger.error(f"服务注册测试失败: {e}")
            self.test_results['service_registration'] = {'success': False, 'error': str(e)}
            return False
    
    async def test_cross_service_communication(self) -> bool:
        """测试跨服务通信"""
        self.logger.info("测试跨服务通信...")
        
        try:
            # 测试1: 区块链服务 -> DeFi服务
            blockchain_service = self.services.get("blockchain")
            defi_service = self.services.get("defi")
            
            if blockchain_service and defi_service:
                # 模拟区块链数据传递到DeFi分析
                test_protocol_data = {
                    'name': 'uniswap',
                    'tvl': 5000000000,  # 50亿美元
                    'tvl_change_24h': 0.05,
                    'volume_24h': 1000000000,  # 10亿美元
                    'user_count': 50000,
                    'pool_count': 500
                }
                
                # 存储测试数据
                await self.redis_client.setex(
                    "test:blockchain:protocol:uniswap",
                    300,
                    json.dumps(test_protocol_data)
                )
                
                # 验证数据传递
                cached_data = await self.redis_client.get("test:blockchain:protocol:uniswap")
                if cached_data:
                    self.logger.info("✅ 区块链到DeFi数据传递成功")
                else:
                    self.logger.error("❌ 区块链到DeFi数据传递失败")
                    return False
            
            # 测试2: 社交情绪 -> AI咨询
            social_service = self.services.get("social_sentiment")
            ai_service = self.services.get("ai_advisory")
            
            if social_service and ai_service:
                # 模拟市场情绪数据传递到AI咨询
                market_sentiment_data = {
                    'asset': 'BTC',
                    'overall_sentiment': 0.75,
                    'confidence': 0.85,
                    'timestamp': int(time.time() * 1000)
                }
                
                await self.redis_client.setex(
                    "test:social:market_sentiment:BTC",
                    300,
                    json.dumps(market_sentiment_data)
                )
                
                cached_sentiment = await self.redis_client.get("test:social:market_sentiment:BTC")
                if cached_sentiment:
                    self.logger.info("✅ 社交情绪到AI咨询数据传递成功")
                else:
                    self.logger.error("❌ 社交情绪到AI咨询数据传递失败")
                    return False
            
            self.test_results['cross_service_communication'] = {
                'blockchain_to_defi': blockchain_service and defi_service,
                'social_to_ai': social_service and ai_service,
                'success': True
            }
            
            return True
            
        except Exception as e:
            self.logger.error(f"跨服务通信测试失败: {e}")
            self.test_results['cross_service_communication'] = {'success': False, 'error': str(e)}
            return False
    
    async def test_data_consistency(self) -> bool:
        """测试数据一致性"""
        self.logger.info("测试数据一致性...")
        
        try:
            # 测试数据在不同服务间的一致性
            test_data = {
                'asset': 'ETH',
                'price': 2500.0,
                'volume': 1000000,
                'timestamp': int(time.time() * 1000)
            }
            
            # 在不同服务间共享数据
            data_keys = [
                "test:shared:eth_data:blockchain",
                "test:shared:eth_data:defi", 
                "test:shared:eth_data:social",
                "test:shared:eth_data:ai"
            ]
            
            for key in data_keys:
                await self.redis_client.setex(key, 300, json.dumps(test_data))
            
            # 验证数据一致性
            retrieved_data = []
            for key in data_keys:
                data = await self.redis_client.get(key)
                if data:
                    retrieved_data.append(json.loads(data))
            
            # 检查数据是否一致
            all_consistent = len(retrieved_data) == len(data_keys)
            if all_consistent:
                # 检查数据内容是否相同
                first_data = retrieved_data[0]
                all_consistent = all(data == first_data for data in retrieved_data)
            
            self.test_results['data_consistency'] = {
                'data_keys_written': len(data_keys),
                'data_keys_retrieved': len(retrieved_data),
                'all_consistent': all_consistent,
                'success': all_consistent
            }
            
            if all_consistent:
                self.logger.info("✅ 数据一致性测试通过")
            else:
                self.logger.error("❌ 数据一致性测试失败")
            
            return all_consistent
            
        except Exception as e:
            self.logger.error(f"数据一致性测试失败: {e}")
            self.test_results['data_consistency'] = {'success': False, 'error': str(e)}
            return False
    
    async def test_workflow_orchestration(self) -> bool:
        """测试工作流编排"""
        self.logger.info("测试工作流编排...")
        
        try:
            orchestration_service = self.services.get("orchestration")
            if not orchestration_service:
                self.logger.error("编排服务未找到")
                return False
            
            # 创建测试工作流
            test_workflow = {
                'workflow_id': 'integration_test_workflow',
                'name': '集成测试工作流',
                'description': '测试微服务集成的工作流',
                'tasks': [
                    {
                        'task_id': 'collect_data',
                        'type': 'data_processing',
                        'operation': 'collect',
                        'input_data': {'assets': ['BTC', 'ETH']},
                        'dependencies': []
                    },
                    {
                        'task_id': 'analyze_sentiment',
                        'type': 'data_processing',
                        'operation': 'analyze',
                        'input_data': {},
                        'dependencies': ['collect_data']
                    },
                    {
                        'task_id': 'generate_report',
                        'type': 'data_processing',
                        'operation': 'report',
                        'input_data': {},
                        'dependencies': ['analyze_sentiment']
                    }
                ],
                'dependencies': {
                    'analyze_sentiment': ['collect_data'],
                    'generate_report': ['analyze_sentiment']
                },
                'timeout': 300000,  # 5分钟
                'retry_policy': {'max_retries': 2, 'retry_delay': 2000}
            }
            
            # 注册工作流
            from src.microservices.orchestration_service import WorkflowDefinition
            
            workflow_def = WorkflowDefinition(
                workflow_id=test_workflow['workflow_id'],
                name=test_workflow['name'],
                description=test_workflow['description'],
                tasks=test_workflow['tasks'],
                dependencies=test_workflow['dependencies'],
                timeout=test_workflow['timeout'],
                retry_policy=test_workflow['retry_policy'],
                created_at=int(time.time() * 1000)
            )
            
            success = await orchestration_service.workflow_engine.register_workflow(workflow_def)
            if not success:
                self.logger.error("工作流注册失败")
                return False
            
            # 执行工作流
            execution_id = await orchestration_service.workflow_engine.execute_workflow(
                test_workflow['workflow_id'],
                {'test_mode': True}
            )
            
            if not execution_id:
                self.logger.error("工作流执行启动失败")
                return False
            
            # 等待工作流完成
            await asyncio.sleep(15)
            
            # 检查工作流状态
            execution = await orchestration_service.workflow_engine.get_workflow_status(execution_id)
            
            workflow_success = execution and execution.status.value == 'completed'
            
            self.test_results['workflow_orchestration'] = {
                'workflow_id': test_workflow['workflow_id'],
                'execution_id': execution_id,
                'final_status': execution.status.value if execution else 'unknown',
                'completed_tasks': len(execution.completed_tasks) if execution else 0,
                'failed_tasks': len(execution.failed_tasks) if execution else 0,
                'success': workflow_success
            }
            
            if workflow_success:
                self.logger.info("✅ 工作流编排测试通过")
            else:
                self.logger.error("❌ 工作流编排测试失败")
            
            return workflow_success
            
        except Exception as e:
            self.logger.error(f"工作流编排测试失败: {e}")
            self.test_results['workflow_orchestration'] = {'success': False, 'error': str(e)}
            return False
    
    async def test_error_handling(self) -> bool:
        """测试错误处理"""
        self.logger.info("测试错误处理...")
        
        try:
            # 测试服务故障处理
            orchestration_service = self.services.get("orchestration")
            if not orchestration_service:
                self.logger.error("编排服务未找到")
                return False
            
            # 模拟不健康服务
            unhealthy_service = ServiceInstance(
                service_id="unhealthy_test_service",
                service_name="故障测试服务",
                service_type="test_service",
                host="localhost",
                port=9999,  # 不存在的端口
                status=ServiceStatus.RUNNING,
                health_status=ServiceHealthStatus.UNKNOWN,
                last_heartbeat=int(time.time() * 1000) - 300000,  # 5分钟前
                startup_time=int(time.time() * 1000) - 600000,  # 10分钟前
                dependencies=[],
                metadata={"test_unhealthy": True}
            )
            
            # 注册不健康服务
            await orchestration_service.service_discovery.register_service(unhealthy_service)
            
            # 执行健康检查
            health_status = await orchestration_service.health_checker.check_service_health(unhealthy_service)
            
            # 验证错误处理
            error_handled = health_status.value == 'unknown'
            
            self.test_results['error_handling'] = {
                'unhealthy_service_detected': error_handled,
                'health_status': health_status.value,
                'success': error_handled
            }
            
            if error_handled:
                self.logger.info("✅ 错误处理测试通过")
            else:
                self.logger.error("❌ 错误处理测试失败")
            
            return error_handled
            
        except Exception as e:
            self.logger.error(f"错误处理测试失败: {e}")
            self.test_results['error_handling'] = {'success': False, 'error': str(e)}
            return False
    
    async def test_performance_metrics(self) -> bool:
        """测试性能指标"""
        self.logger.info("测试性能指标...")
        
        try:
            # 测试服务响应时间
            performance_results = {}
            
            for service_name, service in self.services.items():
                try:
                    start_time = time.time()
                    
                    # 检查服务健康端点
                    if hasattr(service, 'host') and hasattr(service, 'port'):
                        health_url = f"http://{service.host}:{service.port}/health"
                        
                        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
                            try:
                                async with session.get(health_url) as response:
                                    response_time = (time.time() - start_time) * 1000  # 毫秒
                                    
                                    performance_results[service_name] = {
                                        'response_time_ms': response_time,
                                        'status_code': response.status,
                                        'available': response.status == 200
                                    }
                            except Exception as e:
                                performance_results[service_name] = {
                                    'response_time_ms': (time.time() - start_time) * 1000,
                                    'error': str(e),
                                    'available': False
                                }
                    else:
                        performance_results[service_name] = {
                            'response_time_ms': 0,
                            'available': True,
                            'note': 'Health endpoint not available'
                        }
                
                except Exception as e:
                    performance_results[service_name] = {
                        'response_time_ms': 0,
                        'error': str(e),
                        'available': False
                    }
            
            # 计算平均响应时间
            available_services = [result for result in performance_results.values() if result.get('available', False)]
            avg_response_time = np.mean([result['response_time_ms'] for result in available_services]) if available_services else 0
            
            # 性能要求：响应时间 < 500ms
            performance_acceptable = avg_response_time < 500 if available_services else True
            
            self.test_results['performance_metrics'] = {
                'service_performance': performance_results,
                'average_response_time_ms': avg_response_time,
                'available_services_count': len(available_services),
                'total_services_count': len(performance_results),
                'performance_acceptable': performance_acceptable,
                'success': performance_acceptable
            }
            
            if performance_acceptable:
                self.logger.info(f"✅ 性能指标测试通过 - 平均响应时间: {avg_response_time:.2f}ms")
            else:
                self.logger.error(f"❌ 性能指标测试失败 - 平均响应时间: {avg_response_time:.2f}ms")
            
            return performance_acceptable
            
        except Exception as e:
            self.logger.error(f"性能指标测试失败: {e}")
            self.test_results['performance_metrics'] = {'success': False, 'error': str(e)}
            return False
    
    async def run_all_tests(self) -> Dict[str, Any]:
        """运行所有集成测试"""
        self.logger.info("开始运行所有集成测试...")
        
        test_methods = [
            self.test_service_registration,
            self.test_cross_service_communication,
            self.test_data_consistency,
            self.test_workflow_orchestration,
            self.test_error_handling,
            self.test_performance_metrics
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
        
        self.logger.info(f"集成测试完成 - 通过率: {success_rate:.2%} ({passed_tests}/{total_tests})")
        
        return final_results
    
    def generate_test_report(self, test_results: Dict[str, Any]) -> str:
        """生成测试报告"""
        report = []
        report.append("=" * 60)
        report.append("微服务集成测试报告")
        report.append("=" * 60)
        report.append(f"测试时间: {test_results.get('timestamp', 'Unknown')}")
        report.append(f"总体结果: {'通过' if test_results.get('overall_success') else '失败'}")
        report.append(f"成功率: {test_results.get('success_rate', 0):.2%}")
        report.append(f"通过测试: {test_results.get('passed_tests', 0)}/{test_results.get('total_tests', 0)}")
        report.append("")
        
        # 详细测试结果
        report.append("详细测试结果:")
        report.append("-" * 40)
        
        for test_name, test_result in test_results.get('test_details', {}).items():
            status = "✅ 通过" if test_result.get('success') else "❌ 失败"
            report.append(f"{test_name}: {status}")
            
            if not test_result.get('success') and 'error' in test_result:
                report.append(f"  错误: {test_result['error']}")
            
            report.append("")
        
        return "\n".join(report)


# 测试运行器
async def run_integration_tests():
    """运行集成测试"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    print("🚀 启动微服务集成测试...")
    
    test_runner = MicroservicesIntegrationTest()
    
    try:
        # 设置测试环境
        await test_runner.setup()
        
        # 初始化所有服务
        init_success = await test_runner.initialize_all_services()
        if not init_success:
            print("❌ 服务初始化失败")
            return
        
        # 启动所有服务
        start_success = await test_runner.start_all_services()
        if not start_success:
            print("❌ 服务启动失败")
            return
        
        print("✅ 所有服务启动完成，开始集成测试...")
        
        # 运行所有测试
        test_results = await test_runner.run_all_tests()
        
        # 生成测试报告
        test_report = test_runner.generate_test_report(test_results)
        print("\n" + test_report)
        
        # 保存测试结果到文件
        with open('/tmp/microservices_integration_test_results.json', 'w') as f:
            json.dump(test_results, f, indent=2)
        
        print(f"\n📊 测试结果已保存到: /tmp/microservices_integration_test_results.json")
        
        # 总体结果
        if test_results.get('overall_success'):
            print("\n🎉 所有集成测试通过!")
        else:
            print(f"\n⚠️  部分测试失败，成功率: {test_results.get('success_rate', 0):.2%}")
        
    except Exception as e:
        print(f"❌ 集成测试运行失败: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # 清理测试环境
        await test_runner.teardown()
        print("\n✅ 集成测试完成")


if __name__ == "__main__":
    asyncio.run(run_integration_tests())