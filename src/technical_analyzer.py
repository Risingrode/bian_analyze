"""
技术指标分析模块
包含各种技术指标的计算和分析
新增：缠论指标（笔、线段、中枢）
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional
import logging
from ta.trend import MACD, EMAIndicator, SMAIndicator
from ta.momentum import RSIIndicator, StochasticOscillator
from ta.volatility import BollingerBands, AverageTrueRange
from ta.volume import OnBalanceVolumeIndicator, VolumeWeightedAveragePrice


class TechnicalAnalyzer:
    """技术指标分析器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def calculate_ma(self, data: pd.Series, periods: List[int]) -> pd.DataFrame:
        """
        计算移动平均线
        
        Args:
            data: 价格序列
            periods: 周期列表
            
        Returns:
            包含各周期MA的DataFrame
        """
        result = pd.DataFrame(index=data.index)
        for period in periods:
            ma = SMAIndicator(close=data, window=period)
            result[f'MA{period}'] = ma.sma_indicator()
        return result
    
    def calculate_ema(self, data: pd.Series, periods: List[int]) -> pd.DataFrame:
        """
        计算指数移动平均线
        
        Args:
            data: 价格序列
            periods: 周期列表
            
        Returns:
            包含各周期EMA的DataFrame
        """
        result = pd.DataFrame(index=data.index)
        for period in periods:
            ema = EMAIndicator(close=data, window=period)
            result[f'EMA{period}'] = ema.ema_indicator()
        return result
    
    def calculate_rsi(self, data: pd.Series, period: int = 14) -> pd.Series:
        """
        计算RSI指标
        
        Args:
            data: 价格序列
            period: 周期
            
        Returns:
            RSI值序列
        """
        rsi = RSIIndicator(close=data, window=period)
        return rsi.rsi()
    
    def calculate_macd(self, data: pd.Series, 
                      fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
        """
        计算MACD指标
        
        Args:
            data: 价格序列
            fast: 快线周期
            slow: 慢线周期
            signal: 信号线周期
            
        Returns:
            包含MACD、信号线、柱状图的DataFrame
        """
        macd = MACD(close=data, window_slow=slow, window_fast=fast, window_sign=signal)
        
        result = pd.DataFrame(index=data.index)
        result['MACD'] = macd.macd()
        result['MACD_signal'] = macd.macd_signal()
        result['MACD_hist'] = macd.macd_diff()
        
        return result
    
    def calculate_bollinger_bands(self, data: pd.Series, 
                                  period: int = 20, std: int = 2) -> pd.DataFrame:
        """
        计算布林带
        
        Args:
            data: 价格序列
            period: 周期
            std: 标准差倍数
            
        Returns:
            包含上轨、中轨、下轨的DataFrame
        """
        bb = BollingerBands(close=data, window=period, window_dev=std)
        
        result = pd.DataFrame(index=data.index)
        result['BB_upper'] = bb.bollinger_hband()
        result['BB_middle'] = bb.bollinger_mavg()
        result['BB_lower'] = bb.bollinger_lband()
        result['BB_width'] = bb.bollinger_wband()
        result['BB_pband'] = bb.bollinger_pband()
        
        return result
    
    def calculate_atr(self, high: pd.Series, low: pd.Series, 
                     close: pd.Series, period: int = 14) -> pd.Series:
        """
        计算ATR指标
        
        Args:
            high: 最高价序列
            low: 最低价序列
            close: 收盘价序列
            period: 周期
            
        Returns:
            ATR值序列
        """
        atr = AverageTrueRange(high=high, low=low, close=close, window=period)
        return atr.average_true_range()
    
    def calculate_kdj(self, high: pd.Series, low: pd.Series, close: pd.Series,
                     n: int = 9, m1: int = 3, m2: int = 3) -> pd.DataFrame:
        """
        计算KDJ指标
        
        Args:
            high: 最高价序列
            low: 最低价序列
            close: 收盘价序列
            n: RSV周期
            m1: K值平滑周期
            m2: D值平滑周期
            
        Returns:
            包含K、D、J值的DataFrame
        """
        # 计算RSV
        low_n = low.rolling(window=n).min()
        high_n = high.rolling(window=n).max()
        rsv = (close - low_n) / (high_n - low_n) * 100
        
        # 计算K、D、J
        k = rsv.ewm(com=m1-1, adjust=False).mean()
        d = k.ewm(com=m2-1, adjust=False).mean()
        j = 3 * k - 2 * d
        
        result = pd.DataFrame(index=close.index)
        result['K'] = k
        result['D'] = d
        result['J'] = j
        
        return result
    
    def calculate_obv(self, close: pd.Series, volume: pd.Series) -> pd.Series:
        """
        计算OBV指标
        
        Args:
            close: 收盘价序列
            volume: 成交量序列
            
        Returns:
            OBV值序列
        """
        obv = OnBalanceVolumeIndicator(close=close, volume=volume)
        return obv.on_balance_volume()
    
    def calculate_vwap(self, high: pd.Series, low: pd.Series, 
                      close: pd.Series, volume: pd.Series, window: int = 14) -> pd.Series:
        """
        计算VWAP指标
        
        Args:
            high: 最高价序列
            low: 最低价序列
            close: 收盘价序列
            volume: 成交量序列
            window: 窗口大小
            
        Returns:
            VWAP值序列
        """
        vwap = VolumeWeightedAveragePrice(
            high=high, low=low, close=close, volume=volume, window=window
        )
        return vwap.volume_weighted_average_price()
    
    def detect_support_resistance(self, data: pd.DataFrame, 
                                  window: int = 20) -> Dict[str, List[float]]:
        """
        检测支撑位和阻力位
        
        Args:
            data: K线数据
            window: 窗口大小
            
        Returns:
            支撑位和阻力位列表
        """
        highs = data['high'].rolling(window=window).max()
        lows = data['low'].rolling(window=window).min()
        
        # 找出局部最高点和最低点
        resistance_levels = []
        support_levels = []
        
        for i in range(window, len(data) - window):
            if data['high'].iloc[i] == highs.iloc[i]:
                resistance_levels.append(data['high'].iloc[i])
            if data['low'].iloc[i] == lows.iloc[i]:
                support_levels.append(data['low'].iloc[i])
        
        # 去重并排序
        resistance_levels = sorted(list(set(resistance_levels)), reverse=True)
        support_levels = sorted(list(set(support_levels)))
        
        return {
            'resistance': resistance_levels[:5],  # 返回前5个阻力位
            'support': support_levels[:5]  # 返回前5个支撑位
        }
    
    def analyze_trend(self, data: pd.DataFrame) -> str:
        """
        分析趋势
        
        Args:
            data: K线数据
            
        Returns:
            趋势描述：上涨、下跌、震荡
        """
        close = data['close']
        
        # 计算短期和长期均线
        ma_short = SMAIndicator(close=close, window=7).sma_indicator()
        ma_long = SMAIndicator(close=close, window=25).sma_indicator()
        
        current_price = close.iloc[-1]
        ma_short_value = ma_short.iloc[-1]
        ma_long_value = ma_long.iloc[-1]
        
        # 判断趋势
        if ma_short_value > ma_long_value and current_price > ma_short_value:
            return "强势上涨"
        elif ma_short_value > ma_long_value:
            return "弱势上涨"
        elif ma_short_value < ma_long_value and current_price < ma_short_value:
            return "强势下跌"
        elif ma_short_value < ma_long_value:
            return "弱势下跌"
        else:
            return "震荡"
    
    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        生成综合交易信号
        
        Args:
            data: K线数据
            
        Returns:
            包含各种信号的DataFrame
        """
        close = data['close']
        high = data['high']
        low = data['low']
        volume = data['volume']
        
        signals = pd.DataFrame(index=data.index)
        
        # 计算指标
        ma_data = self.calculate_ma(close, [7, 25, 99])
        rsi = self.calculate_rsi(close)
        macd_data = self.calculate_macd(close)
        bb_data = self.calculate_bollinger_bands(close)
        kdj_data = self.calculate_kdj(high, low, close)
        
        # MA信号
        signals['MA_signal'] = 0
        signals.loc[ma_data['MA7'] > ma_data['MA25'], 'MA_signal'] = 1
        signals.loc[ma_data['MA7'] < ma_data['MA25'], 'MA_signal'] = -1
        
        # RSI信号
        signals['RSI_signal'] = 0
        signals.loc[rsi < 30, 'RSI_signal'] = 1  # 超卖
        signals.loc[rsi > 70, 'RSI_signal'] = -1  # 超买
        
        # MACD信号
        signals['MACD_signal'] = 0
        signals.loc[macd_data['MACD'] > macd_data['MACD_signal'], 'MACD_signal'] = 1
        signals.loc[macd_data['MACD'] < macd_data['MACD_signal'], 'MACD_signal'] = -1
        
        # 布林带信号
        signals['BB_signal'] = 0
        signals.loc[close < bb_data['BB_lower'], 'BB_signal'] = 1  # 超卖
        signals.loc[close > bb_data['BB_upper'], 'BB_signal'] = -1  # 超买
        
        # KDJ信号
        signals['KDJ_signal'] = 0
        signals.loc[(kdj_data['K'] < 20) & (kdj_data['D'] < 20), 'KDJ_signal'] = 1
        signals.loc[(kdj_data['K'] > 80) & (kdj_data['D'] > 80), 'KDJ_signal'] = -1
        
        # 综合信号
        signal_cols = ['MA_signal', 'RSI_signal', 'MACD_signal', 'BB_signal', 'KDJ_signal']
        signals['combined_signal'] = signals[signal_cols].mean(axis=1)
        
        # 添加信号强度
        signals['signal_strength'] = signals['combined_signal'].abs()
        
        # 添加指标值
        signals['RSI'] = rsi
        signals['MACD'] = macd_data['MACD']
        signals['MACD_signal_line'] = macd_data['MACD_signal']
        signals['MACD_hist'] = macd_data['MACD_hist']
        
        return signals
    
    def analyze_volume(self, data: pd.DataFrame) -> Dict:
        """
        分析成交量
        
        Args:
            data: K线数据
            
        Returns:
            成交量分析结果
        """
        volume = data['volume']
        close = data['close']
        
        # 计算平均成交量
        avg_volume = volume.rolling(window=20).mean()
        current_volume = volume.iloc[-1]
        avg_volume_value = avg_volume.iloc[-1]
        
        # 计算成交量比率
        volume_ratio = current_volume / avg_volume_value if avg_volume_value > 0 else 0
        
        # 计算OBV
        obv = self.calculate_obv(close, volume)
        try:
            if len(obv) >= 2:
                prev_idx = max(0, len(obv) - 10)
                obv_prev = obv.iloc[prev_idx]
            else:
                obv_prev = obv.iloc[-1]
            obv_trend = "上升" if obv.iloc[-1] > obv_prev else "下降"
        except Exception:
            obv_trend = "未知"
        
        return {
            'current_volume': current_volume,
            'avg_volume': avg_volume_value,
            'volume_ratio': volume_ratio,
            'volume_status': '放量' if volume_ratio > 1.5 else '缩量' if volume_ratio < 0.7 else '正常',
            'obv_trend': obv_trend
        }
    
    def find_fractals(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        缠论：识别分型（顶分型、底分型）
        
        Args:
            data: K线数据，包含high、low列
            
        Returns:
            包含分型标记的DataFrame
        """
        high = data['high']
        low = data['low']
        
        fractals = pd.DataFrame(index=data.index)
        fractals['top_fractal'] = False
        fractals['bottom_fractal'] = False
        
        # 至少需要3根K线才能识别分型
        for i in range(1, len(data) - 1):
            # 顶分型：中间高点高于两边
            if high.iloc[i] > high.iloc[i-1] and high.iloc[i] > high.iloc[i+1]:
                if low.iloc[i] > low.iloc[i-1] and low.iloc[i] > low.iloc[i+1]:
                    fractals.iloc[i, fractals.columns.get_loc('top_fractal')] = True
            
            # 底分型：中间低点低于两边
            if low.iloc[i] < low.iloc[i-1] and low.iloc[i] < low.iloc[i+1]:
                if high.iloc[i] < high.iloc[i-1] and high.iloc[i] < high.iloc[i+1]:
                    fractals.iloc[i, fractals.columns.get_loc('bottom_fractal')] = True
        
        return fractals
    
    def calculate_chan_strokes(self, data: pd.DataFrame) -> List[Dict]:
        """
        缠论：计算笔
        笔是由顶分型和底分型连接而成的线段
        
        Args:
            data: K线数据
            
        Returns:
            笔的列表，每个笔包含起点、终点、方向
        """
        fractals = self.find_fractals(data)
        
        strokes = []
        last_fractal_idx = None
        last_fractal_type = None
        
        for i in range(len(fractals)):
            if fractals['top_fractal'].iloc[i]:
                if last_fractal_type == 'bottom':
                    # 形成向上笔
                    strokes.append({
                        'start_idx': last_fractal_idx,
                        'end_idx': i,
                        'direction': 'up',
                        'start_price': data['low'].iloc[last_fractal_idx],
                        'end_price': data['high'].iloc[i],
                        'strength': data['high'].iloc[i] - data['low'].iloc[last_fractal_idx]
                    })
                last_fractal_idx = i
                last_fractal_type = 'top'
                
            elif fractals['bottom_fractal'].iloc[i]:
                if last_fractal_type == 'top':
                    # 形成向下笔
                    strokes.append({
                        'start_idx': last_fractal_idx,
                        'end_idx': i,
                        'direction': 'down',
                        'start_price': data['high'].iloc[last_fractal_idx],
                        'end_price': data['low'].iloc[i],
                        'strength': data['high'].iloc[last_fractal_idx] - data['low'].iloc[i]
                    })
                last_fractal_idx = i
                last_fractal_type = 'bottom'
        
        return strokes
    
    def find_chan_pivots(self, strokes: List[Dict]) -> List[Dict]:
        """
        缠论：识别中枢
        中枢是市场价格的重叠区间
        
        Args:
            strokes: 笔的列表
            
        Returns:
            中枢列表
        """
        if len(strokes) < 3:
            return []
        
        pivots = []
        
        # 寻找至少3笔重叠的区间
        for i in range(len(strokes) - 2):
            stroke1 = strokes[i]
            stroke2 = strokes[i + 1]
            stroke3 = strokes[i + 2]
            
            # 获取价格区间
            prices1 = sorted([stroke1['start_price'], stroke1['end_price']])
            prices2 = sorted([stroke2['start_price'], stroke2['end_price']])
            prices3 = sorted([stroke3['start_price'], stroke3['end_price']])
            
            # 计算重叠区间
            overlap_low = max(prices1[0], prices2[0], prices3[0])
            overlap_high = min(prices1[1], prices2[1], prices3[1])
            
            # 如果有重叠，则形成中枢
            if overlap_high > overlap_low:
                pivots.append({
                    'start_idx': i,
                    'end_idx': i + 2,
                    'low': overlap_low,
                    'high': overlap_high,
                    'center': (overlap_low + overlap_high) / 2,
                    'width': overlap_high - overlap_low
                })
        
        return pivots
    
    def analyze_chan_theory(self, data: pd.DataFrame) -> Dict:
        """
        缠论综合分析
        
        Args:
            data: K线数据
            
        Returns:
            缠论分析结果
        """
        try:
            # 识别分型
            fractals = self.find_fractals(data)
            top_fractals_count = fractals['top_fractal'].sum()
            bottom_fractals_count = fractals['bottom_fractal'].sum()
            
            # 计算笔
            strokes = self.calculate_chan_strokes(data)
            
            # 识别中枢
            pivots = self.find_chan_pivots(strokes)
            
            # 当前趋势分析
            current_trend = "震荡"
            if len(strokes) >= 2:
                last_stroke = strokes[-1]
                prev_stroke = strokes[-2] if len(strokes) > 1 else None
                
                if last_stroke['direction'] == 'up' and last_stroke['strength'] > 0:
                    if prev_stroke and prev_stroke['direction'] == 'up':
                        current_trend = "强势上涨"
                    else:
                        current_trend = "向上"
                elif last_stroke['direction'] == 'down' and last_stroke['strength'] > 0:
                    if prev_stroke and prev_stroke['direction'] == 'down':
                        current_trend = "强势下跌"
                    else:
                        current_trend = "向下"
            
            # 中枢强度分析
            pivot_strength = "无中枢"
            if pivots:
                latest_pivot = pivots[-1]
                current_price = data['close'].iloc[-1]
                
                if current_price > latest_pivot['high']:
                    pivot_strength = "向上突破中枢"
                elif current_price < latest_pivot['low']:
                    pivot_strength = "向下突破中枢"
                else:
                    pivot_strength = "中枢震荡"
            
            return {
                'top_fractals': int(top_fractals_count),
                'bottom_fractals': int(bottom_fractals_count),
                'strokes_count': len(strokes),
                'pivots_count': len(pivots),
                'current_trend': current_trend,
                'pivot_strength': pivot_strength,
                'last_stroke': strokes[-1] if strokes else None,
                'last_pivot': pivots[-1] if pivots else None
            }
        except Exception as e:
            self.logger.warning(f"缠论分析失败: {e}")
            return {
                'top_fractals': 0,
                'bottom_fractals': 0,
                'strokes_count': 0,
                'pivots_count': 0,
                'current_trend': "未知",
                'pivot_strength': "分析失败",
                'last_stroke': None,
                'last_pivot': None
            }
    
    def comprehensive_analysis(self, data: pd.DataFrame) -> Dict:
        """
        综合分析（含缠论）
        
        Args:
            data: K线数据
            
        Returns:
            综合分析结果
        """
        close = data['close']
        high = data['high']
        low = data['low']
        
        # 基本信息（小样本保护）
        current_price = close.iloc[-1]
        if len(close) > 1:
            prev_price = close.iloc[-2]
            price_change = ((current_price - prev_price) / prev_price * 100) if prev_price else 0
        else:
            price_change = 0.0
        
        # 趋势分析
        trend = self.analyze_trend(data)
        
        # 技术指标
        rsi = self.calculate_rsi(close).iloc[-1]
        macd_data = self.calculate_macd(close)
        macd_hist = macd_data['MACD_hist'].iloc[-1]
        # ATR波动率（百分比）
        try:
            atr = self.calculate_atr(high, low, close, period=14).iloc[-1]
            atr_percent = (atr / close.iloc[-1]) * 100 if close.iloc[-1] else 0
        except Exception:
            atr_percent = None
        
        # 支撑阻力
        sr_levels = self.detect_support_resistance(data)
        
        # 成交量分析
        volume_analysis = self.analyze_volume(data)
        
        # 缠论分析
        chan_analysis = self.analyze_chan_theory(data)
        
        # 信号生成
        signals = self.generate_signals(data)
        combined_signal = signals['combined_signal'].iloc[-1]
        if pd.isna(combined_signal):
            combined_signal = 0.0
        
        # 建议
        if combined_signal > 0.3:
            suggestion = "强烈买入"
        elif combined_signal > 0:
            suggestion = "买入"
        elif combined_signal > -0.3:
            suggestion = "卖出"
        else:
            suggestion = "强烈卖出"
        
        return {
            'current_price': current_price,
            'price_change_percent': price_change,
            'trend': trend,
            'rsi': rsi,
            'macd_hist': macd_hist,
            'atr_percent': atr_percent,
            'support_levels': sr_levels['support'],
            'resistance_levels': sr_levels['resistance'],
            'volume_analysis': volume_analysis,
            'chan_theory': chan_analysis,
            'combined_signal': combined_signal,
            'suggestion': suggestion
        }
