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
    
    def generate_trade_suggestion(self, symbol: str, klines: pd.DataFrame,
                                  analysis: Dict, market_data: Dict) -> Dict:
        """
        生成完整的交易建议
        
        包含入场点、止损点、目标价
        
        Args:
            symbol: 交易对
            klines: K线数据
            analysis: 技术分析结果
            market_data: 市场数据
            
        Returns:
            完整交易建议
        """
        if klines.empty:
            return self._default_trade_suggestion(symbol)
        
        current_price = analysis.get('current_price', 0)
        support_levels = self.identify_support_levels(klines)
        resistance_levels = self.identify_resistance_levels(klines)
        
        # 计算ATR用于动态止损
        atr = self._calculate_atr(klines)
        atr_percent = (atr / current_price) * 100 if current_price > 0 else 5
        
        # 确定交易方向
        trend = analysis.get('trend', '')
        rsi = analysis.get('rsi', 50)
        macd_hist = analysis.get('macd_hist', 0)
        
        if '上涨' in trend and rsi < 70 and macd_hist > 0:
            direction = 'long'
            direction_label = '做多'
        elif '下跌' in trend and rsi > 30 and macd_hist < 0:
            direction = 'short'
            direction_label = '做空'
        else:
            direction = 'neutral'
            direction_label = '观望'
        
        # 计算入场点
        entry_points = self._calculate_smart_entry_points(
            current_price, support_levels, resistance_levels, 
            direction, atr_percent
        )
        
        # 计算止损点
        stop_loss = self._calculate_smart_stop_loss(
            current_price, support_levels, resistance_levels,
            direction, atr, atr_percent
        )
        
        # 计算目标价
        targets = self._calculate_smart_targets(
            current_price, support_levels, resistance_levels,
            direction, atr
        )
        
        # 计算风险收益比
        risk_reward_ratio = self._calculate_risk_reward(
            entry_points.get('recommended', current_price),
            stop_loss,
            targets.get('target_1', current_price * 1.05),
            direction
        )
        
        # 计算建议仓位
        position_size = self._calculate_position_size(
            atr_percent, risk_reward_ratio, analysis
        )
        
        return {
            'symbol': symbol,
            'direction': direction,
            'direction_label': direction_label,
            'current_price': current_price,
            
            # 入场策略
            'entry': {
                'recommended': entry_points.get('recommended', current_price),
                'aggressive': entry_points.get('aggressive', current_price),
                'conservative': entry_points.get('conservative', current_price * 0.97),
                'description': entry_points.get('description', '')
            },
            
            # 止损策略
            'stop_loss': {
                'price': stop_loss,
                'percent': ((stop_loss - current_price) / current_price) * 100 if direction == 'long'
                          else ((current_price - stop_loss) / current_price) * 100,
                'type': 'ATR动态止损',
                'description': f'基于{atr_percent:.1f}% ATR设置'
            },
            
            # 目标价
            'targets': {
                'target_1': targets.get('target_1'),
                'target_1_percent': ((targets.get('target_1', current_price) - current_price) / current_price) * 100,
                'target_2': targets.get('target_2'),
                'target_2_percent': ((targets.get('target_2', current_price) - current_price) / current_price) * 100,
                'target_3': targets.get('target_3'),
                'target_3_percent': ((targets.get('target_3', current_price) - current_price) / current_price) * 100,
            },
            
            # 支撑阻力位
            'support_levels': support_levels[:3],
            'resistance_levels': resistance_levels[:3],
            
            # 风险评估
            'risk_assessment': {
                'risk_reward_ratio': round(risk_reward_ratio, 2),
                'suggested_position_size': position_size,
                'atr_percent': round(atr_percent, 2),
                'volatility_level': self._get_volatility_level(atr_percent)
            },
            
            # 交易计划
            'trade_plan': self._generate_trade_plan(
                direction, entry_points, stop_loss, targets, position_size
            ),
            
            'timestamp': datetime.now().isoformat()
        }
    
    def identify_support_levels(self, klines: pd.DataFrame, 
                                num_levels: int = 5) -> List[float]:
        """
        识别支撑位
        
        使用局部最小值、枢轴点和成交量加权
        
        Args:
            klines: K线数据
            num_levels: 返回的支撑位数量
            
        Returns:
            支撑位列表（从高到低排序）
        """
        if klines.empty or len(klines) < 20:
            return []
        
        supports = []
        low = klines['low'].values
        close = klines['close'].values
        volume = klines['volume'].values if 'volume' in klines.columns else np.ones(len(klines))
        
        current_price = close[-1]
        
        # 方法1: 局部最小值
        for i in range(2, len(low) - 2):
            if low[i] < low[i-1] and low[i] < low[i-2] and \
               low[i] < low[i+1] and low[i] < low[i+2]:
                if low[i] < current_price:
                    # 成交量加权
                    weight = volume[i] / np.mean(volume)
                    supports.append((low[i], weight))
        
        # 方法2: 整数关口
        price_magnitude = 10 ** int(np.log10(current_price))
        round_levels = [
            round(current_price / price_magnitude) * price_magnitude * 0.95,
            round(current_price / price_magnitude) * price_magnitude * 0.90,
            round(current_price / price_magnitude) * price_magnitude * 0.85,
        ]
        for level in round_levels:
            if level < current_price and level > current_price * 0.7:
                supports.append((level, 0.8))
        
        # 方法3: 移动平均线
        ma20 = np.mean(close[-20:])
        ma50 = np.mean(close[-50:]) if len(close) >= 50 else ma20
        
        if ma20 < current_price:
            supports.append((ma20, 1.0))
        if ma50 < current_price:
            supports.append((ma50, 1.2))
        
        # 聚合相近的支撑位
        supports = self._cluster_levels(supports, current_price * 0.02)
        
        # 按价格从高到低排序
        supports.sort(reverse=True)
        
        return supports[:num_levels]
    
    def identify_resistance_levels(self, klines: pd.DataFrame,
                                   num_levels: int = 5) -> List[float]:
        """
        识别阻力位
        
        使用局部最大值、枢轴点和成交量加权
        
        Args:
            klines: K线数据
            num_levels: 返回的阻力位数量
            
        Returns:
            阻力位列表（从低到高排序）
        """
        if klines.empty or len(klines) < 20:
            return []
        
        resistances = []
        high = klines['high'].values
        close = klines['close'].values
        volume = klines['volume'].values if 'volume' in klines.columns else np.ones(len(klines))
        
        current_price = close[-1]
        
        # 方法1: 局部最大值
        for i in range(2, len(high) - 2):
            if high[i] > high[i-1] and high[i] > high[i-2] and \
               high[i] > high[i+1] and high[i] > high[i+2]:
                if high[i] > current_price:
                    weight = volume[i] / np.mean(volume)
                    resistances.append((high[i], weight))
        
        # 方法2: 整数关口
        price_magnitude = 10 ** int(np.log10(current_price))
        round_levels = [
            round(current_price / price_magnitude) * price_magnitude * 1.05,
            round(current_price / price_magnitude) * price_magnitude * 1.10,
            round(current_price / price_magnitude) * price_magnitude * 1.15,
        ]
        for level in round_levels:
            if level > current_price and level < current_price * 1.5:
                resistances.append((level, 0.8))
        
        # 方法3: 历史高点
        recent_high = np.max(high[-20:])
        all_time_high = np.max(high)
        
        if recent_high > current_price:
            resistances.append((recent_high, 1.0))
        if all_time_high > current_price and all_time_high != recent_high:
            resistances.append((all_time_high, 1.2))
        
        # 聚合相近的阻力位
        resistances = self._cluster_levels(resistances, current_price * 0.02)
        
        # 按价格从低到高排序
        resistances.sort()
        
        return resistances[:num_levels]
    
    def calculate_risk_metrics(self, klines: pd.DataFrame, 
                              analysis: Dict) -> Dict:
        """
        计算完整的风险评估指标
        
        包含最大回撤风险和波动率风险
        
        Args:
            klines: K线数据
            analysis: 技术分析结果
            
        Returns:
            风险评估指标字典
        """
        if klines.empty or len(klines) < 20:
            return self._default_risk_metrics()
        
        close = klines['close'].values
        returns = np.diff(close) / close[:-1]
        
        # 1. 波动率风险
        volatility = np.std(returns) * np.sqrt(365)  # 年化波动率
        volatility_percentile = self._get_volatility_percentile(volatility)
        
        # 2. 最大回撤风险
        max_drawdown, drawdown_duration = self._calculate_max_drawdown(close)
        
        # 3. VaR (Value at Risk) 95%
        var_95 = np.percentile(returns, 5) * 100
        
        # 4. 下行波动率
        negative_returns = returns[returns < 0]
        downside_volatility = np.std(negative_returns) * np.sqrt(365) if len(negative_returns) > 0 else 0
        
        # 5. 夏普比率 (假设无风险利率为0)
        mean_return = np.mean(returns) * 365
        sharpe_ratio = mean_return / volatility if volatility > 0 else 0
        
        # 6. 索提诺比率
        sortino_ratio = mean_return / downside_volatility if downside_volatility > 0 else 0
        
        # 7. Beta (相对于大盘的波动性)
        # 简化版：使用波动率估算
        estimated_beta = volatility / 0.8  # 假设市场波动率80%
        
        # 综合风险评分 (0-100, 越高风险越大)
        risk_score = self._calculate_composite_risk_score(
            volatility, max_drawdown, var_95, volatility_percentile
        )
        
        return {
            # 波动率指标
            'volatility': {
                'annual': round(volatility * 100, 2),
                'daily': round(np.std(returns) * 100, 4),
                'percentile': volatility_percentile,
                'level': self._get_volatility_level(volatility * 100)
            },
            
            # 回撤指标
            'drawdown': {
                'max_drawdown': round(max_drawdown * 100, 2),
                'drawdown_duration': drawdown_duration,
                'current_drawdown': round(self._calculate_current_drawdown(close) * 100, 2)
            },
            
            # 风险价值
            'var': {
                'var_95': round(var_95, 2),
                'var_99': round(np.percentile(returns, 1) * 100, 2),
                'description': f'95%概率单日最大亏损{abs(var_95):.2f}%'
            },
            
            # 下行风险
            'downside': {
                'downside_volatility': round(downside_volatility * 100, 2),
                'sortino_ratio': round(sortino_ratio, 2)
            },
            
            # 综合指标
            'composite': {
                'risk_score': round(risk_score, 2),
                'risk_level': self._get_risk_level_from_score(risk_score),
                'sharpe_ratio': round(sharpe_ratio, 2),
                'beta': round(estimated_beta, 2)
            },
            
            'timestamp': datetime.now().isoformat()
        }
    
    def _calculate_atr(self, klines: pd.DataFrame, period: int = 14) -> float:
        """计算ATR"""
        if len(klines) < period:
            return 0
        
        high = klines['high'].values
        low = klines['low'].values
        close = klines['close'].values
        
        tr = np.maximum(
            high[1:] - low[1:],
            np.maximum(
                np.abs(high[1:] - close[:-1]),
                np.abs(low[1:] - close[:-1])
            )
        )
        
        return np.mean(tr[-period:])
    
    def _calculate_smart_entry_points(self, current_price: float,
                                      support_levels: List[float],
                                      resistance_levels: List[float],
                                      direction: str,
                                      atr_percent: float) -> Dict:
        """计算智能入场点"""
        if direction == 'long':
            # 做多：在支撑位附近入场
            recommended = current_price
            aggressive = current_price * 1.005  # 追涨
            
            if support_levels:
                conservative = support_levels[0]  # 第一支撑位
            else:
                conservative = current_price * (1 - atr_percent / 100)
            
            description = '建议在当前价或回调至支撑位入场'
            
        elif direction == 'short':
            # 做空：在阻力位附近入场
            recommended = current_price
            aggressive = current_price * 0.995  # 追跌
            
            if resistance_levels:
                conservative = resistance_levels[0]  # 第一阻力位
            else:
                conservative = current_price * (1 + atr_percent / 100)
            
            description = '建议在当前价或反弹至阻力位入场'
            
        else:
            recommended = current_price
            aggressive = current_price
            conservative = current_price
            description = '暂不建议入场，等待明确信号'
        
        return {
            'recommended': round(recommended, 8),
            'aggressive': round(aggressive, 8),
            'conservative': round(conservative, 8),
            'description': description
        }
    
    def _calculate_smart_stop_loss(self, current_price: float,
                                   support_levels: List[float],
                                   resistance_levels: List[float],
                                   direction: str,
                                   atr: float,
                                   atr_percent: float) -> float:
        """计算智能止损位"""
        if direction == 'long':
            # 做多止损：在支撑位下方或ATR倍数
            atr_stop = current_price - (atr * 2)
            
            if support_levels:
                support_stop = support_levels[0] * 0.98  # 支撑位下方2%
                stop_loss = max(atr_stop, support_stop)
            else:
                stop_loss = atr_stop
            
            # 最大止损限制
            max_stop = current_price * 0.92  # 最大8%止损
            stop_loss = max(stop_loss, max_stop)
            
        elif direction == 'short':
            # 做空止损：在阻力位上方或ATR倍数
            atr_stop = current_price + (atr * 2)
            
            if resistance_levels:
                resistance_stop = resistance_levels[0] * 1.02
                stop_loss = min(atr_stop, resistance_stop)
            else:
                stop_loss = atr_stop
            
            # 最大止损限制
            max_stop = current_price * 1.08
            stop_loss = min(stop_loss, max_stop)
            
        else:
            stop_loss = current_price * 0.95
        
        return round(stop_loss, 8)
    
    def _calculate_smart_targets(self, current_price: float,
                                 support_levels: List[float],
                                 resistance_levels: List[float],
                                 direction: str,
                                 atr: float) -> Dict:
        """计算智能目标价"""
        if direction == 'long':
            # 使用阻力位或ATR倍数
            if resistance_levels:
                target_1 = resistance_levels[0]
                target_2 = resistance_levels[1] if len(resistance_levels) > 1 else target_1 * 1.05
                target_3 = resistance_levels[2] if len(resistance_levels) > 2 else target_2 * 1.05
            else:
                target_1 = current_price + (atr * 2)
                target_2 = current_price + (atr * 3)
                target_3 = current_price + (atr * 5)
                
        elif direction == 'short':
            # 使用支撑位或ATR倍数
            if support_levels:
                target_1 = support_levels[0]
                target_2 = support_levels[1] if len(support_levels) > 1 else target_1 * 0.95
                target_3 = support_levels[2] if len(support_levels) > 2 else target_2 * 0.95
            else:
                target_1 = current_price - (atr * 2)
                target_2 = current_price - (atr * 3)
                target_3 = current_price - (atr * 5)
        else:
            target_1 = current_price * 1.05
            target_2 = current_price * 1.10
            target_3 = current_price * 1.15
        
        return {
            'target_1': round(target_1, 8),
            'target_2': round(target_2, 8),
            'target_3': round(target_3, 8)
        }
    
    def _calculate_risk_reward(self, entry: float, stop_loss: float,
                               target: float, direction: str) -> float:
        """计算风险收益比"""
        if direction == 'long':
            risk = entry - stop_loss
            reward = target - entry
        elif direction == 'short':
            risk = stop_loss - entry
            reward = entry - target
        else:
            return 1.0
        
        if risk <= 0:
            return 0
        
        return reward / risk
    
    def _calculate_position_size(self, atr_percent: float,
                                 risk_reward: float,
                                 analysis: Dict) -> str:
        """计算建议仓位"""
        # 基于波动率和风险收益比
        if atr_percent > 10:
            base_size = '5%-10%'  # 高波动低仓位
        elif atr_percent > 5:
            base_size = '10%-20%'
        else:
            base_size = '20%-30%'
        
        # 风险收益比调整
        if risk_reward >= 3:
            return f'{base_size} (风险收益比优秀，可适当加仓)'
        elif risk_reward >= 2:
            return f'{base_size} (风险收益比良好)'
        elif risk_reward >= 1:
            return f'{base_size} (风险收益比一般，谨慎)'
        else:
            return '5%以下 (风险收益比差，不建议)'
    
    def _get_volatility_level(self, atr_percent: float) -> str:
        """获取波动率等级"""
        if atr_percent > 15:
            return '极高波动'
        elif atr_percent > 10:
            return '高波动'
        elif atr_percent > 5:
            return '中等波动'
        elif atr_percent > 2:
            return '低波动'
        else:
            return '极低波动'
    
    def _generate_trade_plan(self, direction: str, entry: Dict,
                            stop_loss: float, targets: Dict,
                            position_size: str) -> str:
        """生成交易计划文字描述"""
        if direction == 'neutral':
            return '当前市场信号不明确，建议观望等待更好的入场机会。'
        
        direction_text = '做多' if direction == 'long' else '做空'
        
        plan = f"""
交易计划:
1. 方向: {direction_text}
2. 入场: 建议在 ${entry.get('recommended', 0):.4f} 附近入场
3. 止损: 设置止损于 ${stop_loss:.4f}
4. 目标:
   - 第一目标: ${targets.get('target_1', 0):.4f} (到达后移动止损至成本)
   - 第二目标: ${targets.get('target_2', 0):.4f} (到达后减仓50%)
   - 第三目标: ${targets.get('target_3', 0):.4f} (完全平仓)
5. 仓位: {position_size}
""".strip()
        
        return plan
    
    def _cluster_levels(self, levels: List[Tuple[float, float]], 
                       threshold: float) -> List[float]:
        """聚合相近的价格水平"""
        if not levels:
            return []
        
        levels.sort(key=lambda x: x[0])
        clustered = []
        current_cluster = [levels[0]]
        
        for i in range(1, len(levels)):
            if levels[i][0] - current_cluster[-1][0] < threshold:
                current_cluster.append(levels[i])
            else:
                # 计算加权平均
                total_weight = sum(w for _, w in current_cluster)
                avg_price = sum(p * w for p, w in current_cluster) / total_weight
                clustered.append(avg_price)
                current_cluster = [levels[i]]
        
        # 处理最后一个cluster
        if current_cluster:
            total_weight = sum(w for _, w in current_cluster)
            avg_price = sum(p * w for p, w in current_cluster) / total_weight
            clustered.append(avg_price)
        
        return clustered
    
    def _calculate_max_drawdown(self, prices: np.ndarray) -> Tuple[float, int]:
        """计算最大回撤和持续时间"""
        peak = prices[0]
        max_dd = 0
        dd_start = 0
        max_dd_duration = 0
        current_dd_duration = 0
        
        for i, price in enumerate(prices):
            if price > peak:
                peak = price
                dd_start = i
                current_dd_duration = 0
            else:
                dd = (peak - price) / peak
                current_dd_duration = i - dd_start
                
                if dd > max_dd:
                    max_dd = dd
                    max_dd_duration = current_dd_duration
        
        return max_dd, max_dd_duration
    
    def _calculate_current_drawdown(self, prices: np.ndarray) -> float:
        """计算当前回撤"""
        peak = np.max(prices)
        current = prices[-1]
        return (peak - current) / peak
    
    def _get_volatility_percentile(self, volatility: float) -> int:
        """获取波动率百分位"""
        # 基于加密货币市场的经验值
        if volatility > 2.0:
            return 95
        elif volatility > 1.5:
            return 85
        elif volatility > 1.0:
            return 70
        elif volatility > 0.7:
            return 50
        elif volatility > 0.5:
            return 30
        else:
            return 15
    
    def _calculate_composite_risk_score(self, volatility: float,
                                        max_drawdown: float,
                                        var_95: float,
                                        vol_percentile: int) -> float:
        """计算综合风险评分"""
        # 波动率得分 (0-30)
        vol_score = min(volatility * 15, 30)
        
        # 回撤得分 (0-30)
        dd_score = min(max_drawdown * 100, 30)
        
        # VaR得分 (0-20)
        var_score = min(abs(var_95) * 2, 20)
        
        # 百分位得分 (0-20)
        percentile_score = vol_percentile * 0.2
        
        return vol_score + dd_score + var_score + percentile_score
    
    def _get_risk_level_from_score(self, score: float) -> str:
        """根据风险评分获取风险等级"""
        if score >= 80:
            return '极高风险'
        elif score >= 60:
            return '高风险'
        elif score >= 40:
            return '中等风险'
        elif score >= 20:
            return '低风险'
        else:
            return '极低风险'
    
    def _default_trade_suggestion(self, symbol: str) -> Dict:
        """默认交易建议"""
        return {
            'symbol': symbol,
            'direction': 'neutral',
            'direction_label': '数据不足',
            'current_price': 0,
            'entry': {},
            'stop_loss': {},
            'targets': {},
            'support_levels': [],
            'resistance_levels': [],
            'risk_assessment': {},
            'trade_plan': '数据不足，无法生成交易建议',
            'timestamp': datetime.now().isoformat()
        }
    
    def _default_risk_metrics(self) -> Dict:
        """默认风险指标"""
        return {
            'volatility': {'annual': 0, 'daily': 0, 'percentile': 0, 'level': '未知'},
            'drawdown': {'max_drawdown': 0, 'drawdown_duration': 0, 'current_drawdown': 0},
            'var': {'var_95': 0, 'var_99': 0, 'description': '数据不足'},
            'downside': {'downside_volatility': 0, 'sortino_ratio': 0},
            'composite': {'risk_score': 50, 'risk_level': '未知', 'sharpe_ratio': 0, 'beta': 1},
            'timestamp': datetime.now().isoformat()
        }

