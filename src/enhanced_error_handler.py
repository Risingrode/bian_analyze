"""
增强的错误处理和恢复系统
提供智能重试、熔断保护、降级策略等功能
"""

import asyncio
import time
import logging
import traceback
import json
import hashlib
from typing import Dict, List, Optional, Callable, Any, Union, Tuple
from datetime import datetime, timedelta
from enum import Enum
from dataclasses import dataclass, field
from functools import wraps
import threading
import weakref
from collections import defaultdict, deque
import random
import math


class ErrorSeverity(Enum):
    """错误严重程度"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ErrorCategory(Enum):
    """错误类别"""
    NETWORK = "network"
    API = "api"
    DATABASE = "database"
    TIMEOUT = "timeout"
    VALIDATION = "validation"
    SYSTEM = "system"
    UNKNOWN = "unknown"


@dataclass
class ErrorContext:
    """错误上下文信息"""
    error_type: str
    error_message: str
    severity: ErrorSeverity
    category: ErrorCategory
    timestamp: datetime
    function_name: str
    parameters: Dict = field(default_factory=dict)
    stack_trace: str = ""
    recovery_action: str = ""
    retry_count: int = 0
    context_id: str = ""


@dataclass
class RetryConfig:
    """重试配置"""
    max_attempts: int = 3
    base_delay: float = 1.0
    max_delay: float = 60.0
    exponential_base: float = 2.0
    jitter: bool = True
    backoff_strategy: str = "exponential"  # exponential, linear, fixed
    retry_on_exceptions: Tuple = (Exception,)
    
    def calculate_delay(self, attempt: int) -> float:
        """计算重试延迟"""
        if self.backoff_strategy == "exponential":
            delay = self.base_delay * (self.exponential_base ** (attempt - 1))
        elif self.backoff_strategy == "linear":
            delay = self.base_delay * attempt
        else:  # fixed
            delay = self.base_delay
        
        # 应用最大延迟限制
        delay = min(delay, self.max_delay)
        
        # 添加随机抖动
        if self.jitter:
            delay = delay * (0.5 + random.random() * 0.5)
        
        return delay


@dataclass
class CircuitBreakerConfig:
    """熔断器配置"""
    failure_threshold: int = 5
    recovery_timeout: int = 60  # 秒
    success_threshold: int = 3  # 半开状态下需要的成功次数
    half_open_max_calls: int = 10  # 半开状态最大调用次数


class EnhancedErrorHandler:
    """增强的错误处理器"""
    
    def __init__(self, max_error_history: int = 1000):
        self.max_error_history = max_error_history
        self.logger = logging.getLogger(__name__)
        
        # 错误历史记录
        self.error_history = deque(maxlen=max_error_history)
        self.error_counts = defaultdict(int)
        self.error_timestamps = defaultdict(list)
        
        # 熔断器状态
        self.circuit_breakers = {}
        self.circuit_breaker_locks = defaultdict(threading.Lock)
        
        # 恢复策略
        self.recovery_strategies = {}
        self.fallback_handlers = {}
        
        # 统计
        self.stats = {
            'total_errors': 0,
            'recovered_errors': 0,
            'circuit_breaker_activations': 0,
            'retry_attempts': 0,
            'successful_retries': 0
        }
        
        self.logger.info("✓ 增强错误处理器初始化完成")
    
    def register_recovery_strategy(self, error_category: ErrorCategory, 
                                 strategy: Callable):
        """注册恢复策略"""
        self.recovery_strategies[error_category] = strategy
        self.logger.info(f"✓ 注册恢复策略: {error_category.value}")
    
    def register_fallback_handler(self, function_name: str, 
                                fallback_handler: Callable):
        """注册降级处理函数"""
        self.fallback_handlers[function_name] = fallback_handler
        self.logger.info(f"✓ 注册降级处理: {function_name}")
    
    def record_error(self, error: Exception, context: Optional[Dict] = None) -> ErrorContext:
        """记录错误信息"""
        error_context = self._create_error_context(error, context)
        
        # 添加到历史记录
        self.error_history.append(error_context)
        
        # 更新错误计数
        error_key = f"{error_context.category.value}:{error_context.error_type}"
        self.error_counts[error_key] += 1
        self.error_timestamps[error_key].append(error_context.timestamp)
        
        # 清理旧的错误时间戳
        self._cleanup_old_timestamps(error_key)
        
        # 更新统计
        self.stats['total_errors'] += 1
        
        # 记录错误日志
        self._log_error(error_context)
        
        return error_context
    
    def _create_error_context(self, error: Exception, context: Optional[Dict] = None) -> ErrorContext:
        """创建错误上下文"""
        error_type = type(error).__name__
        error_message = str(error)
        
        # 确定错误类别和严重程度
        category = self._categorize_error(error)
        severity = self._determine_severity(error, category)
        
        # 获取调用栈
        stack_trace = traceback.format_exc()
        
        # 获取函数信息
        frame = traceback.extract_tb(error.__traceback__)[-1]
        function_name = frame.name
        
        # 创建上下文ID
        context_id = hashlib.md5(f"{error_type}:{error_message}:{time.time()}".encode()).hexdigest()[:12]
        
        return ErrorContext(
            error_type=error_type,
            error_message=error_message,
            severity=severity,
            category=category,
            timestamp=datetime.now(),
            function_name=function_name,
            parameters=context or {},
            stack_trace=stack_trace,
            context_id=context_id
        )
    
    def _categorize_error(self, error: Exception) -> ErrorCategory:
        """对错误进行分类"""
        error_type = type(error).__name__.lower()
        
        if any(keyword in error_type for keyword in ['connection', 'network', 'timeout', 'request']):
            return ErrorCategory.NETWORK
        elif any(keyword in error_type for keyword in ['api', 'binance', 'exchange']):
            return ErrorCategory.API
        elif any(keyword in error_type for keyword in ['database', 'sqlite', 'sql']):
            return ErrorCategory.DATABASE
        elif any(keyword in error_type for keyword in ['timeout', 'timelimit']):
            return ErrorCategory.TIMEOUT
        elif any(keyword in error_type for keyword in ['validation', 'valueerror', 'typeerror']):
            return ErrorCategory.VALIDATION
        elif any(keyword in error_type for keyword in ['memory', 'system', 'oserror']):
            return ErrorCategory.SYSTEM
        else:
            return ErrorCategory.UNKNOWN
    
    def _determine_severity(self, error: Exception, category: ErrorCategory) -> ErrorSeverity:
        """确定错误严重程度"""
        error_type = type(error).__name__
        
        # 关键错误
        if any(keyword in error_type.lower() for keyword in ['critical', 'fatal', 'emergency']):
            return ErrorSeverity.CRITICAL
        
        # API和网络错误通常为中等到高
        if category in [ErrorCategory.API, ErrorCategory.NETWORK]:
            return ErrorSeverity.HIGH
        
        # 数据库错误通常为高
        if category == ErrorCategory.DATABASE:
            return ErrorSeverity.HIGH
        
        # 超时错误为中等
        if category == ErrorCategory.TIMEOUT:
            return ErrorSeverity.MEDIUM
        
        # 验证错误为低
        if category == ErrorCategory.VALIDATION:
            return ErrorSeverity.LOW
        
        # 系统错误为高
        if category == ErrorCategory.SYSTEM:
            return ErrorSeverity.HIGH
        
        return ErrorSeverity.MEDIUM
    
    def _log_error(self, error_context: ErrorContext):
        """记录错误日志"""
        log_message = (
            f"错误 [{error_context.context_id}] | "
            f"类型: {error_context.error_type} | "
            f"类别: {error_context.category.value} | "
            f"严重程度: {error_context.severity.value} | "
            f"函数: {error_context.function_name} | "
            f"消息: {error_context.error_message}"
        )
        
        if error_context.severity == ErrorSeverity.CRITICAL:
            self.logger.critical(log_message)
        elif error_context.severity == ErrorSeverity.HIGH:
            self.logger.error(log_message)
        elif error_context.severity == ErrorSeverity.MEDIUM:
            self.logger.warning(log_message)
        else:
            self.logger.info(log_message)
    
    def _cleanup_old_timestamps(self, error_key: str, max_age_hours: int = 24):
        """清理旧的错误时间戳"""
        cutoff_time = datetime.now() - timedelta(hours=max_age_hours)
        timestamps = self.error_timestamps[error_key]
        
        # 保留最近的时间戳
        self.error_timestamps[error_key] = [
            ts for ts in timestamps if ts > cutoff_time
        ]
    
    def get_error_rate(self, category: ErrorCategory = None, 
                      time_window_minutes: int = 60) -> float:
        """获取错误率"""
        cutoff_time = datetime.now() - timedelta(minutes=time_window_minutes)
        
        relevant_errors = [
            error for error in self.error_history
            if error.timestamp > cutoff_time and
            (category is None or error.category == category)
        ]
        
        return len(relevant_errors) / time_window_minutes  # 错误数/分钟
    
    def should_activate_circuit_breaker(self, function_name: str, 
                                      config: CircuitBreakerConfig) -> bool:
        """检查是否应该激活熔断器"""
        with self.circuit_breaker_locks[function_name]:
            # 获取最近时间窗口内的错误
            cutoff_time = datetime.now() - timedelta(seconds=config.recovery_timeout)
            
            recent_errors = [
                error for error in self.error_history
                if (error.function_name == function_name and 
                    error.timestamp > cutoff_time and
                    error.severity in [ErrorSeverity.HIGH, ErrorSeverity.CRITICAL])
            ]
            
            return len(recent_errors) >= config.failure_threshold
    
    def attempt_recovery(self, error_context: ErrorContext) -> bool:
        """尝试错误恢复"""
        recovery_strategy = self.recovery_strategies.get(error_context.category)
        
        if recovery_strategy:
            try:
                self.logger.info(f"尝试恢复 {error_context.category.value} 类型错误: {error_context.context_id}")
                success = recovery_strategy(error_context)
                
                if success:
                    self.stats['recovered_errors'] += 1
                    error_context.recovery_action = f"自动恢复成功: {error_context.category.value}"
                    self.logger.info(f"✓ 错误恢复成功: {error_context.context_id}")
                else:
                    self.logger.warning(f"⚠️ 错误恢复失败: {error_context.context_id}")
                
                return success
                
            except Exception as e:
                self.logger.error(f"恢复策略执行失败: {e}")
                return False
        
        return False
    
    def execute_fallback(self, function_name: str, *args, **kwargs):
        """执行降级处理"""
        fallback_handler = self.fallback_handlers.get(function_name)
        
        if fallback_handler:
            self.logger.info(f"执行降级处理: {function_name}")
            return fallback_handler(*args, **kwargs)
        else:
            self.logger.warning(f"无降级处理可用: {function_name}")
            return None
    
    def get_error_statistics(self, hours: int = 24) -> Dict:
        """获取错误统计"""
        cutoff_time = datetime.now() - timedelta(hours=hours)
        
        recent_errors = [
            error for error in self.error_history
            if error.timestamp > cutoff_time
        ]
        
        # 按类别统计
        category_stats = defaultdict(int)
        severity_stats = defaultdict(int)
        function_stats = defaultdict(int)
        
        for error in recent_errors:
            category_stats[error.category.value] += 1
            severity_stats[error.severity.value] += 1
            function_stats[error.function_name] += 1
        
        return {
            'period_hours': hours,
            'total_errors': len(recent_errors),
            'by_category': dict(category_stats),
            'by_severity': dict(severity_stats),
            'by_function': dict(function_stats),
            'top_error_types': self._get_top_error_types(recent_errors, 10),
            'error_rate_per_minute': len(recent_errors) / (hours * 60),
            'recovery_rate': (self.stats['recovered_errors'] / max(self.stats['total_errors'], 1)) * 100
        }
    
    def _get_top_error_types(self, errors: List[ErrorContext], limit: int) -> List[Dict]:
        """获取最常见的错误类型"""
        type_counts = defaultdict(int)
        
        for error in errors:
            error_key = f"{error.category.value}:{error.error_type}"
            type_counts[error_key] += 1
        
        return [
            {'type': error_type, 'count': count}
            for error_type, count in sorted(type_counts.items(), key=lambda x: x[1], reverse=True)[:limit]
        ]
    
    def get_health_status(self) -> Dict:
        """获取系统健康状态"""
        recent_error_rate = self.get_error_rate(time_window_minutes=10)
        
        # 根据错误率确定健康状态
        if recent_error_rate < 1:  # 少于1个错误/分钟
            health_status = "healthy"
        elif recent_error_rate < 5:  # 1-5个错误/分钟
            health_status = "degraded"
        else:  # 超过5个错误/分钟
            health_status = "unhealthy"
        
        return {
            'status': health_status,
            'error_rate_per_minute': recent_error_rate,
            'total_errors': self.stats['total_errors'],
            'recovery_rate': (self.stats['recovered_errors'] / max(self.stats['total_errors'], 1)) * 100,
            'circuit_breakers_active': len([
                name for name, state in self.circuit_breakers.items()
                if state == "open"
            ]),
            'recent_errors': len([e for e in self.error_history if 
                                (datetime.now() - e.timestamp).total_seconds() < 300])  # 最近5分钟
        }


class SmartRetryDecorator:
    """智能重试装饰器"""
    
    def __init__(self, error_handler: EnhancedErrorHandler, 
                 retry_config: RetryConfig = None,
                 circuit_breaker_config: CircuitBreakerConfig = None):
        self.error_handler = error_handler
        self.retry_config = retry_config or RetryConfig()
        self.circuit_breaker_config = circuit_breaker_config or CircuitBreakerConfig()
    
    def __call__(self, func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            function_name = func.__name__
            
            # 检查熔断器
            if self._is_circuit_breaker_open(function_name):
                self.error_handler.logger.warning(f"熔断器激活，跳过执行: {function_name}")
                return self.error_handler.execute_fallback(function_name, *args, **kwargs)
            
            # 执行函数
            for attempt in range(1, self.retry_config.max_attempts + 1):
                try:
                    result = func(*args, **kwargs)
                    
                    # 记录成功，重置熔断器计数
                    self._record_success(function_name)
                    
                    if attempt > 1:
                        self.error_handler.stats['successful_retries'] += 1
                        self.error_handler.logger.info(f"重试成功: {function_name} (尝试 {attempt})")
                    
                    return result
                    
                except Exception as e:
                    # 检查是否应该重试
                    if not self._should_retry(e, attempt):
                        raise
                    
                    # 记录错误
                    context = {
                        'function_args': str(args),
                        'function_kwargs': str(kwargs),
                        'attempt': attempt
                    }
                    error_context = self.error_handler.record_error(e, context)
                    
                    # 尝试恢复
                    if self.error_handler.attempt_recovery(error_context):
                        continue
                    
                    # 检查是否激活熔断器
                    if self.error_handler.should_activate_circuit_breaker(
                        function_name, self.circuit_breaker_config
                    ):
                        self._activate_circuit_breaker(function_name)
                    
                    # 计算延迟
                    if attempt < self.retry_config.max_attempts:
                        delay = self.retry_config.calculate_delay(attempt)
                        self.error_handler.logger.info(
                            f"重试延迟: {function_name} - {delay:.1f}秒 (尝试 {attempt + 1}/{self.retry_config.max_attempts})"
                        )
                        time.sleep(delay)
                    
                    self.error_handler.stats['retry_attempts'] += 1
            
            # 所有重试都失败
            raise Exception(f"所有重试都失败: {function_name}")
        
        return wrapper
    
    def _should_retry(self, error: Exception, attempt: int) -> bool:
        """检查是否应该重试"""
        # 检查异常类型
        if not isinstance(error, self.retry_config.retry_on_exceptions):
            return False
        
        # 检查重试次数
        if attempt >= self.retry_config.max_attempts:
            return False
        
        return True
    
    def _is_circuit_breaker_open(self, function_name: str) -> bool:
        """检查熔断器是否开启"""
        return self.error_handler.circuit_breakers.get(function_name) == "open"
    
    def _activate_circuit_breaker(self, function_name: str):
        """激活熔断器"""
        with self.error_handler.circuit_breaker_locks[function_name]:
            self.error_handler.circuit_breakers[function_name] = "open"
            self.error_handler.stats['circuit_breaker_activations'] += 1
            
            self.error_handler.logger.critical(f"熔断器已激活: {function_name}")
    
    def _record_success(self, function_name: str):
        """记录成功，管理熔断器状态"""
        current_state = self.error_handler.circuit_breakers.get(function_name, "closed")
        
        with self.error_handler.circuit_breaker_locks[function_name]:
            if current_state == "half-open":
                # 在半开状态下记录成功
                success_count = getattr(self, '_half_open_success_count', {}).get(function_name, 0) + 1
                if not hasattr(self, '_half_open_success_count'):
                    self._half_open_success_count = {}
                self._half_open_success_count[function_name] = success_count
                
                if success_count >= self.circuit_breaker_config.success_threshold:
                    # 足够多的成功，关闭熔断器
                    self.error_handler.circuit_breakers[function_name] = "closed"
                    self._half_open_success_count[function_name] = 0
                    self.error_handler.logger.info(f"熔断器已关闭: {function_name}")
                    
            elif current_state == "open":
                # 检查是否应该转换到半开状态
                pass  # 这里可以添加超时检查逻辑


def retry_with_backoff(error_handler: EnhancedErrorHandler = None,
                      max_attempts: int = 3,
                      base_delay: float = 1.0,
                      exceptions: Tuple = (Exception,)):
    """简化的重试装饰器"""
    if error_handler is None:
        error_handler = EnhancedErrorHandler()
    
    retry_config = RetryConfig(
        max_attempts=max_attempts,
        base_delay=base_delay,
        retry_on_exceptions=exceptions
    )
    
    return SmartRetryDecorator(error_handler, retry_config)


# 预定义的恢复策略
def network_recovery_strategy(error_context: ErrorContext) -> bool:
    """网络错误恢复策略"""
    try:
        # 等待一段时间后重试
        wait_time = min(2 ** error_context.retry_count, 30)  # 指数退避，最大30秒
        time.sleep(wait_time)
        return True  # 表示可以尝试重试
    except Exception:
        return False


def api_recovery_strategy(error_context: ErrorContext) -> bool:
    """API错误恢复策略"""
    try:
        # 检查是否为速率限制
        if "rate limit" in error_context.error_message.lower():
            # 等待更长时间
            time.sleep(60)
            return True
        
        # 对于其他API错误，使用标准退避
        return network_recovery_strategy(error_context)
    except Exception:
        return False


def database_recovery_strategy(error_context: ErrorContext) -> bool:
    """数据库错误恢复策略"""
    try:
        # 简单的重试策略
        time.sleep(1)
        return True
    except Exception:
        return False


# 使用示例和测试
async def test_enhanced_error_handler():
    """测试增强错误处理器"""
    import logging
    
    # 设置日志
    logging.basicConfig(level=logging.INFO)
    
    print("🛡️ 增强错误处理器测试开始...")
    
    # 创建错误处理器
    error_handler = EnhancedErrorHandler(max_error_history=100)
    
    # 注册恢复策略
    error_handler.register_recovery_strategy(ErrorCategory.NETWORK, network_recovery_strategy)
    error_handler.register_recovery_strategy(ErrorCategory.API, api_recovery_strategy)
    error_handler.register_recovery_strategy(ErrorCategory.DATABASE, database_recovery_strategy)
    
    # 注册降级处理
    def fallback_data_fetch(*args, **kwargs):
        print("⚠️  执行降级处理: 返回缓存数据")
        return {"data": "cached_data", "status": "fallback"}
    
    error_handler.register_fallback_handler("fetch_data", fallback_data_fetch)
    
    try:
        # 测试1: 正常的函数调用
        print("\n1. 测试正常函数调用...")
        
        @retry_with_backoff(error_handler, max_attempts=2, base_delay=0.1)
        def successful_function():
            return "success"
        
        result = successful_function()
        print(f"正常函数结果: {result}")
        
        # 测试2: 可恢复的错误
        print("\n2. 测试可恢复错误...")
        
        attempt_count = 0
        
        @retry_with_backoff(error_handler, max_attempts=3, base_delay=0.1)
        def recoverable_function():
            nonlocal attempt_count
            attempt_count += 1
            
            if attempt_count < 3:
                raise ConnectionError("模拟网络错误")
            return f"成功恢复 (尝试 {attempt_count})"
        
        result = recoverable_function()
        print(f"可恢复函数结果: {result}")
        
        # 测试3: 不可恢复的错误
        print("\n3. 测试不可恢复错误...")
        
        @retry_with_backoff(error_handler, max_attempts=2, base_delay=0.1)
        def unrecoverable_function():
            raise ValueError("不可恢复的验证错误")
        
        try:
            result = unrecoverable_function()
        except Exception as e:
            print(f"预期的不可恢复错误: {e}")
        
        # 测试4: 错误记录和统计
        print("\n4. 测试错误记录和统计...")
        
        # 模拟一些错误
        errors = [
            ConnectionError("网络连接失败"),
            TimeoutError("请求超时"),
            ValueError("参数验证失败"),
            RuntimeError("运行时错误")
        ]
        
        for error in errors:
            try:
                raise error
            except Exception as e:
                error_handler.record_error(e, {"test": True})
        
        # 获取错误统计
        error_stats = error_handler.get_error_statistics(hours=1)
        print(f"错误统计: {json.dumps(error_stats, indent=2, default=str)}")
        
        # 测试5: 系统健康状态
        print("\n5. 测试系统健康状态...")
        
        health_status = error_handler.get_health_status()
        print(f"系统健康状态: {health_status}")
        
        # 测试6: 熔断器机制
        print("\n6. 测试熔断器机制...")
        
        # 配置熔断器
        circuit_config = CircuitBreakerConfig(
            failure_threshold=3,
            recovery_timeout=10,
            success_threshold=2
        )
        
        retry_config = RetryConfig(
            max_attempts=5,
            base_delay=0.1,
            retry_on_exceptions=(ConnectionError, TimeoutError)
        )
        
        smart_retry = SmartRetryDecorator(
            error_handler, 
            retry_config, 
            circuit_config
        )
        
        failure_count = 0
        
        @smart_retry
        def circuit_breaker_test():
            nonlocal failure_count
            failure_count += 1
            
            if failure_count <= 4:  # 前4次调用都失败
                raise ConnectionError(f"模拟连接错误 #{failure_count}")
            return f"成功调用 #{failure_count}"
        
        # 前几次调用应该失败并触发熔断器
        for i in range(6):
            try:
                result = circuit_breaker_test()
                print(f"调用 {i+1}: {result}")
            except Exception as e:
                print(f"调用 {i+1} 失败: {e}")
        
        return True
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False
        
    finally:
        # 显示最终统计
        print(f"\n📊 最终错误处理统计:")
        print(f"总错误数: {error_handler.stats['total_errors']}")
        print(f"恢复成功: {error_handler.stats['recovered_errors']}")
        print(f"重试尝试: {error_handler.stats['retry_attempts']}")
        print(f"重试成功: {error_handler.stats['successful_retries']}")
        print(f"熔断器激活: {error_handler.stats['circuit_breaker_activations']}")


if __name__ == "__main__":
    # 运行测试
    asyncio.run(test_enhanced_error_handler())