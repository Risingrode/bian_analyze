"""
数据验证模块 - 确保数据质量
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple, Any
import logging


class DataValidator:
    """数据验证器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def validate_klines(self, klines: pd.DataFrame, min_length: int = 3) -> Tuple[bool, str]:
        """
        验证K线数据
        
        Returns:
            (是否有效, 错误信息)
        """
        try:
            # 检查是否为空
            if klines is None or len(klines) == 0:
                return False, "K线数据为空"
            
            # 检查最小长度
            if len(klines) < min_length:
                return False, f"K线数据不足{min_length}根"
            
            # 检查必要的列
            required_cols = ['open', 'high', 'low', 'close', 'volume']
            missing_cols = [col for col in required_cols if col not in klines.columns]
            if missing_cols:
                return False, f"缺少列: {', '.join(missing_cols)}"
            
            # 检查数据类型
            for col in required_cols:
                if not pd.api.types.is_numeric_dtype(klines[col]):
                    return False, f"列 {col} 不是数值类型"
            
            # 检查数据有效性
            if klines[required_cols].isnull().any().any():
                return False, "存在空值"
            
            # 检查价格逻辑
            invalid_rows = (
                (klines['high'] < klines['low']) |
                (klines['high'] < klines['open']) |
                (klines['high'] < klines['close']) |
                (klines['low'] > klines['open']) |
                (klines['low'] > klines['close'])
            )
            if invalid_rows.any():
                return False, "存在价格逻辑错误（high < low 等）"
            
            # 检查负值
            if (klines[required_cols] < 0).any().any():
                return False, "存在负值"
            
            return True, "验证通过"
            
        except Exception as e:
            return False, f"验证异常: {e}"
    
    def validate_ticker(self, ticker: Dict) -> Tuple[bool, str]:
        """验证行情数据"""
        try:
            if not ticker:
                return False, "行情数据为空"
            
            # 检查必要字段
            required_fields = ['symbol', 'lastPrice']
            missing_fields = [f for f in required_fields if f not in ticker]
            if missing_fields:
                return False, f"缺少字段: {', '.join(missing_fields)}"
            
            # 检查价格有效性
            try:
                price = float(ticker['lastPrice'])
                if price <= 0:
                    return False, "价格必须大于0"
            except (ValueError, TypeError):
                return False, "价格格式错误"
            
            return True, "验证通过"
            
        except Exception as e:
            return False, f"验证异常: {e}"
    
    def validate_technical_indicators(self, tech: Dict) -> Tuple[bool, str]:
        """验证技术指标数据"""
        try:
            if not tech:
                return False, "技术指标数据为空"
            
            # 检查是否包含至少一个指标
            indicators = ['rsi', 'macd', 'trend', 'volume']
            if not any(key in tech for key in indicators):
                return False, "未包含任何技术指标"
            
            # 验证RSI值范围
            if 'rsi' in tech:
                rsi_info = tech['rsi']
                if isinstance(rsi_info, dict) and 'value' in rsi_info:
                    rsi = rsi_info['value']
                    if not (0 <= rsi <= 100):
                        return False, f"RSI值超出范围: {rsi}"
            
            return True, "验证通过"
            
        except Exception as e:
            return False, f"验证异常: {e}"
    
    def sanitize_score(self, score: float, min_val: float = 0, max_val: float = 100) -> float:
        """
        清理评分数据，确保在有效范围内
        
        Args:
            score: 原始评分
            min_val: 最小值
            max_val: 最大值
        
        Returns:
            清理后的评分
        """
        try:
            # 处理NaN和无穷大
            if pd.isna(score) or np.isinf(score):
                return (min_val + max_val) / 2
            
            # 限制范围
            return max(min_val, min(max_val, float(score)))
            
        except (ValueError, TypeError):
            return (min_val + max_val) / 2
    
    def sanitize_dict(self, data: Dict, default_value: Any = None) -> Dict:
        """
        清理字典数据，移除无效值
        
        Args:
            data: 原始字典
            default_value: 默认值
        
        Returns:
            清理后的字典
        """
        if not isinstance(data, dict):
            return {}
        
        cleaned = {}
        for key, value in data.items():
            try:
                # 跳过None值
                if value is None:
                    if default_value is not None:
                        cleaned[key] = default_value
                    continue
                
                # 处理数值类型
                if isinstance(value, (int, float)):
                    if pd.isna(value) or np.isinf(value):
                        if default_value is not None:
                            cleaned[key] = default_value
                    else:
                        cleaned[key] = value
                else:
                    cleaned[key] = value
                    
            except Exception as e:
                self.logger.debug(f"清理字典键 {key} 时异常: {e}")
                if default_value is not None:
                    cleaned[key] = default_value
        
        return cleaned
    
    def check_data_freshness(self, timestamp: float, max_age_seconds: int = 300) -> bool:
        """
        检查数据是否新鲜
        
        Args:
            timestamp: 数据时间戳
            max_age_seconds: 最大允许年龄（秒）
        
        Returns:
            数据是否新鲜
        """
        try:
            import time
            current_time = time.time()
            age = current_time - timestamp
            return age <= max_age_seconds
        except Exception:
            return False
    
    def validate_symbol(self, symbol: str) -> Tuple[bool, str]:
        """验证交易对符号"""
        if not symbol:
            return False, "交易对为空"
        
        if not isinstance(symbol, str):
            return False, "交易对格式错误"
        
        # 基本格式检查
        if len(symbol) < 3:
            return False, "交易对长度不足"
        
        # 检查是否包含USDT等常见计价货币
        valid_quotes = ['USDT', 'BUSD', 'BTC', 'ETH', 'BNB']
        if not any(symbol.endswith(quote) for quote in valid_quotes):
            return False, f"不支持的计价货币"
        
        return True, "验证通过"


# 全局验证器实例
data_validator = DataValidator()


