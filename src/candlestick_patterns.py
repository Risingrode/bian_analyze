"""
K线形态识别系统
包含所有常见的K线形态模板和识别算法
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple
from enum import Enum
import logging


class PatternType(Enum):
    """形态类型"""
    # 看涨形态
    HAMMER = "锤子线"
    INVERTED_HAMMER = "倒锤子"
    BULLISH_ENGULFING = "看涨吞没"
    PIERCING_LINE = "刺透形态"
    MORNING_STAR = "早晨之星"
    THREE_WHITE_SOLDIERS = "红三兵"
    BULLISH_HARAMI = "看涨孕线"
    TWEEZER_BOTTOM = "镊子底"
    DRAGONFLY_DOJI = "蜻蜓十字"
    
    # 看跌形态
    HANGING_MAN = "上吊线"
    SHOOTING_STAR = "流星线"
    BEARISH_ENGULFING = "看跌吞没"
    DARK_CLOUD_COVER = "乌云盖顶"
    EVENING_STAR = "黄昏之星"
    THREE_BLACK_CROWS = "三只乌鸦"
    BEARISH_HARAMI = "看跌孕线"
    TWEEZER_TOP = "镊子顶"
    GRAVESTONE_DOJI = "墓碑十字"
    
    # 中性/反转形态
    DOJI = "十字星"
    SPINNING_TOP = "陀螺线"
    LONG_LEGGED_DOJI = "长腿十字"
    
    # 持续形态
    RISING_THREE_METHODS = "上升三法"
    FALLING_THREE_METHODS = "下降三法"
    UPSIDE_GAP_TWO_CROWS = "向上跳空两只乌鸦"
    THREE_LINE_STRIKE = "三线打击"


class CandlestickPatternRecognizer:
    """K线形态识别器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        
        # 形态识别阈值
        self.body_ratio_threshold = 0.1  # 实体占比阈值
        self.shadow_ratio_threshold = 2.0  # 影线比例阈值
        self.engulfing_threshold = 0.05  # 吞没形态阈值
        
    def recognize_patterns(self, df: pd.DataFrame) -> List[Dict]:
        """
        识别所有K线形态
        
        Args:
            df: K线数据 (需包含 open, high, low, close, volume)
            
        Returns:
            识别到的形态列表
        """
        if len(df) < 3:
            return []
        
        patterns = []
        
        # 单K线形态
        patterns.extend(self._recognize_single_candle_patterns(df))
        
        # 双K线形态
        if len(df) >= 2:
            patterns.extend(self._recognize_two_candle_patterns(df))
        
        # 三K线形态
        if len(df) >= 3:
            patterns.extend(self._recognize_three_candle_patterns(df))
        
        # 多K线形态
        if len(df) >= 5:
            patterns.extend(self._recognize_multi_candle_patterns(df))
        
        return patterns
    
    def _recognize_single_candle_patterns(self, df: pd.DataFrame) -> List[Dict]:
        """识别单K线形态"""
        patterns = []
        last_idx = len(df) - 1
        
        if last_idx < 0:
            return patterns
        
        candle = df.iloc[last_idx]
        
        # 计算K线特征
        body_size = abs(candle['close'] - candle['open'])
        total_range = candle['high'] - candle['low']
        upper_shadow = candle['high'] - max(candle['open'], candle['close'])
        lower_shadow = min(candle['open'], candle['close']) - candle['low']
        
        if total_range == 0:
            return patterns
        
        body_ratio = body_size / total_range
        
        # 1. 十字星 (Doji)
        if body_ratio < 0.1:
            if upper_shadow > body_size * 3 and lower_shadow > body_size * 3:
                patterns.append(self._create_pattern(
                    PatternType.LONG_LEGGED_DOJI, last_idx, 'neutral',
                    "长腿十字星，市场犹豫不决", 60
                ))
            elif lower_shadow > body_size * 5:
                patterns.append(self._create_pattern(
                    PatternType.DRAGONFLY_DOJI, last_idx, 'bullish',
                    "蜻蜓十字，强烈看涨信号", 75
                ))
            elif upper_shadow > body_size * 5:
                patterns.append(self._create_pattern(
                    PatternType.GRAVESTONE_DOJI, last_idx, 'bearish',
                    "墓碑十字，强烈看跌信号", 75
                ))
            else:
                patterns.append(self._create_pattern(
                    PatternType.DOJI, last_idx, 'neutral',
                    "十字星，可能反转", 50
                ))
        
        # 2. 锤子线 (Hammer)
        elif (lower_shadow > body_size * 2 and 
              upper_shadow < body_size * 0.3 and
              body_ratio > 0.1):
            if candle['close'] > candle['open']:  # 阳线
                patterns.append(self._create_pattern(
                    PatternType.HAMMER, last_idx, 'bullish',
                    "锤子线，底部反转信号", 80
                ))
            else:  # 阴线
                if last_idx > 0 and self._is_downtrend(df, last_idx):
                    patterns.append(self._create_pattern(
                        PatternType.HAMMER, last_idx, 'bullish',
                        "锤子线（阴线），底部反转", 70
                    ))
        
        # 3. 倒锤子 (Inverted Hammer)
        elif (upper_shadow > body_size * 2 and 
              lower_shadow < body_size * 0.3 and
              body_ratio > 0.1):
            if last_idx > 0 and self._is_downtrend(df, last_idx):
                patterns.append(self._create_pattern(
                    PatternType.INVERTED_HAMMER, last_idx, 'bullish',
                    "倒锤子线，可能底部反转", 65
                ))
        
        # 4. 上吊线 (Hanging Man)
        elif (lower_shadow > body_size * 2 and 
              upper_shadow < body_size * 0.3):
            if last_idx > 0 and self._is_uptrend(df, last_idx):
                patterns.append(self._create_pattern(
                    PatternType.HANGING_MAN, last_idx, 'bearish',
                    "上吊线，顶部反转警告", 70
                ))
        
        # 5. 流星线 (Shooting Star)
        elif (upper_shadow > body_size * 2 and 
              lower_shadow < body_size * 0.3):
            if last_idx > 0 and self._is_uptrend(df, last_idx):
                patterns.append(self._create_pattern(
                    PatternType.SHOOTING_STAR, last_idx, 'bearish',
                    "流星线，顶部反转信号", 75
                ))
        
        # 6. 陀螺线 (Spinning Top)
        elif (0.1 < body_ratio < 0.4 and 
              upper_shadow > body_size * 0.5 and 
              lower_shadow > body_size * 0.5):
            patterns.append(self._create_pattern(
                PatternType.SPINNING_TOP, last_idx, 'neutral',
                "陀螺线，市场犹豫", 45
            ))
        
        return patterns
    
    def _recognize_two_candle_patterns(self, df: pd.DataFrame) -> List[Dict]:
        """识别双K线形态"""
        patterns = []
        last_idx = len(df) - 1
        
        if last_idx < 1:
            return patterns
        
        prev = df.iloc[last_idx - 1]
        curr = df.iloc[last_idx]
        
        prev_body = abs(prev['close'] - prev['open'])
        curr_body = abs(curr['close'] - curr['open'])
        
        # 1. 看涨吞没 (Bullish Engulfing)
        if (prev['close'] < prev['open'] and  # 前一根是阴线
            curr['close'] > curr['open'] and  # 当前是阳线
            curr['open'] < prev['close'] and  # 开盘低于前收
            curr['close'] > prev['open'] and  # 收盘高于前开
            curr_body > prev_body * 1.1):     # 实体更大
            
            patterns.append(self._create_pattern(
                PatternType.BULLISH_ENGULFING, last_idx - 1, 'bullish',
                "看涨吞没，强烈买入信号", 85
            ))
        
        # 2. 看跌吞没 (Bearish Engulfing)
        elif (prev['close'] > prev['open'] and  # 前一根是阳线
              curr['close'] < curr['open'] and  # 当前是阴线
              curr['open'] > prev['close'] and  # 开盘高于前收
              curr['close'] < prev['open'] and  # 收盘低于前开
              curr_body > prev_body * 1.1):     # 实体更大
            
            patterns.append(self._create_pattern(
                PatternType.BEARISH_ENGULFING, last_idx - 1, 'bearish',
                "看跌吞没，强烈卖出信号", 85
            ))
        
        # 3. 刺透形态 (Piercing Line)
        elif (prev['close'] < prev['open'] and  # 前一根是阴线
              curr['close'] > curr['open'] and  # 当前是阳线
              curr['open'] < prev['low'] and    # 跳空低开
              curr['close'] > (prev['open'] + prev['close']) / 2 and  # 收在中点上
              curr['close'] < prev['open']):    # 但未完全吞没
            
            patterns.append(self._create_pattern(
                PatternType.PIERCING_LINE, last_idx - 1, 'bullish',
                "刺透形态，看涨反转", 75
            ))
        
        # 4. 乌云盖顶 (Dark Cloud Cover)
        elif (prev['close'] > prev['open'] and  # 前一根是阳线
              curr['close'] < curr['open'] and  # 当前是阴线
              curr['open'] > prev['high'] and   # 跳空高开
              curr['close'] < (prev['open'] + prev['close']) / 2 and  # 收在中点下
              curr['close'] > prev['open']):    # 但未完全吞没
            
            patterns.append(self._create_pattern(
                PatternType.DARK_CLOUD_COVER, last_idx - 1, 'bearish',
                "乌云盖顶，看跌反转", 75
            ))
        
        # 5. 看涨孕线 (Bullish Harami)
        elif (prev['close'] < prev['open'] and  # 前一根是大阴线
              curr['close'] > curr['open'] and  # 当前是小阳线
              curr['open'] > prev['close'] and  # 包含在前一根内
              curr['close'] < prev['open'] and
              curr_body < prev_body * 0.5):     # 实体小很多
            
            patterns.append(self._create_pattern(
                PatternType.BULLISH_HARAMI, last_idx - 1, 'bullish',
                "看涨孕线，可能反转", 65
            ))
        
        # 6. 看跌孕线 (Bearish Harami)
        elif (prev['close'] > prev['open'] and  # 前一根是大阳线
              curr['close'] < curr['open'] and  # 当前是小阴线
              curr['open'] < prev['close'] and  # 包含在前一根内
              curr['close'] > prev['open'] and
              curr_body < prev_body * 0.5):     # 实体小很多
            
            patterns.append(self._create_pattern(
                PatternType.BEARISH_HARAMI, last_idx - 1, 'bearish',
                "看跌孕线，可能反转", 65
            ))
        
        # 7. 镊子底 (Tweezer Bottom)
        elif (abs(prev['low'] - curr['low']) / prev['low'] < 0.002 and  # 低点相同
              prev['close'] < prev['open'] and  # 前一根阴线
              curr['close'] > curr['open'] and  # 当前阳线
              self._is_downtrend(df, last_idx)):
            
            patterns.append(self._create_pattern(
                PatternType.TWEEZER_BOTTOM, last_idx - 1, 'bullish',
                "镊子底，底部反转", 70
            ))
        
        # 8. 镊子顶 (Tweezer Top)
        elif (abs(prev['high'] - curr['high']) / prev['high'] < 0.002 and  # 高点相同
              prev['close'] > prev['open'] and  # 前一根阳线
              curr['close'] < curr['open'] and  # 当前阴线
              self._is_uptrend(df, last_idx)):
            
            patterns.append(self._create_pattern(
                PatternType.TWEEZER_TOP, last_idx - 1, 'bearish',
                "镊子顶，顶部反转", 70
            ))
        
        return patterns
    
    def _recognize_three_candle_patterns(self, df: pd.DataFrame) -> List[Dict]:
        """识别三K线形态"""
        patterns = []
        last_idx = len(df) - 1
        
        if last_idx < 2:
            return patterns
        
        first = df.iloc[last_idx - 2]
        second = df.iloc[last_idx - 1]
        third = df.iloc[last_idx]
        
        # 1. 早晨之星 (Morning Star)
        if (first['close'] < first['open'] and  # 第一根大阴线
            abs(second['close'] - second['open']) < abs(first['close'] - first['open']) * 0.3 and  # 第二根小实体
            third['close'] > third['open'] and  # 第三根大阳线
            third['close'] > (first['open'] + first['close']) / 2 and  # 收在第一根中点上
            second['high'] < first['close'] and  # 第二根有跳空
            third['open'] > second['close']):
            
            patterns.append(self._create_pattern(
                PatternType.MORNING_STAR, last_idx - 2, 'bullish',
                "早晨之星，强烈底部反转", 90
            ))
        
        # 2. 黄昏之星 (Evening Star)
        elif (first['close'] > first['open'] and  # 第一根大阳线
              abs(second['close'] - second['open']) < abs(first['close'] - first['open']) * 0.3 and  # 第二根小实体
              third['close'] < third['open'] and  # 第三根大阴线
              third['close'] < (first['open'] + first['close']) / 2 and  # 收在第一根中点下
              second['low'] > first['close'] and  # 第二根有跳空
              third['open'] < second['close']):
            
            patterns.append(self._create_pattern(
                PatternType.EVENING_STAR, last_idx - 2, 'bearish',
                "黄昏之星，强烈顶部反转", 90
            ))
        
        # 3. 红三兵 (Three White Soldiers)
        elif (first['close'] > first['open'] and
              second['close'] > second['open'] and
              third['close'] > third['open'] and
              second['close'] > first['close'] and
              third['close'] > second['close'] and
              second['open'] > first['open'] and second['open'] < first['close'] and
              third['open'] > second['open'] and third['open'] < second['close']):
            
            patterns.append(self._create_pattern(
                PatternType.THREE_WHITE_SOLDIERS, last_idx - 2, 'bullish',
                "红三兵，强势上涨", 85
            ))
        
        # 4. 三只乌鸦 (Three Black Crows)
        elif (first['close'] < first['open'] and
              second['close'] < second['open'] and
              third['close'] < third['open'] and
              second['close'] < first['close'] and
              third['close'] < second['close'] and
              second['open'] < first['open'] and second['open'] > first['close'] and
              third['open'] < second['open'] and third['open'] > second['close']):
            
            patterns.append(self._create_pattern(
                PatternType.THREE_BLACK_CROWS, last_idx - 2, 'bearish',
                "三只乌鸦，强势下跌", 85
            ))
        
        return patterns
    
    def _recognize_multi_candle_patterns(self, df: pd.DataFrame) -> List[Dict]:
        """识别多K线形态"""
        patterns = []
        last_idx = len(df) - 1
        
        if last_idx < 4:
            return patterns
        
        # 1. 上升三法 (Rising Three Methods)
        if last_idx >= 4:
            first = df.iloc[last_idx - 4]
            last = df.iloc[last_idx]
            middle = df.iloc[last_idx - 3:last_idx]
            
            if (first['close'] > first['open'] and  # 第一根大阳线
                last['close'] > last['open'] and    # 最后一根大阳线
                last['close'] > first['close'] and  # 创新高
                all(middle['close'] < middle['open']) and  # 中间都是小阴线
                all(middle['high'] < first['high']) and    # 未超过第一根高点
                all(middle['low'] > first['low'])):        # 未跌破第一根低点
                
                patterns.append(self._create_pattern(
                    PatternType.RISING_THREE_METHODS, last_idx - 4, 'bullish',
                    "上升三法，持续上涨", 75
                ))
        
        # 2. 下降三法 (Falling Three Methods)
        if last_idx >= 4:
            first = df.iloc[last_idx - 4]
            last = df.iloc[last_idx]
            middle = df.iloc[last_idx - 3:last_idx]
            
            if (first['close'] < first['open'] and  # 第一根大阴线
                last['close'] < last['open'] and    # 最后一根大阴线
                last['close'] < first['close'] and  # 创新低
                all(middle['close'] > middle['open']) and  # 中间都是小阳线
                all(middle['high'] < first['high']) and    # 未超过第一根高点
                all(middle['low'] > first['low'])):        # 未跌破第一根低点
                
                patterns.append(self._create_pattern(
                    PatternType.FALLING_THREE_METHODS, last_idx - 4, 'bearish',
                    "下降三法，持续下跌", 75
                ))
        
        return patterns
    
    def _create_pattern(self, pattern_type: PatternType, index: int, 
                       signal: str, description: str, strength: int) -> Dict:
        """创建形态字典"""
        return {
            'type': pattern_type.value,
            'pattern_enum': pattern_type,
            'index': index,
            'signal': signal,  # bullish, bearish, neutral
            'description': description,
            'strength': strength,  # 0-100
            'timestamp': None  # 由调用者填充
        }
    
    def _is_uptrend(self, df: pd.DataFrame, current_idx: int, lookback: int = 5) -> bool:
        """判断是否处于上升趋势"""
        if current_idx < lookback:
            return False
        
        recent = df.iloc[current_idx - lookback:current_idx + 1]
        closes = recent['close'].values
        
        # 简单线性回归判断趋势
        x = np.arange(len(closes))
        slope = np.polyfit(x, closes, 1)[0]
        
        return slope > 0
    
    def _is_downtrend(self, df: pd.DataFrame, current_idx: int, lookback: int = 5) -> bool:
        """判断是否处于下降趋势"""
        if current_idx < lookback:
            return False
        
        recent = df.iloc[current_idx - lookback:current_idx + 1]
        closes = recent['close'].values
        
        # 简单线性回归判断趋势
        x = np.arange(len(closes))
        slope = np.polyfit(x, closes, 1)[0]
        
        return slope < 0
    
    def get_pattern_summary(self, patterns: List[Dict]) -> Dict:
        """获取形态统计摘要"""
        if not patterns:
            return {
                'total': 0,
                'bullish': 0,
                'bearish': 0,
                'neutral': 0,
                'strongest_signal': None,
                'average_strength': 0
            }
        
        bullish = [p for p in patterns if p['signal'] == 'bullish']
        bearish = [p for p in patterns if p['signal'] == 'bearish']
        neutral = [p for p in patterns if p['signal'] == 'neutral']
        
        # 找最强信号
        strongest = max(patterns, key=lambda x: x['strength'])
        
        return {
            'total': len(patterns),
            'bullish': len(bullish),
            'bearish': len(bearish),
            'neutral': len(neutral),
            'strongest_signal': strongest,
            'average_strength': np.mean([p['strength'] for p in patterns]),
            'patterns_list': [p['type'] for p in patterns]
        }

