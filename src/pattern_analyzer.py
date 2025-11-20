"""
K线形态分析模块 - 封装形态识别和分析逻辑
"""

import pandas as pd
from typing import Dict, List, Optional
import logging
from .candlestick_patterns import CandlestickPatternRecognizer


class PatternAnalyzer:
    """K线形态分析器 - 简化接口，便于集成"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.recognizer = CandlestickPatternRecognizer()
    
    def analyze(self, klines_1d: pd.DataFrame) -> Dict:
        """
        分析K线形态
        
        Args:
            klines_1d: 日线K线数据
            
        Returns:
            分析结果字典
        """
        if len(klines_1d) < 3:
            return self._empty_result()
        
        try:
            # 识别最近20根K线中的形态
            recent_data = klines_1d.tail(20)
            patterns = self.recognizer.recognize_patterns(recent_data)
            
            if not patterns:
                return self._empty_result()
            
            summary = self.recognizer.get_pattern_summary(patterns)
            
            return {
                'patterns': patterns,
                'summary': summary,
                'signal': self._determine_signal(summary),
                'strength': self._calculate_strength(summary)
            }
            
        except Exception as e:
            self.logger.warning(f"形态分析异常: {e}")
            return self._empty_result()
    
    def _determine_signal(self, summary: Dict) -> str:
        """判断总体信号方向"""
        bullish = summary.get('bullish', 0)
        bearish = summary.get('bearish', 0)
        
        if bullish > bearish + 1:
            return 'bullish'
        elif bearish > bullish + 1:
            return 'bearish'
        else:
            return 'neutral'
    
    def _calculate_strength(self, summary: Dict) -> float:
        """计算信号强度"""
        avg_strength = summary.get('average_strength', 50)
        bullish = summary.get('bullish', 0)
        bearish = summary.get('bearish', 0)
        
        # 形态多加强
        pattern_count = bullish + bearish
        if pattern_count >= 3:
            bonus = 10
        elif pattern_count >= 2:
            bonus = 5
        else:
            bonus = 0
        
        return min(100, avg_strength + bonus)
    
    def _empty_result(self) -> Dict:
        """返回空结果"""
        return {
            'patterns': [],
            'summary': {
                'total': 0,
                'bullish': 0,
                'bearish': 0,
                'neutral': 0,
                'average_strength': 50
            },
            'signal': 'neutral',
            'strength': 50
        }

