"""
高级评分系统 - 多维度智能评分
整合技术面、基本面、市场情绪、机器学习预测
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Callable, Dict, List, Optional

import numpy as np
import pandas as pd

try:
    from .candlestick_patterns import CandlestickPatternRecognizer
    from .technical_analyzer import TechnicalAnalyzer
except ImportError:
    from candlestick_patterns import CandlestickPatternRecognizer
    from technical_analyzer import TechnicalAnalyzer


def smooth_and_normalize(series: pd.Series,
                         ema_span: int = 3,
                         z_window: int = 20,
                         clip_value: float = 3.0) -> pd.Series:
    """
    对指标序列做 EWM 平滑 + rolling z-score，抑制噪声并限定极值。
    """
    if series is None or series.empty:
        return series

    ema = series.ewm(span=ema_span, adjust=False).mean()
    rolling_mean = ema.rolling(window=z_window, min_periods=1).mean()
    rolling_std = ema.rolling(window=z_window, min_periods=1).std(ddof=0)
    rolling_std = rolling_std.replace(0, np.nan)
    zscore = (ema - rolling_mean) / rolling_std
    zscore = zscore.replace([np.inf, -np.inf], np.nan).fillna(0.0)
    return zscore.clip(-clip_value, clip_value)


class MultiTimeframeFeatureSynthesizer:
    """
    将多周期指标统一平滑、标准化，再按权重合成。
    indicator_specs: {
        'rsi': {'series_fn': Callable[[pd.DataFrame], pd.Series], 'ema_span': 3, 'z_window': 20}
    }
    """

    def __init__(self, tf_weights: Optional[Dict[str, float]] = None):
        self.tf_weights = tf_weights or {'1h': 0.3, '4h': 0.3, '1d': 0.4}

    def compute(self,
                data_by_tf: Dict[str, pd.DataFrame],
                indicator_specs: Dict[str, Dict[str, Callable]]) -> Dict[str, Dict]:
        per_tf: Dict[str, Dict[str, float]] = {}

        for tf, df in data_by_tf.items():
            feats: Dict[str, float] = {}
            if df is None or not isinstance(df, pd.DataFrame) or df.empty:
                per_tf[tf] = feats
                continue

            for name, spec in indicator_specs.items():
                series_fn: Callable[[pd.DataFrame], Optional[pd.Series]] = spec['series_fn']
                series = series_fn(df)
                if series is None or series.empty:
                    continue

                smoothed = smooth_and_normalize(
                    series,
                    ema_span=spec.get('ema_span', 3),
                    z_window=spec.get('z_window', 20),
                    clip_value=spec.get('clip', 3.0)
                )
                if smoothed.empty:
                    continue
                feats[name] = float(smoothed.iloc[-1])

            per_tf[tf] = feats

        combined: Dict[str, float] = {}
        for name in indicator_specs.keys():
            weighted_sum = 0.0
            total_weight = 0.0
            for tf, feats in per_tf.items():
                if name in feats:
                    weight = self.tf_weights.get(tf, 0.0)
                    weighted_sum += feats[name] * weight
                    total_weight += weight
            combined[name] = weighted_sum / total_weight if total_weight else 0.0

        return {'per_tf': per_tf, 'combined': combined}


class AdvancedScoringEngine:
    """高级评分引擎"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.pattern_recognizer = CandlestickPatternRecognizer()  # K线形态识别器
        self.tech_analyzer = TechnicalAnalyzer()
        self.tf_weights = {'1h': 0.3, '4h': 0.3, '1d': 0.4}
        self.multi_tf_builder = MultiTimeframeFeatureSynthesizer(self.tf_weights)
        self.last_indicator_snapshot: Dict[str, Dict] = {'per_tf': {}, 'combined': {}}
        
        # 评分权重配置（可动态调整）
        self.weights = {
            'technical': 0.30,      # 技术面权重
            'momentum': 0.25,       # 动量权重
            'volume': 0.15,         # 成交量权重
            'volatility': 0.10,     # 波动性权重
            'trend_strength': 0.15, # 趋势强度权重
            'pattern': 0.05         # K线形态权重
        }
        
    def calculate_comprehensive_score(self, 
                                     symbol: str,
                                     klines_1h: pd.DataFrame,
                                     klines_4h: pd.DataFrame, 
                                     klines_1d: pd.DataFrame,
                                     tech_1h: Dict,
                                     tech_4h: Dict,
                                     tech_1d: Dict,
                                     ticker_24h: Dict) -> Dict:
        """
        计算综合评分
        
        Returns:
            {
                'potential_score': 0-100,  # 上涨潜力
                'risk_score': 0-100,       # 风险评分
                'confidence': 0-100,       # 信号置信度
                'breakdown': {...}         # 各维度得分明细
            }
        """
        try:
            # 统一构建多周期指标快照，便于调试和后续指标扩展
            self.last_indicator_snapshot = self.multi_tf_builder.compute(
                {
                    '1h': klines_1h,
                    '4h': klines_4h,
                    '1d': klines_1d
                },
                self._default_indicator_specs()
            )
            
            # 1. 技术面评分
            technical_score = self._score_technical_indicators(
                tech_1h, tech_4h, tech_1d
            )
            
            # 2. 动量评分
            momentum_score = self._score_momentum(
                klines_1h, klines_4h, klines_1d
            )
            
            # 3. 成交量评分
            volume_score = self._score_volume(
                klines_1d, ticker_24h
            )
            
            # 4. 趋势强度评分
            trend_score = self._score_trend_strength(
                tech_1h, tech_4h, tech_1d, klines_1d
            )
            
            # 5. 波动性评分（低波动更好）
            volatility_score = self._score_volatility(
                klines_1d, tech_1d
            )
            
            # 6. 多周期一致性评分
            consistency_score = self._score_multi_timeframe_consistency(
                tech_1h, tech_4h, tech_1d
            )
            
            # 7. K线形态评分
            pattern_score = self._score_candlestick_patterns(
                klines_1d
            )
            
            # 综合计算潜力评分
            potential_score = (
                technical_score * self.weights['technical'] +
                momentum_score * self.weights['momentum'] +
                volume_score * self.weights['volume'] +
                trend_score * self.weights['trend_strength'] +
                volatility_score * self.weights['volatility'] +
                pattern_score * self.weights['pattern']
            )
            
            # 一致性加成（最多+15分）
            potential_score += consistency_score * 0.15
            
            # 计算风险评分
            risk_score = self._calculate_risk_score(
                klines_1d, tech_1h, tech_1d, ticker_24h
            )
            
            # 计算信号置信度
            confidence = self._calculate_confidence(
                technical_score, momentum_score, volume_score,
                trend_score, consistency_score, pattern_score
            )
            
            # 限制范围
            potential_score = max(0, min(100, potential_score))
            risk_score = max(0, min(100, risk_score))
            confidence = max(0, min(100, confidence))
            
            return {
                'potential_score': round(potential_score, 2),
                'risk_score': round(risk_score, 2),
                'confidence': round(confidence, 2),
                'breakdown': {
                    'technical': round(technical_score, 2),
                    'momentum': round(momentum_score, 2),
                    'volume': round(volume_score, 2),
                    'trend': round(trend_score, 2),
                    'volatility': round(volatility_score, 2),
                    'consistency': round(consistency_score, 2),
                    'pattern': round(pattern_score, 2)
                },
                'recommendation': self._generate_recommendation(
                    potential_score, risk_score, confidence
                )
            }
            
        except Exception as e:
            self.logger.error(f"{symbol} 综合评分失败: {e}")
            return self._default_scores()
    
    def _score_technical_indicators(self, tech_1h: Dict, tech_4h: Dict, tech_1d: Dict) -> float:
        """技术指标评分 (0-100)"""
        score = 0.0
        
        # RSI评分 (30分)
        rsi_info = tech_1d.get('rsi', {})
        rsi = float(rsi_info.get('value', 50) if isinstance(rsi_info, dict) else 50)
        
        if 20 <= rsi <= 30:
            score += 30  # 超卖反弹区
        elif 30 < rsi <= 45:
            score += 25  # 健康买入区
        elif 45 < rsi <= 55:
            score += 20  # 中性区
        elif 55 < rsi <= 65:
            score += 15  # 强势区
        elif 65 < rsi <= 75:
            score += 10  # 超买预警
        else:
            score += 5   # 极端区域
        
        # MACD评分 (30分)
        macd_info = tech_1d.get('macd', {})
        if isinstance(macd_info, dict):
            signal = macd_info.get('signal', 'neutral')
            if signal == 'bullish':
                score += 30
            elif signal == 'neutral':
                score += 15
        
        # 布林带位置评分 (20分)
        bb_info = tech_1d.get('bollinger', {})
        if isinstance(bb_info, dict):
            pband = bb_info.get('pband', 0.5)
            if 0.1 <= pband <= 0.3:
                score += 20  # 下轨反弹区
            elif 0.3 < pband <= 0.5:
                score += 15  # 中下区
            elif 0.5 < pband <= 0.7:
                score += 10  # 中上区
        
        # KDJ评分 (20分)
        kdj_info = tech_1d.get('kdj', {})
        if isinstance(kdj_info, dict):
            k = kdj_info.get('k', 50)
            d = kdj_info.get('d', 50)
            if k < 20 and d < 20:
                score += 20  # 超卖
            elif k > d and k < 80:
                score += 15  # 金叉
        
        return score
    
    def _score_momentum(self, klines_1h: pd.DataFrame, 
                       klines_4h: pd.DataFrame,
                       klines_1d: pd.DataFrame) -> float:
        """动量评分 (0-100)"""
        if klines_1d is None or klines_1d.empty:  # 添加空值检查
            return 0.0
        score = 0.0
        
        try:
            # 短期动量 (1-3天) - 40分
            if len(klines_1d) >= 3:
                returns_3d = ((klines_1d['close'].iloc[-1] / 
                              klines_1d['close'].iloc[-3]) - 1) * 100
                if returns_3d > 10:
                    score += 40
                elif returns_3d > 5:
                    score += 30
                elif returns_3d > 2:
                    score += 20
                elif returns_3d > 0:
                    score += 10
            
            # 中期动量 (7天) - 30分
            if len(klines_1d) >= 7:
                returns_7d = ((klines_1d['close'].iloc[-1] / 
                              klines_1d['close'].iloc[-7]) - 1) * 100
                if returns_7d > 20:
                    score += 30
                elif returns_7d > 10:
                    score += 20
                elif returns_7d > 5:
                    score += 10
            
            # 加速度评分 (30分) - 动量是否在加速
            if len(klines_1d) >= 7:
                recent_momentum = ((klines_1d['close'].iloc[-1] / 
                                   klines_1d['close'].iloc[-3]) - 1) * 100
                older_momentum = ((klines_1d['close'].iloc[-3] / 
                                  klines_1d['close'].iloc[-7]) - 1) * 100
                
                if recent_momentum > older_momentum and recent_momentum > 0:
                    score += 30  # 动量加速
                elif recent_momentum > 0:
                    score += 15  # 正动量
        
        except Exception as e:
            self.logger.debug(f"动量评分异常: {e}")
        
        return score
    
    def _score_volume(self, klines_1d: pd.DataFrame, ticker_24h: Dict) -> float:
        """成交量评分 (0-100)"""
        if klines_1d is None or klines_1d.empty:  # 添加空值检查
            return 0.0
        score = 0.0
        
        try:
            current_volume = float(ticker_24h.get('quoteVolume', 0))
            
            if len(klines_1d) >= 20:
                # 与20日均量对比 (50分)
                avg_volume_20 = klines_1d['volume'].tail(20).mean()
                if current_volume > avg_volume_20 * 2.0:
                    score += 50  # 巨量
                elif current_volume > avg_volume_20 * 1.5:
                    score += 40  # 放量
                elif current_volume > avg_volume_20 * 1.2:
                    score += 30  # 温和放量
                elif current_volume > avg_volume_20:
                    score += 20  # 略微放量
                
                # 成交量趋势 (30分)
                recent_avg = klines_1d['volume'].tail(5).mean()
                older_avg = klines_1d['volume'].tail(20).head(15).mean()
                if recent_avg > older_avg * 1.3:
                    score += 30  # 成交量递增
                elif recent_avg > older_avg:
                    score += 15
                
                # 价量配合 (20分)
                price_change = ((klines_1d['close'].iloc[-1] / 
                                klines_1d['close'].iloc[-2]) - 1) * 100
                volume_change = ((klines_1d['volume'].iloc[-1] / 
                                 klines_1d['volume'].iloc[-2]) - 1) * 100
                
                if price_change > 0 and volume_change > 0:
                    score += 20  # 量价齐升
                elif price_change > 0:
                    score += 10  # 价涨量平
        
        except Exception as e:
            self.logger.debug(f"成交量评分异常: {e}")
        
        return score
    
    def _score_trend_strength(self, tech_1h: Dict, tech_4h: Dict, 
                             tech_1d: Dict, klines_1d: pd.DataFrame) -> float:
        """趋势强度评分 (0-100)"""
        if klines_1d is None or klines_1d.empty:  # 添加空值检查
            return 0.0
        score = 0.0
        
        try:
            # ADX趋势强度 (40分)
            adx_info = tech_1d.get('adx', {})
            if isinstance(adx_info, dict):
                adx = adx_info.get('value', 0)
                if adx > 40:
                    score += 40  # 强趋势
                elif adx > 25:
                    score += 30  # 中等趋势
                elif adx > 20:
                    score += 20  # 弱趋势
            
            # 均线排列 (30分)
            ma_alignment = 0
            close = klines_1d['close'].iloc[-1]
            
            # 检查MA7 < MA25 < MA99的多头排列
            ma7_info = tech_1d.get('MA7', 0)
            ma25_info = tech_1d.get('MA25', 0)
            ma99_info = tech_1d.get('MA99', 0)
            
            if close > ma7_info > ma25_info > ma99_info:
                score += 30  # 完美多头排列
            elif close > ma7_info and close > ma25_info:
                score += 20  # 部分多头排列
            elif close > ma7_info:
                score += 10
            
            # 趋势持续性 (30分)
            if len(klines_1d) >= 10:
                up_days = sum(1 for i in range(1, 10) 
                             if klines_1d['close'].iloc[-i] > klines_1d['close'].iloc[-i-1])
                score += (up_days / 10) * 30
        
        except Exception as e:
            self.logger.debug(f"趋势强度评分异常: {e}")
        
        return score
    
    def _score_volatility(self, klines_1d: pd.DataFrame, tech_1d: Dict) -> float:
        """波动性评分 (0-100) - 低波动得高分"""
        if klines_1d is None or klines_1d.empty:  # 添加空值检查
            return 0.0
        score = 100.0  # 从满分开始扣分
        
        try:
            # ATR波动率
            atr_info = tech_1d.get('atr', {})
            if isinstance(atr_info, dict):
                atr_percent = atr_info.get('percent', 0)
                if atr_percent > 15:
                    score -= 50  # 极高波动
                elif atr_percent > 10:
                    score -= 30  # 高波动
                elif atr_percent > 7:
                    score -= 15  # 中等波动
                elif atr_percent > 5:
                    score -= 5   # 低波动
            
            # 价格振幅
            if len(klines_1d) >= 5:
                recent_range = []
                for i in range(1, 6):
                    high = klines_1d['high'].iloc[-i]
                    low = klines_1d['low'].iloc[-i]
                    close = klines_1d['close'].iloc[-i]
                    range_pct = ((high - low) / close) * 100
                    recent_range.append(range_pct)
                
                avg_range = np.mean(recent_range)
                if avg_range > 10:
                    score -= 30
                elif avg_range > 7:
                    score -= 20
                elif avg_range > 5:
                    score -= 10
        
        except Exception as e:
            self.logger.debug(f"波动性评分异常: {e}")
        
        return max(0, score)
    
    def _score_multi_timeframe_consistency(self, tech_1h: Dict, 
                                          tech_4h: Dict, tech_1d: Dict) -> float:
        """多周期一致性评分 (0-100)"""
        score = 0.0
        
        # 趋势一致性 (40分)
        trends = []
        for tech in [tech_1h, tech_4h, tech_1d]:
            trend = tech.get('trend', '震荡')
            if '上涨' in trend:
                trends.append('up')
            elif '下跌' in trend:
                trends.append('down')
            else:
                trends.append('neutral')
        
        up_count = trends.count('up')
        if up_count == 3:
            score += 40  # 三周期共振
        elif up_count == 2:
            score += 25  # 两周期一致
        elif up_count == 1:
            score += 10
        
        # MACD信号一致性 (30分)
        macd_signals = []
        for tech in [tech_1h, tech_4h, tech_1d]:
            macd_info = tech.get('macd', {})
            if isinstance(macd_info, dict):
                signal = macd_info.get('signal', 'neutral')
                macd_signals.append(signal)
        
        bullish_count = macd_signals.count('bullish')
        if bullish_count == 3:
            score += 30
        elif bullish_count == 2:
            score += 20
        elif bullish_count == 1:
            score += 10
        
        # RSI一致性 (30分)
        rsi_values = []
        for tech in [tech_1h, tech_4h, tech_1d]:
            rsi_info = tech.get('rsi', {})
            if isinstance(rsi_info, dict):
                rsi = rsi_info.get('value', 50)
                rsi_values.append(rsi)
        
        if len(rsi_values) == 3:
            # 所有RSI都在健康区间
            if all(30 <= r <= 70 for r in rsi_values):
                score += 30
            elif all(r < 70 for r in rsi_values):
                score += 15
        
        return score
    
    def _score_candlestick_patterns(self, klines_1d: pd.DataFrame) -> float:
        """K线形态评分 (0-100)"""
        if klines_1d is None or klines_1d.empty:  # 添加空值检查
            return 50.0  # 返回中性分数
        score = 50.0  # 基础分
        
        try:
            # 分析K线形态
            patterns = self.pattern_recognizer.recognize_patterns(klines_1d)
            
            if not patterns:
                return score
            
            summary = self.pattern_recognizer.get_pattern_summary(patterns)
            bullish_count = summary['bullish']
            bearish_count = summary['bearish']
            
            # 根据形态数量和强度调整评分
            if bullish_count > 0:
                bullish_patterns = [p for p in patterns if p['signal'] == 'bullish']
                max_strength = max([p['strength'] for p in bullish_patterns], default=50)
                
                # 基于最强形态强度的调整
                if max_strength >= 85:
                    score += 40
                elif max_strength >= 75:
                    score += 30
                elif max_strength >= 65:
                    score += 20
                else:
                    score += 10
                
                # 多形态叠加加成
                if bullish_count >= 3:
                    score += 10
                elif bullish_count >= 2:
                    score += 5
            
            # 看跌形态扣分
            if bearish_count > 0:
                bearish_patterns = [p for p in patterns if p['signal'] == 'bearish']
                max_strength = max([p['strength'] for p in bearish_patterns], default=50)
                
                if max_strength >= 85:
                    score -= 40
                elif max_strength >= 75:
                    score -= 30
                elif max_strength >= 65:
                    score -= 20
                else:
                    score -= 10
                
                if bearish_count >= 3:
                    score -= 10
                elif bearish_count >= 2:
                    score -= 5
            
            # 形态一致性加成
            if bullish_count > 0 and bearish_count == 0:
                score += 10
            elif bearish_count > 0 and bullish_count == 0:
                score -= 10
            
        except Exception as e:
            self.logger.debug(f"K线形态评分异常: {e}")
        
        return max(0, min(100, score))
    
    def _calculate_risk_score(self, klines_1d: pd.DataFrame, 
                             tech_1h: Dict, tech_1d: Dict, 
                             ticker_24h: Dict) -> float:
        """风险评分 (0-100) - 分数越高风险越大"""
        if klines_1d is None or klines_1d.empty:  # 添加空值检查
            return 50.0 # 返回中性风险
        risk = 0.0
        
        try:
            # 1. RSI超买风险 (25分)
            rsi_info = tech_1h.get('rsi', {})
            rsi = float(rsi_info.get('value', 50) if isinstance(rsi_info, dict) else 50)
            if rsi > 85:
                risk += 25
            elif rsi > 75:
                risk += 20
            elif rsi > 70:
                risk += 15
            elif rsi < 15:
                risk += 20  # 超卖也有风险
            
            # 2. 波动率风险 (25分)
            atr_info = tech_1d.get('atr', {})
            if isinstance(atr_info, dict):
                atr_percent = atr_info.get('percent', 0)
                if atr_percent > 15:
                    risk += 25
                elif atr_percent > 10:
                    risk += 20
                elif atr_percent > 7:
                    risk += 15
            
            # 3. 连涨风险 (20分)
            if len(klines_1d) >= 8:
                consecutive_up = 0
                for i in range(len(klines_1d) - 1, max(0, len(klines_1d) - 8), -1):
                    if klines_1d['close'].iloc[i] > klines_1d['close'].iloc[i - 1]:
                        consecutive_up += 1
                    else:
                        break
                
                if consecutive_up >= 7:
                    risk += 20
                elif consecutive_up >= 5:
                    risk += 15
                elif consecutive_up >= 3:
                    risk += 10
            
            # 4. 价格偏离风险 (15分)
            close = klines_1d['close'].iloc[-1]
            ma99 = tech_1d.get('MA99', close)
            if ma99 > 0:
                deviation = abs((close - ma99) / ma99) * 100
                if deviation > 30:
                    risk += 15
                elif deviation > 20:
                    risk += 10
                elif deviation > 15:
                    risk += 5
            
            # 5. 成交量萎缩风险 (15分)
            if len(klines_1d) >= 20:
                avg_volume = klines_1d['volume'].tail(20).mean()
                current_volume = klines_1d['volume'].iloc[-1]
                if current_volume < avg_volume * 0.5:
                    risk += 15
                elif current_volume < avg_volume * 0.7:
                    risk += 10
        
        except Exception as e:
            self.logger.debug(f"风险评分异常: {e}")
        
        return risk
    
    def _calculate_confidence(self, technical: float, momentum: float,
                             volume: float, trend: float, consistency: float,
                             pattern: float) -> float:
        """计算信号置信度"""
        # 各指标的标准差越小，置信度越高
        scores = [technical, momentum, volume, trend, consistency, pattern]
        avg_score = np.mean(scores)
        std_score = np.std(scores)
        
        # 基础置信度
        confidence = avg_score
        
        # 一致性加成
        if std_score < 10:
            confidence += 20  # 非常一致
        elif std_score < 20:
            confidence += 10  # 较一致
        
        # 多周期一致性加成
        if consistency > 70:
            confidence += 10
        
        # K线形态加成
        if pattern > 70:
            confidence += 5  # 强烈形态信号
        elif pattern < 30:
            confidence -= 5  # 负面形态信号
        
        return min(100, confidence)
    
    def _generate_recommendation(self, potential: float, risk: float, confidence: float) -> str:
        """生成交易建议"""
        if potential >= 75 and risk <= 30 and confidence >= 70:
            return "强烈推荐"
        elif potential >= 65 and risk <= 40 and confidence >= 60:
            return "推荐"
        elif potential >= 55 and risk <= 50:
            return "谨慎关注"
        elif risk > 70:
            return "高风险"
        else:
            return "观望"
    
    def _default_indicator_specs(self) -> Dict[str, Dict[str, Callable]]:
        """
        定义用于多周期合成的指标集合。
        返回值中的 series_fn 负责从 DataFrame 中返回 Series。
        """
        return {
            'rsi': {
                'series_fn': lambda df: self.tech_analyzer.calculate_rsi(df['close']),
                'ema_span': 4,
                'z_window': 21
            },
            'macd_hist': {
                'series_fn': lambda df: self.tech_analyzer.calculate_macd(df['close'])['MACD_hist'],
                'ema_span': 3,
                'z_window': 21
            },
            'atr_percent': {
                'series_fn': lambda df: (
                    self.tech_analyzer.calculate_atr(df['high'], df['low'], df['close']) /
                    df['close']
                ) * 100,
                'ema_span': 5,
                'z_window': 34,
                'clip': 4.0
            },
            'bollinger_pband': {
                'series_fn': lambda df: self.tech_analyzer.calculate_bollinger_bands(df['close'])['BB_pband'],
                'ema_span': 3
            },
            'volume_z': {
                'series_fn': lambda df: pd.Series(df['volume']).astype(float),
                'ema_span': 2,
                'z_window': 34
            },
            'ema_slope': {
                'series_fn': lambda df: df['close'].ewm(span=8, adjust=False).mean().diff(),
                'ema_span': 2,
                'z_window': 21
            }
        }
    
    def _default_scores(self) -> Dict:
        """返回默认评分"""
        return {
            'potential_score': 50.0,
            'risk_score': 50.0,
            'confidence': 30.0,
            'breakdown': {
                'technical': 50.0,
                'momentum': 50.0,
                'volume': 50.0,
                'trend': 50.0,
                'volatility': 50.0,
                'consistency': 30.0,
                'pattern': 50.0
            },
            'recommendation': '数据不足'
        }
    
    def get_pattern_details(self, klines_1d: pd.DataFrame) -> Dict:
        """获取K线形态详情"""
        try:
            patterns = self.pattern_recognizer.recognize_patterns(klines_1d)
            summary = self.pattern_recognizer.get_pattern_summary(patterns)
            return {
                'patterns': patterns,
                'summary': summary
            }
        except Exception as e:
            self.logger.error(f"获取K线形态详情失败: {e}")
            return {'patterns': [], 'summary': {}}
