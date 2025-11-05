"""
K线形态识别模块
识别各种经典的K线形态，如锤子线、吞没形态、十字星等
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional
import logging
from dataclasses import dataclass
from enum import Enum


class PatternType(Enum):
    """形态类型"""
    # 看涨形态
    HAMMER = "锤子线"
    INVERTED_HAMMER = "倒锤子线"
    BULLISH_ENGULFING = "看涨吞没"
    PIERCING_LINE = "刺透形态"
    MORNING_STAR = "早晨之星"
    THREE_WHITE_SOLDIERS = "三白兵"
    BULLISH_HARAMI = "看涨孕线"
    
    # 看跌形态
    SHOOTING_STAR = "射击之星"
    HANGING_MAN = "上吊线"
    BEARISH_ENGULFING = "看跌吞没"
    DARK_CLOUD_COVER = "乌云盖顶"
    EVENING_STAR = "黄昏之星"
    THREE_BLACK_CROWS = "三黑鸦"
    BEARISH_HARAMI = "看跌孕线"
    
    # 中性形态
    DOJI = "十字星"
    SPINNING_TOP = "纺锤线"
    MARUBOZU = "光头光脚"
    
    # 持续形态
    THREE_INSIDE_UP = "三内升"
    THREE_INSIDE_DOWN = "三内降"
    RISING_THREE_METHODS = "上升三法"
    FALLING_THREE_METHODS = "下降三法"


class PatternSignal(Enum):
    """形态信号"""
    BULLISH = "看涨"
    BEARISH = "看跌"
    NEUTRAL = "中性"


@dataclass
class Pattern:
    """形态数据类"""
    type: PatternType
    signal: PatternSignal
    confidence: float  # 置信度 0-1
    index: int  # 在数据中的位置
    price: float  # 形态出现时的价格
    description: str  # 形态描述
    recommendation: str  # 操作建议


class CandlestickPatternRecognizer:
    """K线形态识别器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.patterns_found = []
    
    def recognize_patterns(self, data: pd.DataFrame) -> List[Pattern]:
        """
        识别所有K线形态
        
        Args:
            data: K线数据，包含 open, high, low, close, volume
            
        Returns:
            识别到的形态列表
        """
        self.patterns_found = []
        
        if len(data) < 3:
            return []
        
        # 单K线形态
        self._detect_single_candle_patterns(data)
        
        # 双K线形态
        self._detect_two_candle_patterns(data)
        
        # 三K线形态
        self._detect_three_candle_patterns(data)
        
        # 多K线形态（趋势形态）
        self._detect_multi_candle_patterns(data)
        
        # 按置信度排序
        self.patterns_found.sort(key=lambda x: x.confidence, reverse=True)
        
        return self.patterns_found
    
    def _detect_single_candle_patterns(self, data: pd.DataFrame):
        """识别单K线形态"""
        for i in range(len(data)):
            o = data['open'].iloc[i]
            h = data['high'].iloc[i]
            l = data['low'].iloc[i]
            c = data['close'].iloc[i]
            
            body = abs(c - o)
            upper_shadow = h - max(o, c)
            lower_shadow = min(o, c) - l
            total_range = h - l
            
            if total_range == 0:
                continue
            
            body_ratio = body / total_range if total_range > 0 else 0
            upper_ratio = upper_shadow / total_range if total_range > 0 else 0
            lower_ratio = lower_shadow / total_range if total_range > 0 else 0
            
            # 十字星 (Doji)
            if body_ratio < 0.1:
                self.patterns_found.append(Pattern(
                    type=PatternType.DOJI,
                    signal=PatternSignal.NEUTRAL,
                    confidence=0.8,
                    index=i,
                    price=c,
                    description="十字星表示市场犹豫不决，买卖力量平衡",
                    recommendation="观望，等待趋势明确"
                ))
            
            # 锤子线 (Hammer) - 下影线长，上影线短或无，实体小，出现在下跌趋势
            if (lower_ratio > 0.6 and upper_ratio < 0.1 and body_ratio < 0.3 and 
                i > 0 and data['close'].iloc[i-1] < data['open'].iloc[i-1]):
                self.patterns_found.append(Pattern(
                    type=PatternType.HAMMER,
                    signal=PatternSignal.BULLISH,
                    confidence=0.75,
                    index=i,
                    price=c,
                    description="锤子线表示下跌动能减弱，可能反转上涨",
                    recommendation="考虑做多，止损设在锤子线最低点下方"
                ))
            
            # 倒锤子线 (Inverted Hammer)
            if (upper_ratio > 0.6 and lower_ratio < 0.1 and body_ratio < 0.3 and
                i > 0 and data['close'].iloc[i-1] < data['open'].iloc[i-1]):
                self.patterns_found.append(Pattern(
                    type=PatternType.INVERTED_HAMMER,
                    signal=PatternSignal.BULLISH,
                    confidence=0.7,
                    index=i,
                    price=c,
                    description="倒锤子线表示买盘尝试推高，可能反转",
                    recommendation="等待确认后做多"
                ))
            
            # 射击之星 (Shooting Star) - 上影线长，下影线短或无，出现在上涨趋势
            if (upper_ratio > 0.6 and lower_ratio < 0.1 and body_ratio < 0.3 and
                i > 0 and data['close'].iloc[i-1] > data['open'].iloc[i-1]):
                self.patterns_found.append(Pattern(
                    type=PatternType.SHOOTING_STAR,
                    signal=PatternSignal.BEARISH,
                    confidence=0.75,
                    index=i,
                    price=c,
                    description="射击之星表示上涨遇阻，可能反转下跌",
                    recommendation="考虑做空或止盈，止损设在射击之星最高点上方"
                ))
            
            # 上吊线 (Hanging Man)
            if (lower_ratio > 0.6 and upper_ratio < 0.1 and body_ratio < 0.3 and
                i > 0 and data['close'].iloc[i-1] > data['open'].iloc[i-1]):
                self.patterns_found.append(Pattern(
                    type=PatternType.HANGING_MAN,
                    signal=PatternSignal.BEARISH,
                    confidence=0.7,
                    index=i,
                    price=c,
                    description="上吊线表示上涨动能减弱，可能反转下跌",
                    recommendation="警惕回调，考虑减仓"
                ))
            
            # 光头光脚 (Marubozu) - 几乎没有影线
            if upper_ratio < 0.05 and lower_ratio < 0.05 and body_ratio > 0.9:
                signal = PatternSignal.BULLISH if c > o else PatternSignal.BEARISH
                self.patterns_found.append(Pattern(
                    type=PatternType.MARUBOZU,
                    signal=signal,
                    confidence=0.8,
                    index=i,
                    price=c,
                    description=f"光头光脚{'阳线' if c > o else '阴线'}表示单边趋势强劲",
                    recommendation=f"{'做多' if c > o else '做空'}，趋势强劲"
                ))
            
            # 纺锤线 (Spinning Top) - 上下影线都长，实体小
            if (upper_ratio > 0.3 and lower_ratio > 0.3 and body_ratio < 0.3):
                self.patterns_found.append(Pattern(
                    type=PatternType.SPINNING_TOP,
                    signal=PatternSignal.NEUTRAL,
                    confidence=0.7,
                    index=i,
                    price=c,
                    description="纺锤线表示多空争夺激烈，方向不明",
                    recommendation="观望，等待方向明确"
                ))
    
    def _detect_two_candle_patterns(self, data: pd.DataFrame):
        """识别双K线形态"""
        for i in range(1, len(data)):
            # 前一根K线
            o1 = data['open'].iloc[i-1]
            h1 = data['high'].iloc[i-1]
            l1 = data['low'].iloc[i-1]
            c1 = data['close'].iloc[i-1]
            
            # 当前K线
            o2 = data['open'].iloc[i]
            h2 = data['high'].iloc[i]
            l2 = data['low'].iloc[i]
            c2 = data['close'].iloc[i]
            
            body1 = abs(c1 - o1)
            body2 = abs(c2 - o2)
            
            # 看涨吞没 (Bullish Engulfing)
            if (c1 < o1 and c2 > o2 and  # 前阴后阳
                o2 < c1 and c2 > o1 and  # 阳线实体完全吞没阴线
                body2 > body1 * 1.5):     # 阳线明显更大
                self.patterns_found.append(Pattern(
                    type=PatternType.BULLISH_ENGULFING,
                    signal=PatternSignal.BULLISH,
                    confidence=0.85,
                    index=i,
                    price=c2,
                    description="看涨吞没表示买盘强劲，趋势可能反转上涨",
                    recommendation="做多信号，建议入场，止损设在前低下方"
                ))
            
            # 看跌吞没 (Bearish Engulfing)
            if (c1 > o1 and c2 < o2 and  # 前阳后阴
                o2 > c1 and c2 < o1 and  # 阴线实体完全吞没阳线
                body2 > body1 * 1.5):     # 阴线明显更大
                self.patterns_found.append(Pattern(
                    type=PatternType.BEARISH_ENGULFING,
                    signal=PatternSignal.BEARISH,
                    confidence=0.85,
                    index=i,
                    price=c2,
                    description="看跌吞没表示卖盘强劲，趋势可能反转下跌",
                    recommendation="做空信号，建议做空或止盈，止损设在前高上方"
                ))
            
            # 刺透形态 (Piercing Line)
            if (c1 < o1 and c2 > o2 and  # 前阴后阳
                o2 < l1 and              # 向下跳空
                c2 > (o1 + c1) / 2 and   # 收盘价超过前一根阴线实体中点
                c2 < o1):                 # 但未完全吞没
                self.patterns_found.append(Pattern(
                    type=PatternType.PIERCING_LINE,
                    signal=PatternSignal.BULLISH,
                    confidence=0.75,
                    index=i,
                    price=c2,
                    description="刺透形态表示下跌势头减弱，可能反转",
                    recommendation="做多信号，建议入场"
                ))
            
            # 乌云盖顶 (Dark Cloud Cover)
            if (c1 > o1 and c2 < o2 and  # 前阳后阴
                o2 > h1 and              # 向上跳空
                c2 < (o1 + c1) / 2 and   # 收盘价低于前一根阳线实体中点
                c2 > c1):                 # 但未完全吞没
                self.patterns_found.append(Pattern(
                    type=PatternType.DARK_CLOUD_COVER,
                    signal=PatternSignal.BEARISH,
                    confidence=0.75,
                    index=i,
                    price=c2,
                    description="乌云盖顶表示上涨势头减弱，可能反转",
                    recommendation="做空信号或止盈，建议减仓"
                ))
            
            # 看涨孕线 (Bullish Harami)
            if (c1 < o1 and c2 > o2 and  # 前阴后阳
                o2 > c1 and c2 < o1 and  # 阳线完全在阴线实体内
                body2 < body1 * 0.6):     # 阳线明显较小
                self.patterns_found.append(Pattern(
                    type=PatternType.BULLISH_HARAMI,
                    signal=PatternSignal.BULLISH,
                    confidence=0.7,
                    index=i,
                    price=c2,
                    description="看涨孕线表示下跌动能减弱，可能筑底",
                    recommendation="关注反转信号，等待确认"
                ))
            
            # 看跌孕线 (Bearish Harami)
            if (c1 > o1 and c2 < o2 and  # 前阳后阴
                o2 < c1 and c2 > o1 and  # 阴线完全在阳线实体内
                body2 < body1 * 0.6):     # 阴线明显较小
                self.patterns_found.append(Pattern(
                    type=PatternType.BEARISH_HARAMI,
                    signal=PatternSignal.BEARISH,
                    confidence=0.7,
                    index=i,
                    price=c2,
                    description="看跌孕线表示上涨动能减弱，可能见顶",
                    recommendation="警惕回调，考虑减仓"
                ))
    
    def _detect_three_candle_patterns(self, data: pd.DataFrame):
        """识别三K线形态"""
        for i in range(2, len(data)):
            # 三根K线
            o1, h1, l1, c1 = data[['open', 'high', 'low', 'close']].iloc[i-2]
            o2, h2, l2, c2 = data[['open', 'high', 'low', 'close']].iloc[i-1]
            o3, h3, l3, c3 = data[['open', 'high', 'low', 'close']].iloc[i]
            
            body1 = abs(c1 - o1)
            body2 = abs(c2 - o2)
            body3 = abs(c3 - o3)
            
            # 早晨之星 (Morning Star)
            if (c1 < o1 and  # 第一根是阴线
                body2 < body1 * 0.3 and  # 第二根实体很小（星线）
                c3 > o3 and  # 第三根是阳线
                c3 > (o1 + c1) / 2):  # 第三根收盘价超过第一根实体中点
                self.patterns_found.append(Pattern(
                    type=PatternType.MORNING_STAR,
                    signal=PatternSignal.BULLISH,
                    confidence=0.9,
                    index=i,
                    price=c3,
                    description="早晨之星是强烈的反转信号，表示下跌趋势结束",
                    recommendation="强烈做多信号，建议积极入场"
                ))
            
            # 黄昏之星 (Evening Star)
            if (c1 > o1 and  # 第一根是阳线
                body2 < body1 * 0.3 and  # 第二根实体很小（星线）
                c3 < o3 and  # 第三根是阴线
                c3 < (o1 + c1) / 2):  # 第三根收盘价低于第一根实体中点
                self.patterns_found.append(Pattern(
                    type=PatternType.EVENING_STAR,
                    signal=PatternSignal.BEARISH,
                    confidence=0.9,
                    index=i,
                    price=c3,
                    description="黄昏之星是强烈的反转信号，表示上涨趋势结束",
                    recommendation="强烈做空信号，建议减仓或做空"
                ))
            
            # 三白兵 (Three White Soldiers)
            if (c1 > o1 and c2 > o2 and c3 > o3 and  # 三根阳线
                c1 < c2 < c3 and  # 收盘价递增
                body1 > 0 and body2 > body1 * 0.7 and body3 > body1 * 0.7):  # 实体相似
                self.patterns_found.append(Pattern(
                    type=PatternType.THREE_WHITE_SOLDIERS,
                    signal=PatternSignal.BULLISH,
                    confidence=0.85,
                    index=i,
                    price=c3,
                    description="三白兵表示上涨趋势强劲，买盘持续增强",
                    recommendation="做多信号，趋势延续"
                ))
            
            # 三黑鸦 (Three Black Crows)
            if (c1 < o1 and c2 < o2 and c3 < o3 and  # 三根阴线
                c1 > c2 > c3 and  # 收盘价递减
                body1 > 0 and body2 > body1 * 0.7 and body3 > body1 * 0.7):  # 实体相似
                self.patterns_found.append(Pattern(
                    type=PatternType.THREE_BLACK_CROWS,
                    signal=PatternSignal.BEARISH,
                    confidence=0.85,
                    index=i,
                    price=c3,
                    description="三黑鸦表示下跌趋势强劲，卖盘持续增强",
                    recommendation="做空信号或止盈，趋势延续"
                ))
            
            # 三内升 (Three Inside Up)
            if (c1 < o1 and  # 第一根是阴线
                c2 > o2 and o2 > c1 and c2 < o1 and  # 第二根是看涨孕线
                c3 > o3 and c3 > o1):  # 第三根阳线突破第一根高点
                self.patterns_found.append(Pattern(
                    type=PatternType.THREE_INSIDE_UP,
                    signal=PatternSignal.BULLISH,
                    confidence=0.8,
                    index=i,
                    price=c3,
                    description="三内升表示反转确认，上涨趋势开始",
                    recommendation="做多信号，建议入场"
                ))
            
            # 三内降 (Three Inside Down)
            if (c1 > o1 and  # 第一根是阳线
                c2 < o2 and o2 < c1 and c2 > o1 and  # 第二根是看跌孕线
                c3 < o3 and c3 < o1):  # 第三根阴线跌破第一根低点
                self.patterns_found.append(Pattern(
                    type=PatternType.THREE_INSIDE_DOWN,
                    signal=PatternSignal.BEARISH,
                    confidence=0.8,
                    index=i,
                    price=c3,
                    description="三内降表示反转确认，下跌趋势开始",
                    recommendation="做空信号或止盈"
                ))
    
    def _detect_multi_candle_patterns(self, data: pd.DataFrame):
        """识别多K线形态（趋势持续形态）"""
        if len(data) < 5:
            return
        
        for i in range(4, len(data)):
            # 获取最近5根K线
            candles = data.iloc[i-4:i+1]
            opens = candles['open'].values
            closes = candles['close'].values
            highs = candles['high'].values
            lows = candles['low'].values
            
            # 上升三法 (Rising Three Methods)
            if (closes[0] > opens[0] and  # 第一根是长阳线
                closes[4] > opens[4] and  # 第五根是长阳线
                closes[4] > closes[0] and  # 第五根收盘价更高
                all(closes[j] < closes[j-1] for j in range(2, 4)) and  # 中间三根回调
                all(closes[j] > closes[0] * 0.9 for j in range(1, 4)) and  # 回调幅度有限
                abs(closes[4] - opens[4]) > abs(closes[0] - opens[0]) * 0.8):
                self.patterns_found.append(Pattern(
                    type=PatternType.RISING_THREE_METHODS,
                    signal=PatternSignal.BULLISH,
                    confidence=0.75,
                    index=i,
                    price=closes[4],
                    description="上升三法表示上涨趋势中的健康回调，趋势将继续",
                    recommendation="做多或持有，上涨趋势延续"
                ))
            
            # 下降三法 (Falling Three Methods)
            if (closes[0] < opens[0] and  # 第一根是长阴线
                closes[4] < opens[4] and  # 第五根是长阴线
                closes[4] < closes[0] and  # 第五根收盘价更低
                all(closes[j] > closes[j-1] for j in range(2, 4)) and  # 中间三根反弹
                all(closes[j] < closes[0] * 1.1 for j in range(1, 4)) and  # 反弹幅度有限
                abs(closes[4] - opens[4]) > abs(closes[0] - opens[0]) * 0.8):
                self.patterns_found.append(Pattern(
                    type=PatternType.FALLING_THREE_METHODS,
                    signal=PatternSignal.BEARISH,
                    confidence=0.75,
                    index=i,
                    price=closes[4],
                    description="下降三法表示下跌趋势中的技术反弹，趋势将继续",
                    recommendation="做空或止盈，下跌趋势延续"
                ))
    
    def get_recent_patterns(self, data: pd.DataFrame, n: int = 5) -> List[Pattern]:
        """
        获取最近的N个形态
        
        Args:
            data: K线数据
            n: 返回最近N个形态
            
        Returns:
            最近的形态列表
        """
        all_patterns = self.recognize_patterns(data)
        
        # 只返回最近的形态
        recent_patterns = [p for p in all_patterns if p.index >= len(data) - 10]
        
        # 按时间排序，最近的在前
        recent_patterns.sort(key=lambda x: x.index, reverse=True)
        
        return recent_patterns[:n]
    
    def get_pattern_summary(self, patterns: List[Pattern]) -> Dict:
        """
        获取形态统计摘要
        
        Args:
            patterns: 形态列表
            
        Returns:
            统计摘要
        """
        if not patterns:
            return {
                'total': 0,
                'bullish': 0,
                'bearish': 0,
                'neutral': 0,
                'avg_confidence': 0,
                'strongest_signal': None
            }
        
        bullish = [p for p in patterns if p.signal == PatternSignal.BULLISH]
        bearish = [p for p in patterns if p.signal == PatternSignal.BEARISH]
        neutral = [p for p in patterns if p.signal == PatternSignal.NEUTRAL]
        
        avg_confidence = np.mean([p.confidence for p in patterns])
        
        # 找到信号最强的形态
        strongest = max(patterns, key=lambda x: x.confidence)
        
        return {
            'total': len(patterns),
            'bullish': len(bullish),
            'bearish': len(bearish),
            'neutral': len(neutral),
            'avg_confidence': avg_confidence,
            'strongest_signal': {
                'type': strongest.type.value,
                'signal': strongest.signal.value,
                'confidence': strongest.confidence,
                'price': strongest.price,
                'recommendation': strongest.recommendation
            }
        }


def analyze_patterns_for_trading(data: pd.DataFrame) -> Dict:
    """
    分析K线形态并给出交易建议
    
    Args:
        data: K线数据
        
    Returns:
        交易建议
    """
    recognizer = CandlestickPatternRecognizer()
    patterns = recognizer.get_recent_patterns(data, n=5)
    summary = recognizer.get_pattern_summary(patterns)
    
    # 综合判断
    bullish_score = summary['bullish']
    bearish_score = summary['bearish']
    
    if bullish_score > bearish_score + 1:
        overall_signal = "看涨"
        recommendation = "建议做多或持有"
    elif bearish_score > bullish_score + 1:
        overall_signal = "看跌"
        recommendation = "建议做空或止盈"
    else:
        overall_signal = "中性"
        recommendation = "观望，等待更明确信号"
    
    return {
        'patterns': patterns,
        'summary': summary,
        'overall_signal': overall_signal,
        'recommendation': recommendation
    }

