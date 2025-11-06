"""
投资机会发现模块
基于技术分析、市场情绪、异常波动等发现投资机会
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional
from datetime import datetime, timedelta
import logging
from technical_analyzer import TechnicalAnalyzer


class OpportunityType:
    """机会类型"""
    BREAKOUT = "突破"           # 价格突破
    OVERSOLD = "超卖反弹"       # 超卖反弹机会
    OVERBOUGHT = "超买回调"     # 超买回调风险
    TREND_REVERSAL = "趋势反转" # 趋势反转
    VOLUME_SPIKE = "放量突破"   # 成交量异常
    MOMENTUM = "动能增强"       # 动能增强
    ALPHA_NEW = "新币机会"      # 新币上线机会


class OpportunityFinder:
    """投资机会发现器"""
    
    def __init__(self):
        self.analyzer = TechnicalAnalyzer()
        self.logger = logging.getLogger(__name__)
    
    def analyze_opportunity(self, symbol: str, klines: pd.DataFrame, 
                          market_data: Dict) -> Dict:
        """
        综合分析投资机会
        
        Args:
            symbol: 交易对
            klines: K线数据
            market_data: 市场数据
            
        Returns:
            投资机会分析结果
        """
        if klines.empty:
            return {}
        
        # 综合技术分析
        tech_analysis = self.analyzer.comprehensive_analysis(klines)
        
        # 检测各种机会
        opportunities = []
        
        # 1. 检测突破机会
        breakout = self._detect_breakout(klines, tech_analysis)
        if breakout:
            opportunities.append(breakout)
        
        # 2. 检测超卖反弹机会
        oversold = self._detect_oversold_bounce(klines, tech_analysis)
        if oversold:
            opportunities.append(oversold)
        
        # 3. 检测趋势反转
        reversal = self._detect_trend_reversal(klines, tech_analysis)
        if reversal:
            opportunities.append(reversal)
        
        # 4. 检测放量突破
        volume_breakout = self._detect_volume_breakout(klines, market_data)
        if volume_breakout:
            opportunities.append(volume_breakout)
        
        # 5. 检测动能增强
        momentum = self._detect_momentum(klines, tech_analysis)
        if momentum:
            opportunities.append(momentum)
        
        # 计算机会评分
        opportunity_score = self._calculate_opportunity_score(
            opportunities, tech_analysis, market_data
        )
        
        # 计算风险等级
        risk_level = self._calculate_risk_level(klines, tech_analysis, market_data)
        
        return {
            'symbol': symbol,
            'opportunities': opportunities,
            'opportunity_score': opportunity_score,
            'risk_level': risk_level,
            'technical_analysis': tech_analysis,
            'recommendation': self._generate_recommendation(
                opportunity_score, risk_level, opportunities
            ),
            'entry_points': self._calculate_entry_points(klines, tech_analysis),
            'exit_points': self._calculate_exit_points(klines, tech_analysis),
            'timestamp': datetime.now()
        }
    
    def _detect_breakout(self, klines: pd.DataFrame, 
                        analysis: Dict) -> Optional[Dict]:
        """检测突破机会"""
        current_price = analysis['current_price']
        resistance_levels = analysis.get('resistance_levels', [])
        
        if not resistance_levels:
            return None
        
        # 检查是否接近或突破阻力位
        nearest_resistance = min(resistance_levels, 
                               key=lambda x: abs(x - current_price))
        
        distance_to_resistance = (nearest_resistance - current_price) / current_price * 100
        
        # 如果价格在阻力位±2%范围内
        if -2 <= distance_to_resistance <= 2:
            # 检查成交量是否放大
            volume_analysis = analysis.get('volume_analysis', {})
            volume_ratio = volume_analysis.get('volume_ratio', 1)
            
            if volume_ratio > 1.5:  # 成交量放大
                return {
                    'type': OpportunityType.BREAKOUT,
                    'description': f'价格接近阻力位 ${nearest_resistance:.2f}，成交量放大',
                    'confidence': 0.7 if distance_to_resistance > 0 else 0.8,
                    'target_price': nearest_resistance * 1.05,
                    'stop_loss': nearest_resistance * 0.97
                }
        
        return None
    
    def _detect_oversold_bounce(self, klines: pd.DataFrame, 
                               analysis: Dict) -> Optional[Dict]:
        """检测超卖反弹机会"""
        rsi = analysis.get('rsi', 50)
        
        # RSI < 30 表示超卖
        if rsi < 30:
            # 检查是否有反弹迹象
            close = klines['close']
            recent_change = (close.iloc[-1] - close.iloc[-5]) / close.iloc[-5] * 100
            
            if recent_change > 0:  # 开始反弹
                return {
                    'type': OpportunityType.OVERSOLD,
                    'description': f'RSI {rsi:.2f} 超卖区域，出现反弹迹象',
                    'confidence': 0.65,
                    'target_price': close.iloc[-1] * 1.10,
                    'stop_loss': close.iloc[-1] * 0.95
                }
        
        return None
    
    def _detect_trend_reversal(self, klines: pd.DataFrame, 
                              analysis: Dict) -> Optional[Dict]:
        """检测趋势反转"""
        macd_hist = analysis.get('macd_hist', 0)
        trend = analysis.get('trend', '')
        
        close = klines['close']
        current_price = close.iloc[-1]
        
        # MACD金叉（从负转正）且之前是下跌趋势
        if macd_hist > 0 and '下跌' in trend:
            return {
                'type': OpportunityType.TREND_REVERSAL,
                'description': 'MACD金叉出现，可能反转上涨',
                'confidence': 0.6,
                'target_price': current_price * 1.08,
                'stop_loss': current_price * 0.96
            }
        
        # MACD死叉（从正转负）且之前是上涨趋势
        elif macd_hist < 0 and '上涨' in trend:
            return {
                'type': OpportunityType.TREND_REVERSAL,
                'description': 'MACD死叉出现，可能反转下跌（做空机会）',
                'confidence': 0.6,
                'target_price': current_price * 0.92,
                'stop_loss': current_price * 1.04,
                'is_short': True
            }
        
        return None
    
    def _detect_volume_breakout(self, klines: pd.DataFrame, 
                               market_data: Dict) -> Optional[Dict]:
        """检测放量突破"""
        if klines.empty or len(klines) < 20:
            return None
        
        volume = klines['volume']
        avg_volume = volume.rolling(window=20).mean()
        
        current_volume = volume.iloc[-1]
        avg_vol = avg_volume.iloc[-1]
        
        # 成交量是平均的2倍以上
        if current_volume > avg_vol * 2:
            price_change = market_data.get('price_change_percent', 0)
            
            if abs(price_change) > 3:  # 价格也有显著变动
                return {
                    'type': OpportunityType.VOLUME_SPIKE,
                    'description': f'成交量异常放大 {current_volume/avg_vol:.1f}倍，价格变动{price_change:+.2f}%',
                    'confidence': 0.75,
                    'volume_ratio': current_volume / avg_vol
                }
        
        return None
    
    def _detect_momentum(self, klines: pd.DataFrame, 
                        analysis: Dict) -> Optional[Dict]:
        """检测动能增强"""
        if len(klines) < 50:
            return None
        
        close = klines['close']
        
        # 计算短期和长期收益率
        return_5 = (close.iloc[-1] - close.iloc[-6]) / close.iloc[-6]
        return_20 = (close.iloc[-1] - close.iloc[-21]) / close.iloc[-21]
        
        # 短期收益率显著高于长期，说明动能增强
        if return_5 > 0 and return_5 > return_20 * 1.5:
            return {
                'type': OpportunityType.MOMENTUM,
                'description': f'短期动能增强，5日涨幅{return_5*100:.2f}%',
                'confidence': 0.7,
                'momentum_strength': return_5 / return_20 if return_20 != 0 else 1
            }
        
        return None
    
    def _calculate_opportunity_score(self, opportunities: List[Dict], 
                                    analysis: Dict, market_data: Dict) -> float:
        """
        计算机会评分（0-100）
        
        综合考虑：
        - 机会数量和类型
        - 技术指标强度
        - 市场环境
        """
        if not opportunities:
            return 0
        
        # 基础分：机会数量
        base_score = min(len(opportunities) * 15, 40)
        
        # 机会置信度平均分
        confidence_score = np.mean([opp.get('confidence', 0.5) for opp in opportunities]) * 30
        
        # 技术指标分
        tech_score = 0
        combined_signal = analysis.get('combined_signal', 0)
        if combined_signal > 0.3:
            tech_score = 15
        elif combined_signal > 0:
            tech_score = 10
        elif combined_signal > -0.3:
            tech_score = 5
        
        # 市场环境分
        market_score = 0
        price_change = market_data.get('price_change_percent', 0)
        if abs(price_change) > 10:  # 大幅波动
            market_score = 15
        elif abs(price_change) > 5:
            market_score = 10
        elif abs(price_change) > 3:
            market_score = 5
        
        total_score = base_score + confidence_score + tech_score + market_score
        
        return min(total_score, 100)
    
    def _calculate_risk_level(self, klines: pd.DataFrame, 
                             analysis: Dict, market_data: Dict) -> str:
        """
        计算风险等级
        
        Returns:
            低风险、中风险、高风险、极高风险
        """
        risk_factors = 0
        
        # 1. 波动率
        if len(klines) >= 20:
            returns = klines['close'].pct_change()
            volatility = returns.std() * np.sqrt(24)  # 年化波动率
            if volatility > 2.0:
                risk_factors += 2
            elif volatility > 1.0:
                risk_factors += 1
        
        # 2. RSI极值
        rsi = analysis.get('rsi', 50)
        if rsi > 80 or rsi < 20:
            risk_factors += 2
        elif rsi > 70 or rsi < 30:
            risk_factors += 1
        
        # 3. 价格偏离均线
        current_price = analysis['current_price']
        price_change = abs(market_data.get('price_change_percent', 0))
        if price_change > 20:
            risk_factors += 2
        elif price_change > 10:
            risk_factors += 1
        
        # 4. 流动性（买卖价差）
        spread = market_data.get('spread_percent', 0)
        if spread > 1:
            risk_factors += 1
        
        # 风险等级判定
        if risk_factors >= 5:
            return "极高风险"
        elif risk_factors >= 3:
            return "高风险"
        elif risk_factors >= 1:
            return "中风险"
        else:
            return "低风险"
    
    def _generate_recommendation(self, score: float, risk: str, 
                                opportunities: List[Dict]) -> str:
        """生成投资建议"""
        if score >= 75 and risk in ["低风险", "中风险"]:
            return "强烈推荐 - 高分机会且风险可控"
        elif score >= 60 and risk in ["低风险", "中风险"]:
            return "推荐 - 不错的机会"
        elif score >= 50 and risk == "低风险":
            return "考虑 - 稳健型机会"
        elif score >= 40:
            return "观望 - 等待更好时机"
        elif "极高风险" in risk or "高风险" in risk:
            return "谨慎 - 风险较高，小仓位"
        else:
            return "回避 - 机会不明显"
    
    def _calculate_entry_points(self, klines: pd.DataFrame, 
                               analysis: Dict) -> List[float]:
        """计算建议入场点"""
        current_price = analysis['current_price']
        support_levels = analysis.get('support_levels', [])
        
        entry_points = []
        
        # 当前价作为激进入场点
        entry_points.append(current_price)
        
        # 支撑位作为稳健入场点
        for support in support_levels[:2]:  # 最多2个支撑位
            if support < current_price:
                entry_points.append(support)
        
        # 回调5%作为保守入场点
        entry_points.append(current_price * 0.95)
        
        return sorted(set(entry_points), reverse=True)[:3]
    
    def _calculate_exit_points(self, klines: pd.DataFrame, 
                              analysis: Dict) -> Dict[str, float]:
        """计算建议出场点"""
        current_price = analysis['current_price']
        resistance_levels = analysis.get('resistance_levels', [])
        
        exit_points = {
            'take_profit_1': current_price * 1.05,  # 第一目标：5%
            'take_profit_2': current_price * 1.10,  # 第二目标：10%
            'take_profit_3': current_price * 1.15,  # 第三目标：15%
            'stop_loss': current_price * 0.95       # 止损：-5%
        }
        
        # 如果有阻力位，使用阻力位作为目标
        if resistance_levels:
            nearest_resistance = min(resistance_levels, 
                                   key=lambda x: abs(x - current_price))
            if nearest_resistance > current_price:
                exit_points['take_profit_1'] = nearest_resistance
                exit_points['take_profit_2'] = nearest_resistance * 1.05
        
        return exit_points
    
    def rank_opportunities(self, all_opportunities: List[Dict], 
                          top_n: int = 10) -> List[Dict]:
        """
        对所有机会进行排名
        
        Args:
            all_opportunities: 所有机会列表
            top_n: 返回前N个
            
        Returns:
            排名后的机会列表
        """
        # 按机会评分排序
        ranked = sorted(all_opportunities, 
                       key=lambda x: x['opportunity_score'], 
                       reverse=True)
        
        return ranked[:top_n]

