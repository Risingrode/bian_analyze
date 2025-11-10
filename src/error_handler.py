"""
统一错误处理模块 - 提升系统健壮性
"""

import logging
import functools
import time
from typing import Callable, Any, Optional, Dict
from datetime import datetime


class ErrorHandler:
    """统一错误处理器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.error_stats = {
            'total_errors': 0,
            'api_errors': 0,
            'analysis_errors': 0,
            'data_errors': 0,
            'last_error_time': None
        }
    
    def retry_on_failure(self, max_retries: int = 3, delay: float = 1.0, 
                        backoff: float = 2.0, exceptions: tuple = (Exception,)):
        """
        重试装饰器 - 失败时自动重试
        
        Args:
            max_retries: 最大重试次数
            delay: 初始延迟时间（秒）
            backoff: 延迟倍数
            exceptions: 需要重试的异常类型
        """
        def decorator(func: Callable) -> Callable:
            @functools.wraps(func)
            def wrapper(*args, **kwargs) -> Any:
                current_delay = delay
                last_exception = None
                
                for attempt in range(max_retries + 1):
                    try:
                        return func(*args, **kwargs)
                    except exceptions as e:
                        last_exception = e
                        
                        if attempt < max_retries:
                            self.logger.warning(
                                f"{func.__name__} 失败 (尝试 {attempt + 1}/{max_retries}): {e}"
                            )
                            time.sleep(current_delay)
                            current_delay *= backoff
                        else:
                            self.logger.error(
                                f"{func.__name__} 重试{max_retries}次后仍失败: {e}"
                            )
                            self._record_error('api_errors')
                
                # 返回默认值而不是抛出异常
                return self._get_default_return_value(func)
            
            return wrapper
        return decorator
    
    def safe_execute(self, default_return: Any = None):
        """
        安全执行装饰器 - 捕获所有异常并返回默认值
        
        Args:
            default_return: 发生异常时的默认返回值
        """
        def decorator(func: Callable) -> Callable:
            @functools.wraps(func)
            def wrapper(*args, **kwargs) -> Any:
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    self.logger.error(f"{func.__name__} 执行异常: {e}", exc_info=True)
                    self._record_error('analysis_errors')
                    return default_return
            
            return wrapper
        return decorator
    
    def validate_data(self, data: Any, data_type: str) -> bool:
        """
        数据验证
        
        Args:
            data: 待验证的数据
            data_type: 数据类型 (klines, ticker, technical)
        
        Returns:
            验证是否通过
        """
        try:
            if data is None:
                return False
            
            if data_type == 'klines':
                return self._validate_klines(data)
            elif data_type == 'ticker':
                return self._validate_ticker(data)
            elif data_type == 'technical':
                return self._validate_technical(data)
            else:
                return True
                
        except Exception as e:
            self.logger.error(f"数据验证异常: {e}")
            self._record_error('data_errors')
            return False
    
    def _validate_klines(self, klines) -> bool:
        """验证K线数据"""
        if not hasattr(klines, '__len__') or len(klines) == 0:
            return False
        
        # 检查必要的列
        required_cols = ['open', 'high', 'low', 'close', 'volume']
        if hasattr(klines, 'columns'):
            return all(col in klines.columns for col in required_cols)
        
        return True
    
    def _validate_ticker(self, ticker: Dict) -> bool:
        """验证行情数据"""
        if not isinstance(ticker, dict):
            return False
        
        required_keys = ['symbol', 'lastPrice']
        return all(key in ticker for key in required_keys)
    
    def _validate_technical(self, technical: Dict) -> bool:
        """验证技术分析数据"""
        if not isinstance(technical, dict):
            return False
        
        # 至少包含一个技术指标
        indicators = ['rsi', 'macd', 'trend']
        return any(key in technical for key in indicators)
    
    def _record_error(self, error_type: str):
        """记录错误统计"""
        self.error_stats['total_errors'] += 1
        if error_type in self.error_stats:
            self.error_stats[error_type] += 1
        self.error_stats['last_error_time'] = datetime.now()
    
    def _get_default_return_value(self, func: Callable) -> Any:
        """根据函数名推断默认返回值"""
        func_name = func.__name__.lower()
        
        if 'list' in func_name or 'get_symbols' in func_name:
            return []
        elif 'dict' in func_name or 'analyze' in func_name or 'score' in func_name:
            return {}
        elif 'bool' in func_name or 'is_' in func_name or 'has_' in func_name:
            return False
        elif 'count' in func_name or 'number' in func_name:
            return 0
        elif 'float' in func_name or 'price' in func_name or 'score' in func_name:
            return 0.0
        else:
            return None
    
    def get_error_stats(self) -> Dict:
        """获取错误统计信息"""
        return self.error_stats.copy()
    
    def reset_stats(self):
        """重置错误统计"""
        self.error_stats = {
            'total_errors': 0,
            'api_errors': 0,
            'analysis_errors': 0,
            'data_errors': 0,
            'last_error_time': None
        }


# 全局错误处理器实例
error_handler = ErrorHandler()


def retry_on_failure(*args, **kwargs):
    """重试装饰器的快捷方式"""
    return error_handler.retry_on_failure(*args, **kwargs)


def safe_execute(*args, **kwargs):
    """安全执行装饰器的快捷方式"""
    return error_handler.safe_execute(*args, **kwargs)


