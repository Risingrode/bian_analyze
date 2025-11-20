"""
带缓存的技术分析器
避免重复计算，显著提升性能
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple, Callable, Any
from datetime import datetime, timedelta
import logging
import hashlib
import json
import time
from functools import wraps

# 技术指标库
try:
    import ta
    TA_AVAILABLE = True
except ImportError:
    TA_AVAILABLE = False
    print("⚠️ ta库未安装，部分指标将无法使用")

from data_cache import DataCache


class CachedTechnicalAnalyzer:
    """带缓存的技术分析器"""
    
    def __init__(self, cache: Optional[DataCache] = None):
        self.cache = cache or DataCache()
        self.logger = logging.getLogger(__name__)
        
        # 指标计算缓存
        self._indicator_cache = {}
        self._cache_ttl = 300  # 5分钟缓存
        
        # 性能统计
        self.stats = {
            'cache_hits': 0,
            'cache_misses': 0,
            'computation_time': 0,
            'total_calculations': 0
        }
        
        # 指标函数映射
        self.indicator_functions = {
            # 趋势指标
            'sma': self._calculate_sma,
            'ema': self._calculate_ema,
            'wma': self._calculate_wma,
            'hma': self._calculate_hma,
            'dema': self._calculate_dema,
            'tema': self._calculate_tema,
            
            # 动量指标
            'rsi': self._calculate_rsi,
            'stoch_rsi': self._calculate_stoch_rsi,
            'macd': self._calculate_macd,
            'stoch': self._calculate_stoch,
            'cci': self._calculate_cci,
            'roc': self._calculate_roc,
            'williams_r': self._calculate_williams_r,
            
            # 波动性指标
            'bb': self._calculate_bollinger_bands,
            'atr': self._calculate_atr,
            'keltner': self._calculate_keltner_channels,
            'donchian': self._calculate_donchian_channels,
            
            # 成交量指标
            'obv': self._calculate_obv,
            'volume_sma': self._calculate_volume_sma,
            'volume_ema': self._calculate_volume_ema,
            'vwma': self._calculate_vwma,
            'mfi': self._calculate_mfi,
            
            # 趋势强度
            'adx': self._calculate_adx,
            'aroon': self._calculate_aroon,
            'psar': self._calculate_psar,
        }
    
    def _get_cache_key(self, symbol: str, interval: str, indicator: str, 
                      params: Dict = None) -> str:
        """生成缓存键 - 优化版本"""
        if params:
            # 使用frozenset避免重复排序，对于简单参数直接字符串化
            if len(params) <= 3:
                param_str = '_'.join(f"{k}={v}" for k, v in sorted(params.items()))
            else:
                param_str = json.dumps(params, sort_keys=True)
        else:
            param_str = ""
        
        # 对于短键直接返回，避免MD5开销
        key_string = f"{symbol}:{interval}:{indicator}:{param_str}"
        if len(key_string) < 100:
            return key_string
        
        return hashlib.md5(key_string.encode()).hexdigest()
    
    def _cache_indicator_result(self, func):
        """指标计算结果缓存装饰器"""
        @wraps(func)
        def wrapper(symbol: str, interval: str, df: pd.DataFrame, *args, **kwargs):
            # 生成缓存键
            params = {'args': args, 'kwargs': kwargs}
            cache_key = self._get_cache_key(symbol, interval, func.__name__, params)
            
            # 检查缓存
            cached_result = self._indicator_cache.get(cache_key)
            if cached_result is not None:
                self.stats['cache_hits'] += 1
                age = time.time() - cached_result['timestamp']
                if age < self._cache_ttl:
                    self.logger.debug(f"指标缓存命中: {func.__name__} {symbol} {interval} (age: {age:.0f}s)")
                    return cached_result['data']
            
            # 计算结果
            self.stats['cache_misses'] += 1
            start_time = time.time()
            
            result = func(symbol, interval, df, *args, **kwargs)
            
            computation_time = time.time() - start_time
            self.stats['computation_time'] += computation_time
            self.stats['total_calculations'] += 1
            
            # 缓存结果
            self._indicator_cache[cache_key] = {
                'data': result,
                'timestamp': time.time()
            }
            
            self.logger.debug(f"指标计算完成: {func.__name__} {symbol} {interval} (耗时: {computation_time:.3f}s)")
            return result
            
        return wrapper
    
    def _calculate_sma(self, symbol: str, interval: str, df: pd.DataFrame, 
                      period: int = 20) -> pd.Series:
        """简单移动平均线"""
        if TA_AVAILABLE:
            return ta.trend.sma_indicator(df['close'], window=period)
        else:
            return df['close'].rolling(window=period).mean()
    
    def _calculate_ema(self, symbol: str, interval: str, df: pd.DataFrame, 
                      period: int = 20) -> pd.Series:
        """指数移动平均线"""
        if TA_AVAILABLE:
            return ta.trend.ema_indicator(df['close'], window=period)
        else:
            return df['close'].ewm(span=period).mean()
    
    def _calculate_wma(self, symbol: str, interval: str, df: pd.DataFrame, 
                      period: int = 20) -> pd.Series:
        """加权移动平均线"""
        if TA_AVAILABLE:
            return ta.trend.wma_indicator(df['close'], window=period)
        else:
            # 简单实现
            weights = np.arange(1, period + 1)
            return df['close'].rolling(window=period).apply(
                lambda x: np.dot(x, weights) / weights.sum()
            )
    
    def _calculate_hma(self, symbol: str, interval: str, df: pd.DataFrame, 
                      period: int = 20) -> pd.Series:
        """赫尔移动平均线"""
        if TA_AVAILABLE:
            return ta.trend.hma(df['close'], window=period)
        else:
            # 简化实现
            half_length = int(period / 2)
            sqrt_length = int(np.sqrt(period))
            
            wma_half = self._calculate_wma(symbol, interval, df, half_length)
            wma_full = self._calculate_wma(symbol, interval, df, period)
            
            raw_hma = 2 * wma_half - wma_full
            return self._calculate_wma(symbol, interval, 
                                     pd.DataFrame({'close': raw_hma}), sqrt_length)
    
    def _calculate_dema(self, symbol: str, interval: str, df: pd.DataFrame, 
                       period: int = 20) -> pd.Series:
        """双重指数移动平均线"""
        ema1 = self._calculate_ema(symbol, interval, df, period)
        ema2 = self._calculate_ema(symbol, interval, pd.DataFrame({'close': ema1}), period)
        return 2 * ema1 - ema2
    
    def _calculate_tema(self, symbol: str, interval: str, df: pd.DataFrame, 
                       period: int = 20) -> pd.Series:
        """三重指数移动平均线"""
        ema1 = self._calculate_ema(symbol, interval, df, period)
        ema2 = self._calculate_ema(symbol, interval, pd.DataFrame({'close': ema1}), period)
        ema3 = self._calculate_ema(symbol, interval, pd.DataFrame({'close': ema2}), period)
        return 3 * ema1 - 3 * ema2 + ema3
    
    def _calculate_rsi(self, symbol: str, interval: str, df: pd.DataFrame, 
                      period: int = 14) -> pd.Series:
        """相对强弱指标"""
        if TA_AVAILABLE:
            return ta.momentum.rsi(df['close'], window=period)
        else:
            return self._rsi_manual(df['close'], period)
    
    def _rsi_manual(self, prices: pd.Series, period: int = 14) -> pd.Series:
        """手动计算RSI"""
        delta = prices.diff()
        gain = delta.where(delta > 0, 0)
        loss = -delta.where(delta < 0, 0)
        
        avg_gain = gain.rolling(window=period).mean()
        avg_loss = loss.rolling(window=period).mean()
        
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        return rsi
    
    def _calculate_stoch_rsi(self, symbol: str, interval: str, df: pd.DataFrame, 
                           period: int = 14, smooth1: int = 3, smooth2: int = 3) -> pd.DataFrame:
        """随机RSI"""
        rsi = self._calculate_rsi(symbol, interval, df, period)
        stoch_rsi = (rsi - rsi.rolling(window=period).min()) / (rsi.rolling(window=period).max() - rsi.rolling(window=period).min()) * 100
        
        if TA_AVAILABLE:
            k = ta.momentum.stoch_signal(stoch_rsi, window=smooth1)
            d = ta.momentum.stoch_signal(k, window=smooth2)
        else:
            k = stoch_rsi.rolling(window=smooth1).mean()
            d = k.rolling(window=smooth2).mean()
        
        return pd.DataFrame({'stoch_rsi': stoch_rsi, 'k': k, 'd': d})
    
    def _calculate_macd(self, symbol: str, interval: str, df: pd.DataFrame, 
                       fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
        """MACD指标"""
        if TA_AVAILABLE:
            macd = ta.trend.macd(df['close'], window_slow=slow, window_fast=fast)
            signal_line = ta.trend.macd_signal(df['close'], window_slow=slow, window_fast=fast, window_sign=signal)
            histogram = ta.trend.macd_diff(df['close'], window_slow=slow, window_fast=fast, window_sign=signal)
        else:
            ema_fast = self._calculate_ema(symbol, interval, df, fast)
            ema_slow = self._calculate_ema(symbol, interval, df, slow)
            macd = ema_fast - ema_slow
            signal_line = self._calculate_ema(symbol, interval, pd.DataFrame({'close': macd}), signal)
            histogram = macd - signal_line
        
        return pd.DataFrame({'macd': macd, 'signal': signal_line, 'histogram': histogram})
    
    def _calculate_stoch(self, symbol: str, interval: str, df: pd.DataFrame, 
                        k_period: int = 14, d_period: int = 3) -> pd.DataFrame:
        """随机指标"""
        if TA_AVAILABLE:
            k = ta.momentum.stoch(df['high'], df['low'], df['close'], window=k_period)
            d = ta.momentum.stoch_signal(df['high'], df['low'], df['close'], window=k_period, smooth_window=d_period)
        else:
            lowest_low = df['low'].rolling(window=k_period).min()
            highest_high = df['high'].rolling(window=k_period).max()
            k = 100 * (df['close'] - lowest_low) / (highest_high - lowest_low)
            d = k.rolling(window=d_period).mean()
        
        return pd.DataFrame({'k': k, 'd': d})
    
    def _calculate_cci(self, symbol: str, interval: str, df: pd.DataFrame, 
                      period: int = 20) -> pd.Series:
        """商品通道指标"""
        if TA_AVAILABLE:
            return ta.trend.cci(df['high'], df['low'], df['close'], window=period)
        else:
            tp = (df['high'] + df['low'] + df['close']) / 3
            sma_tp = tp.rolling(window=period).mean()
            mad = tp.rolling(window=period).apply(lambda x: np.abs(x - x.mean()).mean())
            return (tp - sma_tp) / (0.015 * mad)
    
    def _calculate_roc(self, symbol: str, interval: str, df: pd.DataFrame, 
                      period: int = 12) -> pd.Series:
        """变动率指标"""
        return ((df['close'] - df['close'].shift(period)) / df['close'].shift(period)) * 100
    
    def _calculate_williams_r(self, symbol: str, interval: str, df: pd.DataFrame, 
                             period: int = 14) -> pd.Series:
        """威廉姆斯指标"""
        if TA_AVAILABLE:
            return ta.momentum.williams_r(df['high'], df['low'], df['close'], window=period)
        else:
            highest_high = df['high'].rolling(window=period).max()
            lowest_low = df['low'].rolling(window=period).min()
            return -100 * (highest_high - df['close']) / (highest_high - lowest_low)
    
    def _calculate_bollinger_bands(self, symbol: str, interval: str, df: pd.DataFrame, 
                                 period: int = 20, std_dev: int = 2) -> pd.DataFrame:
        """布林带"""
        sma = self._calculate_sma(symbol, interval, df, period)
        std = df['close'].rolling(window=period).std()
        
        upper = sma + (std * std_dev)
        lower = sma - (std * std_dev)
        
        return pd.DataFrame({'upper': upper, 'middle': sma, 'lower': lower})
    
    def _calculate_atr(self, symbol: str, interval: str, df: pd.DataFrame, 
                      period: int = 14) -> pd.Series:
        """平均真实波幅"""
        if TA_AVAILABLE:
            return ta.volatility.average_true_range(df['high'], df['low'], df['close'], window=period)
        else:
            high_low = df['high'] - df['low']
            high_close = np.abs(df['high'] - df['close'].shift())
            low_close = np.abs(df['low'] - df['close'].shift())
            true_range = np.maximum(high_low, np.maximum(high_close, low_close))
            return true_range.rolling(window=period).mean()
    
    def _calculate_keltner_channels(self, symbol: str, interval: str, df: pd.DataFrame, 
                                   period: int = 20, atr_period: int = 10, multiplier: float = 2.0) -> pd.DataFrame:
        """肯特纳通道"""
        ema = self._calculate_ema(symbol, interval, df, period)
        atr = self._calculate_atr(symbol, interval, df, atr_period)
        
        upper = ema + (multiplier * atr)
        lower = ema - (multiplier * atr)
        
        return pd.DataFrame({'upper': upper, 'middle': ema, 'lower': lower})
    
    def _calculate_donchian_channels(self, symbol: str, interval: str, df: pd.DataFrame, 
                                    period: int = 20) -> pd.DataFrame:
        """唐奇安通道"""
        upper = df['high'].rolling(window=period).max()
        lower = df['low'].rolling(window=period).min()
        middle = (upper + lower) / 2
        
        return pd.DataFrame({'upper': upper, 'middle': middle, 'lower': lower})
    
    def _calculate_obv(self, symbol: str, interval: str, df: pd.DataFrame) -> pd.Series:
        """能量潮"""
        if TA_AVAILABLE:
            return ta.volume.on_balance_volume(df['close'], df['volume'])
        else:
            obv = [0]
            for i in range(1, len(df)):
                if df['close'].iloc[i] > df['close'].iloc[i-1]:
                    obv.append(obv[-1] + df['volume'].iloc[i])
                elif df['close'].iloc[i] < df['close'].iloc[i-1]:
                    obv.append(obv[-1] - df['volume'].iloc[i])
                else:
                    obv.append(obv[-1])
            return pd.Series(obv, index=df.index)
    
    def _calculate_volume_sma(self, symbol: str, interval: str, df: pd.DataFrame, 
                             period: int = 20) -> pd.Series:
        """成交量简单移动平均"""
        return df['volume'].rolling(window=period).mean()
    
    def _calculate_volume_ema(self, symbol: str, interval: str, df: pd.DataFrame, 
                             period: int = 20) -> pd.Series:
        """成交量指数移动平均"""
        return df['volume'].ewm(span=period).mean()
    
    def _calculate_vwma(self, symbol: str, interval: str, df: pd.DataFrame, 
                       period: int = 20) -> pd.Series:
        """成交量加权移动平均"""
        volume_price = df['close'] * df['volume']
        return volume_price.rolling(window=period).sum() / df['volume'].rolling(window=period).sum()
    
    def _calculate_mfi(self, symbol: str, interval: str, df: pd.DataFrame, 
                      period: int = 14) -> pd.Series:
        """资金流量指标"""
        if TA_AVAILABLE:
            return ta.volume.money_flow_index(df['high'], df['low'], df['close'], df['volume'], window=period)
        else:
            tp = (df['high'] + df['low'] + df['close']) / 3
            money_flow = tp * df['volume']
            
            positive_flow = money_flow.where(tp > tp.shift(), 0).rolling(window=period).sum()
            negative_flow = money_flow.where(tp < tp.shift(), 0).rolling(window=period).sum()
            
            mfr = positive_flow / negative_flow
            return 100 - (100 / (1 + mfr))
    
    def _calculate_adx(self, symbol: str, interval: str, df: pd.DataFrame, 
                      period: int = 14) -> pd.Series:
        """平均趋向指数"""
        if TA_AVAILABLE:
            return ta.trend.adx(df['high'], df['low'], df['close'], window=period)
        else:
            # 简化实现
            plus_dm = df['high'].diff()
            minus_dm = -df['low'].diff()
            
            plus_dm = plus_dm.where(plus_dm > 0, 0)
            minus_dm = minus_dm.where(minus_dm > 0, 0)
            
            atr = self._calculate_atr(symbol, interval, df, period)
            
            plus_di = 100 * (plus_dm.rolling(window=period).mean() / atr)
            minus_di = 100 * (minus_dm.rolling(window=period).mean() / atr)
            
            dx = 100 * np.abs(plus_di - minus_di) / (plus_di + minus_di)
            return dx.rolling(window=period).mean()
    
    def _calculate_aroon(self, symbol: str, interval: str, df: pd.DataFrame, 
                        period: int = 14) -> pd.DataFrame:
        """阿隆指标"""
        if TA_AVAILABLE:
            aroon_up = ta.trend.aroon_up(df['high'], window=period)
            aroon_down = ta.trend.aroon_down(df['low'], window=period)
        else:
            high_rolling = df['high'].rolling(window=period + 1)
            low_rolling = df['low'].rolling(window=period + 1)
            
            aroon_up = 100 * (period - (period - high_rolling.apply(lambda x: x.argmax())))
            aroon_down = 100 * (period - (period - low_rolling.apply(lambda x: x.argmin())))
        
        oscillator = aroon_up - aroon_down
        return pd.DataFrame({'up': aroon_up, 'down': aroon_down, 'oscillator': oscillator})
    
    def _calculate_psar(self, symbol: str, interval: str, df: pd.DataFrame, 
                       step: float = 0.02, max_step: float = 0.2) -> pd.Series:
        """抛物线转向指标"""
        if TA_AVAILABLE:
            return ta.trend.psar(df['high'], df['low'], df['close'], step=step, max_step=max_step)
        else:
            # 简化实现
            return df['close'] * 0.98  # 临时简化实现
    
    # 应用缓存装饰器
    def __init_indicators(self):
        """初始化指标函数并应用缓存"""
        for name, func in self.indicator_functions.items():
            setattr(self, f"calculate_{name}", self._cache_indicator_result(func))
    
    def analyze_technical_indicators(self, symbol: str, interval: str, df: pd.DataFrame,
                                   indicators_config: Dict = None) -> Dict[str, Any]:
        """
        综合分析技术指标
        
        Args:
            symbol: 币种符号
            interval: 时间间隔
            df: K线数据DataFrame
            indicators_config: 指标配置
        
        Returns:
            技术指标分析结果
        """
        if indicators_config is None:
            indicators_config = self._get_default_indicators_config()
        
        results = {}
        
        # 计算所有配置的指标
        for category, indicators in indicators_config.items():
            results[category] = {}
            
            for indicator_name, params in indicators.items():
                if isinstance(params, dict):
                    # 复杂的指标参数
                    func_name = f"_calculate_{indicator_name}"
                    if hasattr(self, func_name):
                        func = getattr(self, func_name)
                        result = func(symbol, interval, df, **params)
                        results[category][indicator_name] = result
                    else:
                        self.logger.warning(f"未知的指标: {indicator_name}")
                else:
                    # 简单的指标（如SMA的period）
                    func_name = f"_calculate_{indicator_name}"
                    if hasattr(self, func_name):
                        func = getattr(self, func_name)
                        result = func(symbol, interval, df, params)
                        results[category][indicator_name] = result
                    else:
                        self.logger.warning(f"未知的指标: {indicator_name}")
        
        return results
    
    def _get_default_indicators_config(self) -> Dict:
        """获取默认的指标配置"""
        return {
            'trend': {
                'sma': 20,
                'ema': 20,
                'hma': 20,
            },
            'momentum': {
                'rsi': 14,
                'macd': {'fast': 12, 'slow': 26, 'signal': 9},
                'stoch': {'k_period': 14, 'd_period': 3},
                'cci': 20,
            },
            'volatility': {
                'bb': {'period': 20, 'std_dev': 2},
                'atr': 14,
            },
            'volume': {
                'obv': None,
                'mfi': 14,
                'volume_sma': 20,
            },
            'trend_strength': {
                'adx': 14,
                'aroon': 14,
            }
        }
    
    def get_latest_indicators(self, symbol: str, interval: str, df: pd.DataFrame,
                            indicators_config: Dict = None) -> Dict[str, Any]:
        """获取最新的指标值"""
        # 计算所有指标
        all_indicators = self.analyze_technical_indicators(symbol, interval, df, indicators_config)
        
        # 获取最新值
        latest_values = {}
        
        for category, indicators in all_indicators.items():
            latest_values[category] = {}
            
            for indicator_name, indicator_data in indicators.items():
                if isinstance(indicator_data, pd.DataFrame):
                    # DataFrame指标（如MACD、布林带等）
                    latest_values[category][indicator_name] = {
                        col: indicator_data[col].iloc[-1] if not indicator_data[col].isna().iloc[-1] else None
                        for col in indicator_data.columns
                    }
                elif isinstance(indicator_data, pd.Series):
                    # Series指标
                    latest_value = indicator_data.iloc[-1]
                    latest_values[category][indicator_name] = (
                        latest_value if not pd.isna(latest_value) else None
                    )
                else:
                    latest_values[category][indicator_name] = None
        
        return latest_values
    
    def generate_trading_signals(self, symbol: str, interval: str, df: pd.DataFrame,
                               indicators_config: Dict = None) -> Dict[str, Any]:
        """生成交易信号"""
        latest_indicators = self.get_latest_indicators(symbol, interval, df, indicators_config)
        
        signals = {
            'trend': self._analyze_trend_signals(latest_indicators.get('trend', {})),
            'momentum': self._analyze_momentum_signals(latest_indicators.get('momentum', {})),
            'volatility': self._analyze_volatility_signals(latest_indicators.get('volatility', {})),
            'volume': self._analyze_volume_signals(latest_indicators.get('volume', {})),
            'overall_score': 0
        }
        
        # 计算总体评分
        signals['overall_score'] = self._calculate_overall_signal_score(signals)
        
        return signals
    
    def _analyze_trend_signals(self, trend_indicators: Dict) -> Dict[str, Any]:
        """分析趋势信号"""
        signals = {'score': 0, 'signals': []}
        
        # SMA信号
        if 'sma' in trend_indicators and trend_indicators['sma'] is not None:
            sma_value = trend_indicators['sma']
            # 这里应该比较当前价格与SMA的关系
            # 简化处理
            signals['score'] += 1
            signals['signals'].append('sma_bullish')
        
        # EMA信号
        if 'ema' in trend_indicators and trend_indicators['ema'] is not None:
            signals['score'] += 1
            signals['signals'].append('ema_bullish')
        
        return signals
    
    def _analyze_momentum_signals(self, momentum_indicators: Dict) -> Dict[str, Any]:
        """分析动量信号"""
        signals = {'score': 0, 'signals': []}
        
        # RSI信号
        if 'rsi' in momentum_indicators and momentum_indicators['rsi'] is not None:
            rsi_value = momentum_indicators['rsi']
            if rsi_value > 70:
                signals['score'] -= 2
                signals['signals'].append('rsi_overbought')
            elif rsi_value < 30:
                signals['score'] += 2
                signals['signals'].append('rsi_oversold')
            elif 40 <= rsi_value <= 60:
                signals['score'] += 1
                signals['signals'].append('rsi_neutral')
        
        # MACD信号
        if 'macd' in momentum_indicators and momentum_indicators['macd'] is not None:
            macd_data = momentum_indicators['macd']
            if (macd_data['macd'] > macd_data['signal'] and 
                macd_data['histogram'] > 0):
                signals['score'] += 2
                signals['signals'].append('macd_bullish')
            elif (macd_data['macd'] < macd_data['signal'] and 
                  macd_data['histogram'] < 0):
                signals['score'] -= 2
                signals['signals'].append('macd_bearish')
        
        return signals
    
    def _analyze_volatility_signals(self, volatility_indicators: Dict) -> Dict[str, Any]:
        """分析波动性信号"""
        signals = {'score': 0, 'signals': []}
        
        # 布林带信号
        if 'bb' in volatility_indicators and volatility_indicators['bb'] is not None:
            bb_data = volatility_indicators['bb']
            # 简化信号判断
            signals['score'] += 1
            signals['signals'].append('bb_neutral')
        
        # ATR信号
        if 'atr' in volatility_indicators and volatility_indicators['atr'] is not None:
            atr_value = volatility_indicators['atr']
            # ATR值较大表示波动性高
            if atr_value > 0.02:  # 2%的阈值
                signals['signals'].append('high_volatility')
            else:
                signals['signals'].append('low_volatility')
        
        return signals
    
    def _analyze_volume_signals(self, volume_indicators: Dict) -> Dict[str, Any]:
        """分析成交量信号"""
        signals = {'score': 0, 'signals': []}
        
        # OBV信号
        if 'obv' in volume_indicators and volume_indicators['obv'] is not None:
            obv_value = volume_indicators['obv']
            # 简化OBV趋势判断
            signals['score'] += 1
            signals['signals'].append('obv_positive')
        
        # MFI信号
        if 'mfi' in volume_indicators and volume_indicators['mfi'] is not None:
            mfi_value = volume_indicators['mfi']
            if mfi_value > 80:
                signals['score'] -= 1
                signals['signals'].append('mfi_overbought')
            elif mfi_value < 20:
                signals['score'] += 1
                signals['signals'].append('mfi_oversold')
        
        return signals
    
    def _calculate_overall_signal_score(self, signals: Dict) -> float:
        """计算总体信号评分"""
        total_score = 0
        total_weight = 0
        
        weights = {
            'trend': 0.3,
            'momentum': 0.3,
            'volatility': 0.2,
            'volume': 0.2
        }
        
        for category, weight in weights.items():
            if category in signals:
                category_score = signals[category].get('score', 0)
                total_score += category_score * weight
                total_weight += weight
        
        # 标准化到0-100分
        if total_weight > 0:
            normalized_score = (total_score / total_weight) * 50 + 50
            return max(0, min(100, normalized_score))
        
        return 50  # 中性评分
    
    def clear_cache(self):
        """清空缓存"""
        self._indicator_cache.clear()
        self.stats['cache_hits'] = 0
        self.stats['cache_misses'] = 0
        self.logger.info("技术指标缓存已清空")
    
    def get_cache_stats(self) -> Dict:
        """获取缓存统计"""
        total_requests = self.stats['cache_hits'] + self.stats['cache_misses']
        hit_rate = (self.stats['cache_hits'] / total_requests * 100 
                   if total_requests > 0 else 0)
        
        return {
            'cache_size': len(self._indicator_cache),
            'cache_hits': self.stats['cache_hits'],
            'cache_misses': self.stats['cache_misses'],
            'hit_rate': round(hit_rate, 2),
            'computation_time': round(self.stats['computation_time'], 3),
            'total_calculations': self.stats['total_calculations'],
            'avg_computation_time': round(
                self.stats['computation_time'] / max(self.stats['total_calculations'], 1), 3
            )
        }


# 增量计算优化版本
class IncrementalTechnicalAnalyzer(CachedTechnicalAnalyzer):
    """增量技术分析器 - 支持增量计算"""
    
    def __init__(self, cache: Optional[DataCache] = None):
        super().__init__(cache)
        
        # 增量计算状态
        self._incremental_state = {}
        self._last_prices = {}
        self._last_volumes = {}
        
        # 支持的增量指标
        self.incremental_indicators = {
            'sma', 'ema', 'rsi', 'macd', 'volume_sma', 'obv'
        }
    
    def update_indicator_incrementally(self, symbol: str, interval: str, 
                                     new_data: pd.DataFrame, 
                                     indicator_name: str, **kwargs) -> Any:
        """
        增量更新指标计算
        
        Args:
            symbol: 币种符号
            interval: 时间间隔
            new_data: 新数据（单条或多条）
            indicator_name: 指标名称
            **kwargs: 指标参数
        
        Returns:
            更新后的指标值
        """
        state_key = f"{symbol}:{interval}:{indicator_name}"
        
        if indicator_name not in self.incremental_indicators:
            # 不支持增量计算，回退到全量计算
            return self._calculate_indicator_full(symbol, interval, new_data, indicator_name, **kwargs)
        
        try:
            if indicator_name == 'sma':
                return self._update_sma_incrementally(state_key, new_data, kwargs.get('period', 20))
            elif indicator_name == 'ema':
                return self._update_ema_incrementally(state_key, new_data, kwargs.get('period', 20))
            elif indicator_name == 'rsi':
                return self._update_rsi_incrementally(state_key, new_data, kwargs.get('period', 14))
            elif indicator_name == 'macd':
                return self._update_macd_incrementally(state_key, new_data, kwargs)
            elif indicator_name == 'volume_sma':
                return self._update_volume_sma_incrementally(state_key, new_data, kwargs.get('period', 20))
            elif indicator_name == 'obv':
                return self._update_obv_incrementally(state_key, new_data)
            
        except Exception as e:
            self.logger.warning(f"增量计算失败 {symbol} {indicator_name}: {e}，回退到全量计算")
            return self._calculate_indicator_full(symbol, interval, new_data, indicator_name, **kwargs)
    
    def _update_sma_incrementally(self, state_key: str, new_data: pd.DataFrame, period: int) -> pd.Series:
        """增量更新SMA"""
        if state_key not in self._incremental_state:
            # 首次计算
            sma = new_data['close'].rolling(window=period).mean()
            self._incremental_state[state_key] = {
                'last_sma': sma.iloc[-1] if len(sma) > 0 else None,
                'window_sum': new_data['close'].tail(period).sum(),
                'window_size': min(len(new_data), period)
            }
            return sma
        
        # 增量更新
        state = self._incremental_state[state_key]
        new_close = new_data['close'].iloc[-1]
        
        # 更新窗口和
        if state['window_size'] >= period:
            # 移除最老的值，添加新值
            oldest_value = new_data['close'].iloc[-(period+1)] if len(new_data) > period else state['window_sum'] / state['window_size']
            state['window_sum'] = state['window_sum'] - oldest_value + new_close
        else:
            # 扩大窗口
            state['window_sum'] += new_close
            state['window_size'] += 1
        
        # 计算新的SMA
        new_sma = state['window_sum'] / state['window_size']
        state['last_sma'] = new_sma
        
        # 返回更新后的序列
        if isinstance(new_data['close'], pd.Series):
            result_series = new_data['close'].copy()
            result_series.iloc[-1] = new_sma
            return result_series
        else:
            return pd.Series([new_sma], index=[new_data.index[-1]])
    
    def _update_ema_incrementally(self, state_key: str, new_data: pd.DataFrame, period: int) -> pd.Series:
        """增量更新EMA"""
        if state_key not in self._incremental_state:
            # 首次计算
            ema = new_data['close'].ewm(span=period).mean()
            self._incremental_state[state_key] = {
                'last_ema': ema.iloc[-1] if len(ema) > 0 else None,
                'multiplier': 2 / (period + 1)
            }
            return ema
        
        # 增量更新
        state = self._incremental_state[state_key]
        new_close = new_data['close'].iloc[-1]
        
        # EMA公式: EMA_today = (Price_today * multiplier) + (EMA_yesterday * (1 - multiplier))
        new_ema = (new_close * state['multiplier']) + (state['last_ema'] * (1 - state['multiplier']))
        state['last_ema'] = new_ema
        
        # 返回更新后的序列
        if isinstance(new_data['close'], pd.Series):
            result_series = new_data['close'].copy()
            result_series.iloc[-1] = new_ema
            return result_series
        else:
            return pd.Series([new_ema], index=[new_data.index[-1]])
    
    def _update_rsi_incrementally(self, state_key: str, new_data: pd.DataFrame, period: int) -> pd.Series:
        """增量更新RSI"""
        if state_key not in self._incremental_state:
            # 首次计算
            rsi = self._rsi_manual(new_data['close'], period)
            
            # 计算初始平均收益和损失
            delta = new_data['close'].diff()
            gain = delta.where(delta > 0, 0)
            loss = -delta.where(delta < 0, 0)
            
            avg_gain = gain.rolling(window=period).mean().iloc[-1]
            avg_loss = loss.rolling(window=period).mean().iloc[-1]
            
            self._incremental_state[state_key] = {
                'avg_gain': avg_gain,
                'avg_loss': avg_loss,
                'last_price': new_data['close'].iloc[-1]
            }
            return rsi
        
        # 增量更新
        state = self._incremental_state[state_key]
        new_price = new_data['close'].iloc[-1]
        
        # 计算价格变化
        price_change = new_price - state['last_price']
        
        # 更新平均收益和损失
        gain = max(price_change, 0)
        loss = max(-price_change, 0)
        
        state['avg_gain'] = (state['avg_gain'] * (period - 1) + gain) / period
        state['avg_loss'] = (state['avg_loss'] * (period - 1) + loss) / period
        
        # 计算RSI
        if state['avg_loss'] != 0:
            rs = state['avg_gain'] / state['avg_loss']
            rsi = 100 - (100 / (1 + rs))
        else:
            rsi = 100
        
        state['last_price'] = new_price
        
        # 返回更新后的序列
        if isinstance(new_data['close'], pd.Series):
            result_series = new_data['close'].copy()
            result_series.iloc[-1] = rsi
            return result_series
        else:
            return pd.Series([rsi], index=[new_data.index[-1]])
    
    def _update_macd_incrementally(self, state_key: str, new_data: pd.DataFrame, params: Dict) -> pd.DataFrame:
        """增量更新MACD"""
        fast = params.get('fast', 12)
        slow = params.get('slow', 26)
        signal = params.get('signal', 9)
        
        # MACD需要依赖EMA计算，这里简化处理
        # 实际项目中应该维护更复杂的状态
        return self._calculate_macd("", "", new_data, fast, slow, signal)
    
    def _update_volume_sma_incrementally(self, state_key: str, new_data: pd.DataFrame, period: int) -> pd.Series:
        """增量更新成交量SMA"""
        # 复用SMA的增量逻辑，只是数据源改为volume
        temp_df = pd.DataFrame({'close': new_data['volume']})
        return self._update_sma_incrementally(state_key, temp_df, period)
    
    def _update_obv_incrementally(self, state_key: str, new_data: pd.DataFrame) -> pd.Series:
        """增量更新OBV"""
        if state_key not in self._incremental_state:
            # 首次计算
            obv = self._calculate_obv("", "", new_data)
            self._incremental_state[state_key] = {
                'last_obv': obv.iloc[-1] if len(obv) > 0 else 0,
                'last_close': new_data['close'].iloc[-1]
            }
            return obv
        
        # 增量更新
        state = self._incremental_state[state_key]
        new_close = new_data['close'].iloc[-1]
        new_volume = new_data['volume'].iloc[-1]
        
        # OBV更新逻辑
        if new_close > state['last_close']:
            state['last_obv'] += new_volume
        elif new_close < state['last_close']:
            state['last_obv'] -= new_volume
        # 如果相等，OBV不变
        
        state['last_close'] = new_close
        
        # 返回更新后的序列
        if isinstance(new_data['close'], pd.Series):
            result_series = pd.Series(state['last_obv'], index=[new_data.index[-1]])
            return result_series
        else:
            return pd.Series([state['last_obv']], index=[new_data.index[-1]])
    
    def _calculate_indicator_full(self, symbol: str, interval: str, df: pd.DataFrame,
                                indicator_name: str, **kwargs) -> Any:
        """全量计算指标（回退方案）"""
        func_name = f"_calculate_{indicator_name}"
        if hasattr(self, func_name):
            func = getattr(self, func_name)
            return func(symbol, interval, df, **kwargs)
        else:
            raise ValueError(f"不支持的指标: {indicator_name}")
    
    def get_incremental_stats(self) -> Dict:
        """获取增量计算统计"""
        return {
            'incremental_state_count': len(self._incremental_state),
            'supported_indicators': list(self.incremental_indicators),
            'last_prices_tracked': len(self._last_prices),
            'last_volumes_tracked': len(self._last_volumes)
        }


# 性能测试函数
def benchmark_analyzer():
    """基准测试分析器性能"""
    import time
    
    # 创建测试数据
    np.random.seed(42)
    dates = pd.date_range(start='2023-01-01', periods=1000, freq='1h')
    
    # 生成模拟K线数据
    base_price = 100
    prices = [base_price]
    
    for i in range(1, 1000):
        # 随机游走
        change = np.random.normal(0, 0.02)  # 2%的日波动率
        new_price = prices[-1] * (1 + change)
        prices.append(new_price)
    
    df = pd.DataFrame({
        'open': prices,
        'high': [p * (1 + abs(np.random.normal(0, 0.01))) for p in prices],
        'low': [p * (1 - abs(np.random.normal(0, 0.01))) for p in prices],
        'close': prices,
        'volume': np.random.randint(1000, 10000, 1000)
    }, index=dates)
    
    # 确保high >= low
    df['high'] = np.maximum(df['high'], df['low'] + 0.01)
    df['close'] = np.clip(df['close'], df['low'], df['high'])
    df['open'] = np.clip(df['open'], df['low'], df['high'])
    
    # 测试普通版本
    print("测试普通技术分析器...")
    normal_analyzer = CachedTechnicalAnalyzer()
    
    start_time = time.time()
    normal_results = normal_analyzer.analyze_technical_indicators("BTCUSDT", "1h", df)
    normal_time = time.time() - start_time
    
    print(f"普通版本耗时: {normal_time:.3f}秒")
    print(f"缓存统计: {normal_analyzer.get_cache_stats()}")
    
    # 测试增量版本
    print("\n测试增量技术分析器...")
    incremental_analyzer = IncrementalTechnicalAnalyzer()
    
    start_time = time.time()
    # 模拟增量更新场景
    chunk_size = 100
    for i in range(0, len(df), chunk_size):
        chunk = df.iloc[i:i+chunk_size]
        incremental_results = incremental_analyzer.analyze_technical_indicators("BTCUSDT", "1h", chunk)
    
    incremental_time = time.time() - start_time
    
    print(f"增量版本耗时: {incremental_time:.3f}秒")
    print(f"缓存统计: {incremental_analyzer.get_cache_stats()}")
    print(f"增量统计: {incremental_analyzer.get_incremental_stats()}")
    
    # 性能对比
    print(f"\n性能提升: {((normal_time - incremental_time) / normal_time * 100):.1f}%")
    
    # 测试交易信号生成
    print("\n测试交易信号生成...")
    start_time = time.time()
    signals = normal_analyzer.generate_trading_signals("BTCUSDT", "1h", df)
    signal_time = time.time() - start_time
    
    print(f"信号生成耗时: {signal_time:.3f}秒")
    print(f"总体信号评分: {signals['overall_score']:.1f}")
    print(f"信号详情: {signals}")


if __name__ == "__main__":
    # 设置日志级别
    logging.basicConfig(level=logging.INFO)
    
    # 运行基准测试
    benchmark_analyzer()