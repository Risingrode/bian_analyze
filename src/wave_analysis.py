"""
波浪理论和斐波那契分析模块
实现艾略特波浪理论分析和斐波那契回调/扩展位计算
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional
import logging
from dataclasses import dataclass
from scipy.signal import argrelextrema
from enum import Enum


class WaveType(Enum):
    """波浪类型"""
    IMPULSE = "推动浪"  # 5浪推动
    CORRECTIVE = "调整浪"  # 3浪调整
    UNKNOWN = "未知"


class WaveLabel(Enum):
    """波浪标签"""
    # 推动浪
    WAVE_1 = "第1浪"
    WAVE_2 = "第2浪"
    WAVE_3 = "第3浪"
    WAVE_4 = "第4浪"
    WAVE_5 = "第5浪"
    
    # 调整浪
    WAVE_A = "A浪"
    WAVE_B = "B浪"
    WAVE_C = "C浪"


@dataclass
class Wave:
    """波浪数据类"""
    label: WaveLabel
    wave_type: WaveType
    start_index: int
    end_index: int
    start_price: float
    end_price: float
    magnitude: float  # 幅度
    duration: int  # 持续周期数
    
    @property
    def is_bullish(self) -> bool:
        """是否看涨"""
        return self.end_price > self.start_price
    
    @property
    def change_percent(self) -> float:
        """变化百分比"""
        return ((self.end_price - self.start_price) / self.start_price) * 100


@dataclass
class FibonacciLevel:
    """斐波那契水平"""
    ratio: float
    price: float
    level_type: str  # 'retracement' or 'extension'
    description: str


class ElliottWaveAnalyzer:
    """艾略特波浪理论分析器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.peaks = []
        self.troughs = []
        self.waves = []
    
    def identify_waves(self, data: pd.DataFrame, order: int = 5) -> List[Wave]:
        """
        识别波浪结构
        
        Args:
            data: K线数据
            order: 用于识别极值点的窗口大小
            
        Returns:
            波浪列表
        """
        if len(data) < order * 2:
            self.logger.warning("数据不足，无法识别波浪")
            return []
        
        # 识别波峰和波谷
        self.peaks = self._find_peaks(data, order)
        self.troughs = self._find_troughs(data, order)
        
        # 合并并排序关键点
        key_points = self._merge_key_points(data)
        
        if len(key_points) < 5:
            self.logger.warning("关键点不足，无法识别完整波浪")
            return []
        
        # 识别推动浪和调整浪
        self.waves = self._identify_wave_structure(data, key_points)
        
        return self.waves
    
    def _find_peaks(self, data: pd.DataFrame, order: int) -> List[int]:
        """查找波峰"""
        high = data['high'].values
        peak_indices = argrelextrema(high, np.greater, order=order)[0]
        return peak_indices.tolist()
    
    def _find_troughs(self, data: pd.DataFrame, order: int) -> List[int]:
        """查找波谷"""
        low = data['low'].values
        trough_indices = argrelextrema(low, np.less, order=order)[0]
        return trough_indices.tolist()
    
    def _merge_key_points(self, data: pd.DataFrame) -> List[Tuple[int, float, str]]:
        """
        合并波峰和波谷，按时间排序
        
        Returns:
            [(index, price, type), ...]  type: 'peak' or 'trough'
        """
        key_points = []
        
        for idx in self.peaks:
            key_points.append((idx, data['high'].iloc[idx], 'peak'))
        
        for idx in self.troughs:
            key_points.append((idx, data['low'].iloc[idx], 'trough'))
        
        # 按索引排序
        key_points.sort(key=lambda x: x[0])
        
        return key_points
    
    def _identify_wave_structure(self, data: pd.DataFrame, 
                                 key_points: List[Tuple[int, float, str]]) -> List[Wave]:
        """识别波浪结构"""
        waves = []
        
        # 尝试识别5浪推动结构
        if len(key_points) >= 5:
            # 简化版：找到5个交替的波峰和波谷
            impulse_waves = self._find_impulse_waves(key_points)
            if impulse_waves:
                waves.extend(impulse_waves)
        
        # 尝试识别3浪调整结构
        if len(key_points) >= 3:
            corrective_waves = self._find_corrective_waves(key_points)
            if corrective_waves:
                waves.extend(corrective_waves)
        
        return waves
    
    def _find_impulse_waves(self, key_points: List[Tuple[int, float, str]]) -> List[Wave]:
        """
        查找推动浪（5浪结构）
        
        推动浪规则：
        - 1、3、5浪方向相同（上涨或下跌）
        - 2、4浪是回调
        - 第3浪通常最长
        - 第4浪不能跌破第1浪高点
        """
        waves = []
        
        # 需要至少6个点（5浪 = 6个转折点）
        if len(key_points) < 6:
            return waves
        
        # 检查最近的6个点
        recent_points = key_points[-6:]
        
        # 判断是上涨推动还是下跌推动
        start_price = recent_points[0][1]
        end_price = recent_points[-1][1]
        is_bullish = end_price > start_price
        
        # 验证波浪规则
        if self._validate_impulse_pattern(recent_points, is_bullish):
            # 创建5个波浪
            wave_labels = [WaveLabel.WAVE_1, WaveLabel.WAVE_2, WaveLabel.WAVE_3, 
                          WaveLabel.WAVE_4, WaveLabel.WAVE_5]
            
            for i in range(5):
                start_idx = recent_points[i][0]
                end_idx = recent_points[i + 1][0]
                start_price = recent_points[i][1]
                end_price = recent_points[i + 1][1]
                
                wave = Wave(
                    label=wave_labels[i],
                    wave_type=WaveType.IMPULSE,
                    start_index=start_idx,
                    end_index=end_idx,
                    start_price=start_price,
                    end_price=end_price,
                    magnitude=abs(end_price - start_price),
                    duration=end_idx - start_idx
                )
                waves.append(wave)
        
        return waves
    
    def _validate_impulse_pattern(self, points: List[Tuple[int, float, str]], 
                                  is_bullish: bool) -> bool:
        """
        验证是否符合推动浪规则
        
        Args:
            points: 6个关键点
            is_bullish: 是否看涨
            
        Returns:
            是否有效
        """
        if len(points) != 6:
            return False
        
        prices = [p[1] for p in points]
        
        if is_bullish:
            # 上涨推动浪规则
            # 1、3、5浪上涨，2、4浪回调
            if not (prices[1] > prices[0] and  # 第1浪上涨
                   prices[2] < prices[1] and  # 第2浪回调
                   prices[3] > prices[2] and  # 第3浪上涨
                   prices[4] < prices[3] and  # 第4浪回调
                   prices[5] > prices[4]):    # 第5浪上涨
                return False
            
            # 第3浪通常最长
            wave1 = prices[1] - prices[0]
            wave3 = prices[3] - prices[2]
            wave5 = prices[5] - prices[4]
            
            # 第3浪不能是最短的
            if wave3 < wave1 and wave3 < wave5:
                return False
            
            # 第4浪不能跌破第1浪高点
            if prices[4] < prices[1]:
                return False
            
        else:
            # 下跌推动浪规则
            if not (prices[1] < prices[0] and  # 第1浪下跌
                   prices[2] > prices[1] and  # 第2浪反弹
                   prices[3] < prices[2] and  # 第3浪下跌
                   prices[4] > prices[3] and  # 第4浪反弹
                   prices[5] < prices[4]):    # 第5浪下跌
                return False
            
            wave1 = prices[0] - prices[1]
            wave3 = prices[2] - prices[3]
            wave5 = prices[4] - prices[5]
            
            if wave3 < wave1 and wave3 < wave5:
                return False
            
            if prices[4] > prices[1]:
                return False
        
        return True
    
    def _find_corrective_waves(self, key_points: List[Tuple[int, float, str]]) -> List[Wave]:
        """
        查找调整浪（ABC三浪结构）
        
        调整浪规则：
        - A浪和C浪方向相同
        - B浪是反弹/回调
        """
        waves = []
        
        # 需要至少4个点（3浪 = 4个转折点）
        if len(key_points) < 4:
            return waves
        
        # 检查最近的4个点
        recent_points = key_points[-4:]
        
        # 验证ABC结构
        prices = [p[1] for p in recent_points]
        
        # A浪和C浪方向相同
        a_wave_direction = prices[1] - prices[0]
        c_wave_direction = prices[3] - prices[2]
        
        if (a_wave_direction * c_wave_direction) > 0:  # 同号表示方向相同
            wave_labels = [WaveLabel.WAVE_A, WaveLabel.WAVE_B, WaveLabel.WAVE_C]
            
            for i in range(3):
                start_idx = recent_points[i][0]
                end_idx = recent_points[i + 1][0]
                start_price = recent_points[i][1]
                end_price = recent_points[i + 1][1]
                
                wave = Wave(
                    label=wave_labels[i],
                    wave_type=WaveType.CORRECTIVE,
                    start_index=start_idx,
                    end_index=end_idx,
                    start_price=start_price,
                    end_price=end_price,
                    magnitude=abs(end_price - start_price),
                    duration=end_idx - start_idx
                )
                waves.append(wave)
        
        return waves
    
    def get_wave_forecast(self, data: pd.DataFrame, waves: List[Wave]) -> Dict:
        """
        基于波浪理论预测下一步走势
        
        Args:
            data: K线数据
            waves: 已识别的波浪
            
        Returns:
            预测信息
        """
        if not waves:
            return {
                'forecast': '数据不足，无法预测',
                'confidence': 0,
                'target_price': None
            }
        
        # 获取最后一个波浪
        last_wave = waves[-1]
        current_price = data['close'].iloc[-1]
        
        forecast = {
            'current_wave': last_wave.label.value,
            'wave_type': last_wave.wave_type.value,
            'forecast': '',
            'confidence': 0,
            'target_price': None,
            'stop_loss': None
        }
        
        # 根据当前波浪位置预测
        if last_wave.label == WaveLabel.WAVE_2:
            # 第2浪结束，预期第3浪（通常最强）
            forecast['forecast'] = '第2浪回调结束，第3浪（通常最强）即将开始'
            forecast['confidence'] = 0.75
            # 第3浪通常是第1浪的1.618倍
            wave1_magnitude = waves[0].magnitude if waves else last_wave.magnitude
            forecast['target_price'] = current_price + wave1_magnitude * 1.618
            forecast['stop_loss'] = last_wave.start_price * 0.98
            
        elif last_wave.label == WaveLabel.WAVE_4:
            # 第4浪结束，预期第5浪
            forecast['forecast'] = '第4浪回调结束，第5浪（最后推动）即将开始'
            forecast['confidence'] = 0.7
            wave1_magnitude = waves[0].magnitude if len(waves) > 0 else last_wave.magnitude
            forecast['target_price'] = current_price + wave1_magnitude * 1.0
            forecast['stop_loss'] = last_wave.start_price * 0.98
            
        elif last_wave.label == WaveLabel.WAVE_5:
            # 第5浪可能结束，预期调整浪ABC
            forecast['forecast'] = '第5浪可能完成，警惕ABC调整浪'
            forecast['confidence'] = 0.65
            forecast['target_price'] = current_price * 0.9  # 预期回调10%
            forecast['stop_loss'] = current_price * 1.02
            
        elif last_wave.label == WaveLabel.WAVE_C:
            # C浪结束，预期新的推动浪
            forecast['forecast'] = 'ABC调整浪完成，新的推动浪即将开始'
            forecast['confidence'] = 0.7
            # 新推动浪通常会创新高/新低
            forecast['target_price'] = current_price * 1.1
            forecast['stop_loss'] = last_wave.end_price * 0.97
            
        else:
            forecast['forecast'] = '当前处于波浪演化中，继续观察'
            forecast['confidence'] = 0.5
        
        return forecast


class FibonacciAnalyzer:
    """斐波那契分析器"""
    
    # 标准斐波那契比率
    RETRACEMENT_RATIOS = [0.236, 0.382, 0.5, 0.618, 0.786]
    EXTENSION_RATIOS = [1.272, 1.414, 1.618, 2.0, 2.618]
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def calculate_retracement_levels(self, high: float, low: float, 
                                     is_uptrend: bool = True) -> List[FibonacciLevel]:
        """
        计算斐波那契回调位
        
        Args:
            high: 高点价格
            low: 低点价格
            is_uptrend: 是否上涨趋势（影响计算方向）
            
        Returns:
            回调位列表
        """
        levels = []
        price_range = high - low
        
        for ratio in self.RETRACEMENT_RATIOS:
            if is_uptrend:
                # 上涨趋势：从高点回调
                price = high - (price_range * ratio)
                description = f"从高点{high:.2f}回调{ratio*100:.1f}%"
            else:
                # 下跌趋势：从低点反弹
                price = low + (price_range * ratio)
                description = f"从低点{low:.2f}反弹{ratio*100:.1f}%"
            
            levels.append(FibonacciLevel(
                ratio=ratio,
                price=price,
                level_type='retracement',
                description=description
            ))
        
        return levels
    
    def calculate_extension_levels(self, start: float, end: float,
                                   retracement: float) -> List[FibonacciLevel]:
        """
        计算斐波那契扩展位（目标位）
        
        Args:
            start: 起始价格
            end: 结束价格
            retracement: 回调价格
            
        Returns:
            扩展位列表
        """
        levels = []
        wave1_magnitude = abs(end - start)
        is_bullish = end > start
        
        for ratio in self.EXTENSION_RATIOS:
            if is_bullish:
                # 看涨：从回调位向上计算
                price = retracement + (wave1_magnitude * ratio)
                description = f"看涨目标位 {ratio:.3f}倍扩展"
            else:
                # 看跌：从回调位向下计算
                price = retracement - (wave1_magnitude * ratio)
                description = f"看跌目标位 {ratio:.3f}倍扩展"
            
            levels.append(FibonacciLevel(
                ratio=ratio,
                price=price,
                level_type='extension',
                description=description
            ))
        
        return levels
    
    def identify_key_levels(self, data: pd.DataFrame, 
                           lookback: int = 50) -> Dict:
        """
        自动识别关键高低点并计算斐波那契水平
        
        Args:
            data: K线数据
            lookback: 回看周期
            
        Returns:
            斐波那契水平
        """
        if len(data) < lookback:
            lookback = len(data)
        
        recent_data = data.tail(lookback)
        
        # 找到最高点和最低点
        high_idx = recent_data['high'].idxmax()
        low_idx = recent_data['low'].idxmin()
        
        high_price = recent_data['high'].loc[high_idx]
        low_price = recent_data['low'].loc[low_idx]
        current_price = data['close'].iloc[-1]
        
        # 判断趋势方向
        is_uptrend = high_idx > low_idx  # 高点在低点之后，说明是上涨趋势
        
        # 计算回调位
        retracement_levels = self.calculate_retracement_levels(
            high_price, low_price, is_uptrend
        )
        
        # 找到最接近当前价格的回调位（假设为回调点）
        closest_level = min(retracement_levels, 
                           key=lambda x: abs(x.price - current_price))
        
        # 计算扩展位
        if is_uptrend:
            extension_levels = self.calculate_extension_levels(
                low_price, high_price, current_price
            )
        else:
            extension_levels = self.calculate_extension_levels(
                high_price, low_price, current_price
            )
        
        # 找到支撑位和阻力位
        if is_uptrend:
            support_levels = [level for level in retracement_levels 
                            if level.price < current_price]
            resistance_levels = extension_levels
        else:
            support_levels = extension_levels
            resistance_levels = [level for level in retracement_levels 
                               if level.price > current_price]
        
        return {
            'trend': '上涨' if is_uptrend else '下跌',
            'high_point': high_price,
            'low_point': low_price,
            'current_price': current_price,
            'retracement_levels': retracement_levels,
            'extension_levels': extension_levels,
            'support_levels': support_levels[:3],  # 最接近的3个支撑
            'resistance_levels': resistance_levels[:3],  # 最接近的3个阻力
            'nearest_retracement': {
                'ratio': closest_level.ratio,
                'price': closest_level.price,
                'distance_percent': abs((current_price - closest_level.price) / current_price) * 100
            }
        }
    
    def get_trading_recommendation(self, fib_analysis: Dict) -> Dict:
        """
        基于斐波那契分析给出交易建议
        
        Args:
            fib_analysis: 斐波那契分析结果
            
        Returns:
            交易建议
        """
        current_price = fib_analysis['current_price']
        trend = fib_analysis['trend']
        nearest = fib_analysis['nearest_retracement']
        
        recommendation = {
            'action': '',
            'entry_price': current_price,
            'targets': [],
            'stop_loss': None,
            'reasoning': ''
        }
        
        if trend == '上涨':
            # 上涨趋势中
            if nearest['distance_percent'] < 2:  # 接近斐波那契支撑
                recommendation['action'] = '买入'
                recommendation['entry_price'] = nearest['price']
                recommendation['targets'] = [
                    level.price for level in fib_analysis['resistance_levels'][:3]
                ]
                # 止损设在下一个支撑位下方
                support_levels = fib_analysis['support_levels']
                if support_levels:
                    recommendation['stop_loss'] = support_levels[0].price * 0.98
                else:
                    recommendation['stop_loss'] = current_price * 0.95
                
                recommendation['reasoning'] = f'价格接近{nearest["ratio"]*100:.1f}%斐波那契回调支撑位'
            else:
                recommendation['action'] = '持有/观望'
                recommendation['reasoning'] = '等待回调至斐波那契支撑位'
        
        else:
            # 下跌趋势中
            if nearest['distance_percent'] < 2:  # 接近斐波那契阻力
                recommendation['action'] = '卖出/做空'
                recommendation['entry_price'] = nearest['price']
                recommendation['targets'] = [
                    level.price for level in fib_analysis['support_levels'][:3]
                ]
                resistance_levels = fib_analysis['resistance_levels']
                if resistance_levels:
                    recommendation['stop_loss'] = resistance_levels[0].price * 1.02
                else:
                    recommendation['stop_loss'] = current_price * 1.05
                
                recommendation['reasoning'] = f'价格接近{nearest["ratio"]*100:.1f}%斐波那契反弹阻力位'
            else:
                recommendation['action'] = '观望'
                recommendation['reasoning'] = '等待反弹至斐波那契阻力位'
        
        return recommendation


def comprehensive_wave_analysis(data: pd.DataFrame) -> Dict:
    """
    综合波浪和斐波那契分析
    
    Args:
        data: K线数据
        
    Returns:
        综合分析结果
    """
    # 波浪分析
    wave_analyzer = ElliottWaveAnalyzer()
    waves = wave_analyzer.identify_waves(data)
    wave_forecast = wave_analyzer.get_wave_forecast(data, waves)
    
    # 斐波那契分析
    fib_analyzer = FibonacciAnalyzer()
    fib_analysis = fib_analyzer.identify_key_levels(data)
    fib_recommendation = fib_analyzer.get_trading_recommendation(fib_analysis)
    
    return {
        'elliott_wave': {
            'waves_identified': len(waves),
            'waves': [
                {
                    'label': w.label.value,
                    'type': w.wave_type.value,
                    'change_percent': w.change_percent,
                    'duration': w.duration
                }
                for w in waves
            ],
            'forecast': wave_forecast
        },
        'fibonacci': fib_analysis,
        'recommendation': fib_recommendation,
        'analysis_timestamp': pd.Timestamp.now()
    }

