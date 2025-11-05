"""
市场情绪分析模块
包含恐惧贪婪指数、多空比分析、资金流向、市场强度等
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional
import logging
from datetime import datetime, timedelta
from dataclasses import dataclass
from enum import Enum


class SentimentLevel(Enum):
    """情绪等级"""
    EXTREME_FEAR = "极度恐惧"
    FEAR = "恐惧"
    NEUTRAL = "中性"
    GREED = "贪婪"
    EXTREME_GREED = "极度贪婪"


class MarketPhase(Enum):
    """市场阶段"""
    ACCUMULATION = "吸筹期"  # 价格低位，交易量增加
    MARKUP = "拉升期"  # 价格上涨，交易量放大
    DISTRIBUTION = "派发期"  # 价格高位，交易量增加
    MARKDOWN = "下跌期"  # 价格下跌，交易量放大


@dataclass
class SentimentIndicator:
    """情绪指标"""
    name: str
    value: float
    level: SentimentLevel
    description: str
    weight: float = 1.0  # 权重


class FearGreedIndex:
    """恐惧贪婪指数计算器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def calculate(self, data: pd.DataFrame, market_data: Optional[Dict] = None) -> Dict:
        """
        计算恐惧贪婪指数（0-100）
        
        组成部分：
        1. 价格动量（25%）
        2. 波动率（25%）
        3. 交易量（25%）
        4. 市场宽度（15%）
        5. 社交媒体/市场情绪（10%）- 如果有数据
        
        Args:
            data: K线数据
            market_data: 市场数据（可选）
            
        Returns:
            恐惧贪婪指数及详情
        """
        indicators = []
        
        # 1. 价格动量指标
        momentum_score = self._calculate_momentum_score(data)
        indicators.append(SentimentIndicator(
            name="价格动量",
            value=momentum_score,
            level=self._get_sentiment_level(momentum_score),
            description=f"基于价格变化趋势",
            weight=0.25
        ))
        
        # 2. 波动率指标
        volatility_score = self._calculate_volatility_score(data)
        indicators.append(SentimentIndicator(
            name="波动率",
            value=volatility_score,
            level=self._get_sentiment_level(volatility_score),
            description=f"市场波动程度",
            weight=0.25
        ))
        
        # 3. 交易量指标
        volume_score = self._calculate_volume_score(data)
        indicators.append(SentimentIndicator(
            name="交易量",
            value=volume_score,
            level=self._get_sentiment_level(volume_score),
            description=f"市场活跃度",
            weight=0.25
        ))
        
        # 4. 市场宽度（上涨/下跌比例）
        if market_data:
            breadth_score = self._calculate_market_breadth(market_data)
            indicators.append(SentimentIndicator(
                name="市场宽度",
                value=breadth_score,
                level=self._get_sentiment_level(breadth_score),
                description=f"上涨币种占比",
                weight=0.15
            ))
        else:
            # 基于单一币种的替代指标
            breadth_score = self._calculate_price_position(data)
            indicators.append(SentimentIndicator(
                name="价格位置",
                value=breadth_score,
                level=self._get_sentiment_level(breadth_score),
                description=f"相对历史价格位置",
                weight=0.15
            ))
        
        # 5. RSI作为情绪替代指标
        rsi_score = self._calculate_rsi_score(data)
        indicators.append(SentimentIndicator(
            name="RSI情绪",
            value=rsi_score,
            level=self._get_sentiment_level(rsi_score),
            description=f"超买超卖情况",
            weight=0.10
        ))
        
        # 计算加权平均
        total_weight = sum(ind.weight for ind in indicators)
        fear_greed_index = sum(ind.value * ind.weight for ind in indicators) / total_weight
        
        # 确定情绪等级
        sentiment_level = self._get_sentiment_level(fear_greed_index)
        
        return {
            'index': fear_greed_index,
            'level': sentiment_level.value,
            'indicators': [
                {
                    'name': ind.name,
                    'value': ind.value,
                    'level': ind.level.value,
                    'description': ind.description,
                    'weight': ind.weight
                }
                for ind in indicators
            ],
            'interpretation': self._interpret_index(fear_greed_index),
            'recommendation': self._get_recommendation(fear_greed_index),
            'timestamp': datetime.now()
        }
    
    def _calculate_momentum_score(self, data: pd.DataFrame, periods: List[int] = [5, 10, 20]) -> float:
        """计算价格动量评分"""
        close = data['close']
        
        scores = []
        for period in periods:
            if len(close) >= period:
                change = ((close.iloc[-1] - close.iloc[-period]) / close.iloc[-period]) * 100
                # 转换为0-100分数（±20%对应0-100）
                score = 50 + (change / 20) * 50
                score = max(0, min(100, score))  # 限制在0-100
                scores.append(score)
        
        return np.mean(scores) if scores else 50
    
    def _calculate_volatility_score(self, data: pd.DataFrame) -> float:
        """计算波动率评分"""
        if len(data) < 20:
            return 50
        
        returns = data['close'].pct_change().dropna()
        volatility = returns.std() * np.sqrt(365)  # 年化波动率
        
        # 低波动率（<0.5）= 恐惧（低分），高波动率（>2.0）= 贪婪（高分）
        if volatility < 0.5:
            score = 20 + volatility * 60
        elif volatility < 1.0:
            score = 50 + (volatility - 0.5) * 40
        elif volatility < 2.0:
            score = 70 + (volatility - 1.0) * 20
        else:
            score = 90
        
        return min(100, max(0, score))
    
    def _calculate_volume_score(self, data: pd.DataFrame) -> float:
        """计算交易量评分"""
        if len(data) < 20:
            return 50
        
        volume = data['volume']
        avg_volume = volume.rolling(window=20).mean()
        
        current_volume = volume.iloc[-1]
        avg_vol = avg_volume.iloc[-1]
        
        if avg_vol == 0:
            return 50
        
        volume_ratio = current_volume / avg_vol
        
        # 转换为0-100分数
        score = 50 + (volume_ratio - 1) * 25
        return min(100, max(0, score))
    
    def _calculate_market_breadth(self, market_data: Dict) -> float:
        """计算市场宽度评分"""
        gainers = market_data.get('gainers_count', 0)
        losers = market_data.get('losers_count', 0)
        
        if gainers + losers == 0:
            return 50
        
        # 上涨比例转换为0-100分数
        breadth_ratio = gainers / (gainers + losers)
        return breadth_ratio * 100
    
    def _calculate_price_position(self, data: pd.DataFrame) -> float:
        """计算价格在历史区间中的位置"""
        if len(data) < 20:
            return 50
        
        close = data['close']
        high_20 = close.rolling(window=20).max().iloc[-1]
        low_20 = close.rolling(window=20).min().iloc[-1]
        current = close.iloc[-1]
        
        if high_20 == low_20:
            return 50
        
        # 价格在区间中的位置（0-100）
        position = ((current - low_20) / (high_20 - low_20)) * 100
        return position
    
    def _calculate_rsi_score(self, data: pd.DataFrame) -> float:
        """计算RSI评分"""
        if len(data) < 14:
            return 50
        
        # 计算RSI
        close = data['close']
        delta = close.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        current_rsi = rsi.iloc[-1]
        
        if pd.isna(current_rsi):
            return 50
        
        # RSI直接对应情绪（0-100）
        return current_rsi
    
    def _get_sentiment_level(self, score: float) -> SentimentLevel:
        """根据分数获取情绪等级"""
        if score <= 20:
            return SentimentLevel.EXTREME_FEAR
        elif score <= 40:
            return SentimentLevel.FEAR
        elif score <= 60:
            return SentimentLevel.NEUTRAL
        elif score <= 80:
            return SentimentLevel.GREED
        else:
            return SentimentLevel.EXTREME_GREED
    
    def _interpret_index(self, index: float) -> str:
        """解释指数含义"""
        if index <= 20:
            return "市场极度恐惧，可能是买入机会（逆向投资）"
        elif index <= 40:
            return "市场恐惧，投资者谨慎，可考虑逢低布局"
        elif index <= 60:
            return "市场情绪中性，观望为主"
        elif index <= 80:
            return "市场贪婪，投资者乐观，注意风险"
        else:
            return "市场极度贪婪，可能过热，警惕回调"
    
    def _get_recommendation(self, index: float) -> str:
        """给出操作建议"""
        if index <= 20:
            return "建议：积极买入，市场恐慌时是好的入场时机"
        elif index <= 40:
            return "建议：逢低买入，分批建仓"
        elif index <= 60:
            return "建议：持有观望，等待趋势明确"
        elif index <= 80:
            return "建议：谨慎追高，考虑逐步减仓"
        else:
            return "建议：获利了结，市场过热需警惕"


class MoneyFlowAnalyzer:
    """资金流向分析器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def analyze_money_flow(self, data: pd.DataFrame) -> Dict:
        """
        分析资金流向
        
        使用多个指标：
        1. MFI（资金流量指数）
        2. OBV（能量潮）
        3. CMF（蔡金资金流）
        4. 主力资金流向
        
        Args:
            data: K线数据
            
        Returns:
            资金流向分析结果
        """
        # 1. 计算MFI
        mfi = self._calculate_mfi(data)
        
        # 2. 计算OBV
        obv = self._calculate_obv(data)
        
        # 3. 计算CMF
        cmf = self._calculate_cmf(data)
        
        # 4. 大单资金流向（基于价格和交易量）
        large_order_flow = self._estimate_large_order_flow(data)
        
        # 综合判断
        flow_score = self._calculate_flow_score(mfi, obv, cmf, large_order_flow)
        
        return {
            'mfi': {
                'value': mfi,
                'interpretation': self._interpret_mfi(mfi)
            },
            'obv': {
                'value': obv,
                'trend': '上升' if obv > 0 else '下降',
                'interpretation': self._interpret_obv(obv)
            },
            'cmf': {
                'value': cmf,
                'interpretation': self._interpret_cmf(cmf)
            },
            'large_order_flow': {
                'net_flow': large_order_flow,
                'interpretation': self._interpret_large_flow(large_order_flow)
            },
            'overall_flow': {
                'score': flow_score,
                'direction': '流入' if flow_score > 50 else '流出',
                'strength': self._get_flow_strength(flow_score)
            },
            'recommendation': self._get_flow_recommendation(flow_score)
        }
    
    def _calculate_mfi(self, data: pd.DataFrame, period: int = 14) -> float:
        """计算资金流量指数MFI"""
        if len(data) < period + 1:
            return 50
        
        typical_price = (data['high'] + data['low'] + data['close']) / 3
        money_flow = typical_price * data['volume']
        
        # 区分正负资金流
        positive_flow = []
        negative_flow = []
        
        for i in range(1, len(data)):
            if typical_price.iloc[i] > typical_price.iloc[i-1]:
                positive_flow.append(money_flow.iloc[i])
                negative_flow.append(0)
            else:
                positive_flow.append(0)
                negative_flow.append(money_flow.iloc[i])
        
        positive_mf = pd.Series(positive_flow).rolling(window=period).sum().iloc[-1]
        negative_mf = pd.Series(negative_flow).rolling(window=period).sum().iloc[-1]
        
        if negative_mf == 0:
            return 100
        
        money_ratio = positive_mf / negative_mf
        mfi = 100 - (100 / (1 + money_ratio))
        
        return mfi if not pd.isna(mfi) else 50
    
    def _calculate_obv(self, data: pd.DataFrame) -> float:
        """计算能量潮OBV变化率"""
        if len(data) < 20:
            return 0
        
        close = data['close']
        volume = data['volume']
        
        obv = [0]
        for i in range(1, len(data)):
            if close.iloc[i] > close.iloc[i-1]:
                obv.append(obv[-1] + volume.iloc[i])
            elif close.iloc[i] < close.iloc[i-1]:
                obv.append(obv[-1] - volume.iloc[i])
            else:
                obv.append(obv[-1])
        
        # 计算OBV变化率
        obv_series = pd.Series(obv)
        obv_ma = obv_series.rolling(window=20).mean()
        
        if len(obv_ma) < 2 or obv_ma.iloc[-20] == 0:
            return 0
        
        obv_change = ((obv_series.iloc[-1] - obv_ma.iloc[-1]) / abs(obv_ma.iloc[-1])) * 100
        return obv_change
    
    def _calculate_cmf(self, data: pd.DataFrame, period: int = 20) -> float:
        """计算蔡金资金流CMF"""
        if len(data) < period:
            return 0
        
        high = data['high']
        low = data['low']
        close = data['close']
        volume = data['volume']
        
        # 资金流量乘数
        mf_multiplier = ((close - low) - (high - close)) / (high - low)
        mf_multiplier = mf_multiplier.fillna(0)
        
        # 资金流量
        mf_volume = mf_multiplier * volume
        
        # CMF
        cmf = mf_volume.rolling(window=period).sum() / volume.rolling(window=period).sum()
        
        return cmf.iloc[-1] if not pd.isna(cmf.iloc[-1]) else 0
    
    def _estimate_large_order_flow(self, data: pd.DataFrame) -> float:
        """估计大单资金流向"""
        if len(data) < 10:
            return 0
        
        # 基于价格变化和成交量估计
        recent_data = data.tail(10)
        
        price_change = (recent_data['close'].iloc[-1] - recent_data['close'].iloc[0]) / recent_data['close'].iloc[0]
        volume_avg = recent_data['volume'].mean()
        volume_current = recent_data['volume'].iloc[-1]
        
        # 大单特征：价格大幅变化 + 交易量放大
        volume_ratio = volume_current / volume_avg if volume_avg > 0 else 1
        
        # 估计净流入（简化模型）
        net_flow = price_change * volume_ratio * 100
        
        return net_flow
    
    def _calculate_flow_score(self, mfi: float, obv: float, 
                             cmf: float, large_flow: float) -> float:
        """综合计算资金流向评分（0-100）"""
        # MFI权重40%
        mfi_score = mfi * 0.4
        
        # OBV权重30%（转换为0-100）
        obv_score = (50 + min(max(obv, -50), 50)) * 0.3
        
        # CMF权重20%（转换为0-100）
        cmf_score = (50 + cmf * 50) * 0.2
        
        # 大单流向权重10%
        large_flow_score = (50 + min(max(large_flow, -50), 50)) * 0.1
        
        total_score = mfi_score + obv_score + cmf_score + large_flow_score
        
        return max(0, min(100, total_score))
    
    def _interpret_mfi(self, mfi: float) -> str:
        """解释MFI"""
        if mfi >= 80:
            return "资金流入过度，可能超买"
        elif mfi >= 60:
            return "资金持续流入"
        elif mfi >= 40:
            return "资金流动平衡"
        elif mfi >= 20:
            return "资金持续流出"
        else:
            return "资金流出过度，可能超卖"
    
    def _interpret_obv(self, obv_change: float) -> str:
        """解释OBV"""
        if obv_change > 10:
            return "能量潮强劲上升，买盘积极"
        elif obv_change > 0:
            return "能量潮温和上升"
        elif obv_change > -10:
            return "能量潮温和下降"
        else:
            return "能量潮快速下降，卖盘增加"
    
    def _interpret_cmf(self, cmf: float) -> str:
        """解释CMF"""
        if cmf > 0.2:
            return "蔡金资金流强劲流入"
        elif cmf > 0:
            return "资金温和流入"
        elif cmf > -0.2:
            return "资金温和流出"
        else:
            return "蔡金资金流强劲流出"
    
    def _interpret_large_flow(self, flow: float) -> str:
        """解释大单流向"""
        if flow > 10:
            return "大单资金强劲流入"
        elif flow > 0:
            return "大单资金流入"
        elif flow > -10:
            return "大单资金流出"
        else:
            return "大单资金强劲流出"
    
    def _get_flow_strength(self, score: float) -> str:
        """获取资金流向强度"""
        if score >= 75:
            return "强流入"
        elif score >= 55:
            return "温和流入"
        elif score >= 45:
            return "平衡"
        elif score >= 25:
            return "温和流出"
        else:
            return "强流出"
    
    def _get_flow_recommendation(self, score: float) -> str:
        """基于资金流向给出建议"""
        if score >= 70:
            return "资金大量流入，可考虑跟进"
        elif score >= 55:
            return "资金流入，持有或小幅加仓"
        elif score >= 45:
            return "资金流动平衡，观望"
        elif score >= 30:
            return "资金流出，考虑减仓"
        else:
            return "资金大量流出，建议减仓或离场"


class LongShortRatioAnalyzer:
    """多空比分析器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def analyze_long_short_ratio(self, futures_data: Optional[Dict] = None,
                                 market_data: Optional[Dict] = None) -> Dict:
        """
        分析多空比
        
        Args:
            futures_data: 合约数据（包含多空比）
            market_data: 市场数据
            
        Returns:
            多空比分析结果
        """
        if futures_data and 'long_short_ratio' in futures_data:
            ratio = futures_data['long_short_ratio']
        elif market_data and 'buy_sell_ratio' in market_data:
            # 使用买卖比作为替代
            ratio = market_data['buy_sell_ratio']
        else:
            # 无数据，返回中性
            return {
                'ratio': 1.0,
                'interpretation': '数据不足',
                'sentiment': '中性',
                'recommendation': '等待更多数据'
            }
        
        # 分析多空比
        interpretation = self._interpret_ratio(ratio)
        sentiment = self._get_sentiment_from_ratio(ratio)
        recommendation = self._get_ratio_recommendation(ratio)
        
        # 计算多空占比
        long_pct = (ratio / (ratio + 1)) * 100
        short_pct = 100 - long_pct
        
        return {
            'ratio': ratio,
            'long_percentage': long_pct,
            'short_percentage': short_pct,
            'interpretation': interpretation,
            'sentiment': sentiment,
            'recommendation': recommendation,
            'extremes': self._check_extremes(ratio)
        }
    
    def _interpret_ratio(self, ratio: float) -> str:
        """解释多空比"""
        if ratio > 3:
            return f"多头占绝对优势（多空比{ratio:.2f}:1），市场极度看多"
        elif ratio > 1.5:
            return f"多头占优（多空比{ratio:.2f}:1），市场偏多"
        elif ratio > 0.67:
            return f"多空相对平衡（多空比{ratio:.2f}:1）"
        elif ratio > 0.33:
            return f"空头占优（多空比{ratio:.2f}:1），市场偏空"
        else:
            return f"空头占绝对优势（多空比{ratio:.2f}:1），市场极度看空"
    
    def _get_sentiment_from_ratio(self, ratio: float) -> str:
        """从多空比获取情绪"""
        if ratio > 2:
            return "极度乐观"
        elif ratio > 1.2:
            return "乐观"
        elif ratio > 0.8:
            return "中性"
        elif ratio > 0.5:
            return "悲观"
        else:
            return "极度悲观"
    
    def _get_ratio_recommendation(self, ratio: float) -> str:
        """基于多空比给出建议"""
        if ratio > 3:
            return "市场过度乐观，警惕回调（逆向思维：考虑减仓）"
        elif ratio > 1.5:
            return "市场情绪积极，可持有但注意风险"
        elif ratio > 0.8:
            return "市场情绪中性，观望"
        elif ratio > 0.4:
            return "市场情绪悲观，可关注反弹机会"
        else:
            return "市场过度悲观，可能是买入机会（逆向思维）"
    
    def _check_extremes(self, ratio: float) -> Dict:
        """检查是否处于极值"""
        return {
            'is_extreme': ratio > 3 or ratio < 0.33,
            'extreme_type': '多头极值' if ratio > 3 else '空头极值' if ratio < 0.33 else '正常',
            'reversal_probability': '高' if ratio > 3 or ratio < 0.33 else '中' if ratio > 2 or ratio < 0.5 else '低'
        }


def comprehensive_sentiment_analysis(data: pd.DataFrame, 
                                    market_data: Optional[Dict] = None,
                                    futures_data: Optional[Dict] = None) -> Dict:
    """
    综合情绪分析
    
    Args:
        data: K线数据
        market_data: 市场数据
        futures_data: 合约数据
        
    Returns:
        综合分析结果
    """
    # 恐惧贪婪指数
    fgi_analyzer = FearGreedIndex()
    fear_greed = fgi_analyzer.calculate(data, market_data)
    
    # 资金流向分析
    flow_analyzer = MoneyFlowAnalyzer()
    money_flow = flow_analyzer.analyze_money_flow(data)
    
    # 多空比分析
    ratio_analyzer = LongShortRatioAnalyzer()
    long_short = ratio_analyzer.analyze_long_short_ratio(futures_data, market_data)
    
    # 综合判断
    overall_sentiment_score = (
        fear_greed['index'] * 0.4 +
        money_flow['overall_flow']['score'] * 0.4 +
        (long_short['ratio'] / 2) * 100 * 0.2  # 多空比归一化
    )
    overall_sentiment_score = min(100, max(0, overall_sentiment_score))
    
    return {
        'fear_greed_index': fear_greed,
        'money_flow': money_flow,
        'long_short_ratio': long_short,
        'overall_sentiment': {
            'score': overall_sentiment_score,
            'level': FearGreedIndex()._get_sentiment_level(overall_sentiment_score).value,
            'interpretation': FearGreedIndex()._interpret_index(overall_sentiment_score)
        },
        'trading_suggestion': _generate_sentiment_based_strategy(
            fear_greed, money_flow, long_short
        ),
        'timestamp': datetime.now()
    }


def _generate_sentiment_based_strategy(fear_greed: Dict, money_flow: Dict, 
                                       long_short: Dict) -> Dict:
    """基于情绪生成交易策略"""
    fgi = fear_greed['index']
    flow_score = money_flow['overall_flow']['score']
    ls_ratio = long_short['ratio']
    
    # 综合评分
    buy_signals = 0
    sell_signals = 0
    
    # 恐惧贪婪指数判断
    if fgi < 30:
        buy_signals += 2  # 极度恐惧是买入信号
    elif fgi < 45:
        buy_signals += 1
    elif fgi > 70:
        sell_signals += 2  # 极度贪婪是卖出信号
    elif fgi > 55:
        sell_signals += 1
    
    # 资金流向判断
    if flow_score > 60:
        buy_signals += 1
    elif flow_score < 40:
        sell_signals += 1
    
    # 多空比判断（逆向）
    if ls_ratio > 2.5:
        sell_signals += 1  # 过度乐观，逆向做空
    elif ls_ratio < 0.4:
        buy_signals += 1  # 过度悲观，逆向做多
    
    # 生成策略
    if buy_signals >= 3:
        action = "强烈买入"
        confidence = 0.8
    elif buy_signals >= 2:
        action = "买入"
        confidence = 0.6
    elif sell_signals >= 3:
        action = "强烈卖出"
        confidence = 0.8
    elif sell_signals >= 2:
        action = "卖出"
        confidence = 0.6
    else:
        action = "观望"
        confidence = 0.4
    
    return {
        'action': action,
        'confidence': confidence,
        'buy_signals': buy_signals,
        'sell_signals': sell_signals,
        'reasoning': f"买入信号{buy_signals}个，卖出信号{sell_signals}个"
    }

