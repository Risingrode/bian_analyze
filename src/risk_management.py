"""
风险管理和仓位管理模块
包含风险评估、仓位计算、止损止盈、资金管理等
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple
import logging
from dataclasses import dataclass
from enum import Enum
from datetime import datetime


class RiskLevel(Enum):
    """风险等级"""
    VERY_LOW = "极低风险"
    LOW = "低风险"
    MEDIUM = "中等风险"
    HIGH = "高风险"
    VERY_HIGH = "极高风险"


@dataclass
class RiskMetrics:
    """风险指标"""
    volatility: float  # 波动率
    var_95: float  # 95%置信度的VaR
    var_99: float  # 99%置信度的VaR
    cvar_95: float  # 条件VaR (CVaR)
    max_drawdown: float  # 最大回撤
    sharpe_ratio: float  # 夏普比率
    beta: float  # Beta值（与市场的相关性）
    risk_level: RiskLevel  # 风险等级


class RiskManager:
    """风险管理器"""
    
    def __init__(self, max_position_size: float = 0.2, max_total_risk: float = 0.05):
        """
        初始化风险管理器
        
        Args:
            max_position_size: 单个仓位最大占比
            max_total_risk: 总风险敞口限制
        """
        self.logger = logging.getLogger(__name__)
        self.max_position_size = max_position_size
        self.max_total_risk = max_total_risk
    
    def assess_risk(self, data: pd.DataFrame, benchmark_data: Optional[pd.DataFrame] = None) -> RiskMetrics:
        """
        评估风险
        
        Args:
            data: 价格数据
            benchmark_data: 基准数据（如BTC）
            
        Returns:
            风险指标
        """
        if len(data) < 20:
            self.logger.warning("数据不足，风险评估可能不准确")
        
        close_prices = data['close']
        returns = close_prices.pct_change().dropna()
        
        # 1. 波动率（年化）
        volatility = returns.std() * np.sqrt(365)
        
        # 2. VaR (Value at Risk)
        var_95 = returns.quantile(0.05)  # 95%置信度
        var_99 = returns.quantile(0.01)  # 99%置信度
        
        # 3. CVaR (Conditional VaR / Expected Shortfall)
        cvar_95 = returns[returns <= var_95].mean()
        
        # 4. 最大回撤
        cummax = close_prices.cummax()
        drawdown = (close_prices - cummax) / cummax
        max_drawdown = drawdown.min()
        
        # 5. 夏普比率
        risk_free_rate = 0.02 / 365  # 假设年化2%无风险利率
        excess_returns = returns - risk_free_rate
        sharpe_ratio = (excess_returns.mean() / returns.std()) * np.sqrt(365) if returns.std() > 0 else 0
        
        # 6. Beta值（如果有基准数据）
        beta = 1.0
        if benchmark_data is not None and len(benchmark_data) > 0:
            benchmark_returns = benchmark_data['close'].pct_change().dropna()
            # 对齐两个序列
            common_index = returns.index.intersection(benchmark_returns.index)
            if len(common_index) > 10:
                aligned_returns = returns[common_index]
                aligned_benchmark = benchmark_returns[common_index]
                covariance = np.cov(aligned_returns, aligned_benchmark)[0][1]
                benchmark_variance = aligned_benchmark.var()
                beta = covariance / benchmark_variance if benchmark_variance > 0 else 1.0
        
        # 7. 确定风险等级
        risk_level = self._determine_risk_level(volatility, max_drawdown)
        
        return RiskMetrics(
            volatility=volatility,
            var_95=var_95,
            var_99=var_99,
            cvar_95=cvar_95,
            max_drawdown=max_drawdown,
            sharpe_ratio=sharpe_ratio,
            beta=beta,
            risk_level=risk_level
        )
    
    def _determine_risk_level(self, volatility: float, max_drawdown: float) -> RiskLevel:
        """确定风险等级"""
        risk_score = 0
        
        # 波动率评分
        if volatility > 2.0:
            risk_score += 2
        elif volatility > 1.0:
            risk_score += 1
        
        # 最大回撤评分
        if max_drawdown < -0.5:
            risk_score += 2
        elif max_drawdown < -0.3:
            risk_score += 1
        
        # 综合判断
        if risk_score >= 4:
            return RiskLevel.VERY_HIGH
        elif risk_score >= 3:
            return RiskLevel.HIGH
        elif risk_score >= 2:
            return RiskLevel.MEDIUM
        elif risk_score >= 1:
            return RiskLevel.LOW
        else:
            return RiskLevel.VERY_LOW
    
    def calculate_position_size(self, capital: float, entry_price: float,
                               stop_loss_price: float, risk_per_trade: float = 0.02) -> Dict:
        """
        计算仓位大小（基于风险）
        
        Args:
            capital: 可用资金
            entry_price: 入场价格
            stop_loss_price: 止损价格
            risk_per_trade: 单笔交易风险比例
            
        Returns:
            仓位信息
        """
        # 计算每单位的风险
        risk_per_unit = abs(entry_price - stop_loss_price)
        
        if risk_per_unit == 0:
            return {
                'quantity': 0,
                'position_value': 0,
                'risk_amount': 0,
                'error': '止损价格与入场价格相同'
            }
        
        # 可承受的总风险金额
        max_risk_amount = capital * risk_per_trade
        
        # 计算数量
        quantity = max_risk_amount / risk_per_unit
        
        # 计算仓位价值
        position_value = quantity * entry_price
        
        # 检查是否超过最大仓位限制
        max_position_value = capital * self.max_position_size
        if position_value > max_position_value:
            quantity = max_position_value / entry_price
            position_value = max_position_value
            actual_risk = quantity * risk_per_unit
        else:
            actual_risk = max_risk_amount
        
        return {
            'quantity': quantity,
            'position_value': position_value,
            'position_size_percent': (position_value / capital) * 100,
            'risk_amount': actual_risk,
            'risk_percent': (actual_risk / capital) * 100,
            'risk_reward_ratio': abs((entry_price - stop_loss_price) / risk_per_unit) if risk_per_unit > 0 else 0
        }
    
    def calculate_kelly_criterion(self, win_rate: float, avg_win: float, 
                                  avg_loss: float) -> float:
        """
        计算凯利公式的最优仓位比例
        
        Args:
            win_rate: 胜率
            avg_win: 平均盈利
            avg_loss: 平均亏损
            
        Returns:
            最优仓位比例
        """
        if avg_loss == 0:
            return 0
        
        win_loss_ratio = avg_win / abs(avg_loss)
        kelly_fraction = (win_rate * win_loss_ratio - (1 - win_rate)) / win_loss_ratio
        
        # 使用半凯利（更保守）
        kelly_fraction = kelly_fraction / 2
        
        # 限制在合理范围
        kelly_fraction = max(0, min(kelly_fraction, 0.25))
        
        return kelly_fraction


class StopLossManager:
    """止损管理器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def calculate_fixed_stop_loss(self, entry_price: float, 
                                  stop_loss_percent: float = 5.0,
                                  is_long: bool = True) -> float:
        """
        计算固定百分比止损
        
        Args:
            entry_price: 入场价格
            stop_loss_percent: 止损百分比
            is_long: 是否做多
            
        Returns:
            止损价格
        """
        if is_long:
            return entry_price * (1 - stop_loss_percent / 100)
        else:
            return entry_price * (1 + stop_loss_percent / 100)
    
    def calculate_atr_stop_loss(self, data: pd.DataFrame, entry_price: float,
                               atr_multiplier: float = 2.0, is_long: bool = True) -> float:
        """
        计算ATR止损
        
        Args:
            data: K线数据
            entry_price: 入场价格
            atr_multiplier: ATR倍数
            is_long: 是否做多
            
        Returns:
            止损价格
        """
        # 计算ATR
        high = data['high']
        low = data['low']
        close = data['close']
        
        tr1 = high - low
        tr2 = abs(high - close.shift(1))
        tr3 = abs(low - close.shift(1))
        
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.rolling(window=14).mean().iloc[-1]
        
        if pd.isna(atr):
            atr = (high.iloc[-1] - low.iloc[-1])
        
        # 计算止损价格
        if is_long:
            return entry_price - (atr * atr_multiplier)
        else:
            return entry_price + (atr * atr_multiplier)
    
    def calculate_support_resistance_stop_loss(self, data: pd.DataFrame,
                                               entry_price: float,
                                               is_long: bool = True,
                                               buffer_percent: float = 0.5) -> float:
        """
        基于支撑/阻力位的止损
        
        Args:
            data: K线数据
            entry_price: 入场价格
            is_long: 是否做多
            buffer_percent: 缓冲百分比
            
        Returns:
            止损价格
        """
        if len(data) < 20:
            return self.calculate_fixed_stop_loss(entry_price, 5.0, is_long)
        
        recent_data = data.tail(50)
        
        if is_long:
            # 找最近的支撑位
            support = recent_data['low'].min()
            stop_loss = support * (1 - buffer_percent / 100)
        else:
            # 找最近的阻力位
            resistance = recent_data['high'].max()
            stop_loss = resistance * (1 + buffer_percent / 100)
        
        return stop_loss
    
    def calculate_trailing_stop(self, entry_price: float, current_price: float,
                               highest_price: float, trailing_percent: float = 3.0,
                               is_long: bool = True) -> float:
        """
        计算移动止损
        
        Args:
            entry_price: 入场价格
            current_price: 当前价格
            highest_price: 最高价（做多）或最低价（做空）
            trailing_percent: 移动百分比
            is_long: 是否做多
            
        Returns:
            止损价格
        """
        if is_long:
            # 做多：从最高价向下移动
            return highest_price * (1 - trailing_percent / 100)
        else:
            # 做空：从最低价向上移动
            return highest_price * (1 + trailing_percent / 100)


class TakeProfitManager:
    """止盈管理器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def calculate_fixed_take_profit(self, entry_price: float,
                                    take_profit_percent: float = 10.0,
                                    is_long: bool = True) -> float:
        """
        计算固定百分比止盈
        
        Args:
            entry_price: 入场价格
            take_profit_percent: 止盈百分比
            is_long: 是否做多
            
        Returns:
            止盈价格
        """
        if is_long:
            return entry_price * (1 + take_profit_percent / 100)
        else:
            return entry_price * (1 - take_profit_percent / 100)
    
    def calculate_risk_reward_take_profit(self, entry_price: float,
                                          stop_loss_price: float,
                                          risk_reward_ratio: float = 2.0,
                                          is_long: bool = True) -> float:
        """
        基于风险回报比的止盈
        
        Args:
            entry_price: 入场价格
            stop_loss_price: 止损价格
            risk_reward_ratio: 风险回报比
            is_long: 是否做多
            
        Returns:
            止盈价格
        """
        risk = abs(entry_price - stop_loss_price)
        reward = risk * risk_reward_ratio
        
        if is_long:
            return entry_price + reward
        else:
            return entry_price - reward
    
    def calculate_multiple_take_profits(self, entry_price: float,
                                       stop_loss_price: float,
                                       num_levels: int = 3,
                                       is_long: bool = True) -> List[Dict]:
        """
        计算多级止盈
        
        Args:
            entry_price: 入场价格
            stop_loss_price: 止损价格
            num_levels: 止盈级数
            is_long: 是否做多
            
        Returns:
            止盈级别列表
        """
        risk = abs(entry_price - stop_loss_price)
        take_profits = []
        
        # 风险回报比递增
        ratios = [1.5, 2.5, 4.0][:num_levels]
        # 每级平仓比例
        percentages = [0.33, 0.33, 0.34][:num_levels]
        
        for i, (ratio, pct) in enumerate(zip(ratios, percentages)):
            reward = risk * ratio
            
            if is_long:
                tp_price = entry_price + reward
            else:
                tp_price = entry_price - reward
            
            take_profits.append({
                'level': i + 1,
                'price': tp_price,
                'percentage': pct,
                'risk_reward_ratio': ratio
            })
        
        return take_profits


class PositionSizer:
    """仓位计算器"""
    
    def __init__(self, risk_manager: RiskManager):
        self.logger = logging.getLogger(__name__)
        self.risk_manager = risk_manager
    
    def fixed_fractional_sizing(self, capital: float, 
                               fraction: float = 0.02) -> float:
        """
        固定比例仓位
        
        Args:
            capital: 可用资金
            fraction: 仓位比例
            
        Returns:
            仓位大小
        """
        return capital * fraction
    
    def volatility_based_sizing(self, capital: float, data: pd.DataFrame,
                               target_volatility: float = 0.02) -> float:
        """
        基于波动率的仓位
        
        Args:
            capital: 可用资金
            data: 价格数据
            target_volatility: 目标波动率
            
        Returns:
            仓位大小
        """
        returns = data['close'].pct_change().dropna()
        
        if len(returns) < 10:
            return capital * 0.1
        
        current_volatility = returns.std()
        
        if current_volatility == 0:
            return capital * 0.1
        
        # 根据波动率调整仓位
        position_fraction = target_volatility / current_volatility
        position_fraction = max(0.05, min(position_fraction, 0.3))  # 限制在5%-30%
        
        return capital * position_fraction
    
    def equal_risk_sizing(self, capital: float, positions: List[Dict],
                         risk_per_position: float = 0.02) -> Dict:
        """
        等风险仓位分配
        
        Args:
            capital: 可用资金
            positions: 持仓列表
            risk_per_position: 每个仓位的风险
            
        Returns:
            仓位分配
        """
        num_positions = len(positions)
        
        if num_positions == 0:
            return {}
        
        # 每个仓位分配相同的风险
        risk_per_pos = (capital * risk_per_position) / num_positions
        
        allocation = {}
        for pos in positions:
            symbol = pos['symbol']
            entry_price = pos['entry_price']
            stop_loss = pos['stop_loss']
            
            risk_per_unit = abs(entry_price - stop_loss)
            
            if risk_per_unit > 0:
                quantity = risk_per_pos / risk_per_unit
                allocation[symbol] = {
                    'quantity': quantity,
                    'value': quantity * entry_price,
                    'risk': risk_per_pos
                }
        
        return allocation


class PortfolioRiskManager:
    """投资组合风险管理"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def calculate_portfolio_var(self, positions: List[Dict], 
                               correlation_matrix: pd.DataFrame,
                               confidence: float = 0.95) -> float:
        """
        计算投资组合VaR
        
        Args:
            positions: 持仓列表
            correlation_matrix: 相关性矩阵
            confidence: 置信度
            
        Returns:
            组合VaR
        """
        if not positions:
            return 0
        
        # 简化计算（假设正态分布）
        total_value = sum(p['value'] for p in positions)
        avg_volatility = np.mean([p.get('volatility', 0.02) for p in positions])
        
        # 考虑相关性的分散效果
        diversification_factor = 0.7  # 简化假设
        
        portfolio_volatility = avg_volatility * diversification_factor
        z_score = 1.645 if confidence == 0.95 else 2.326  # 95% or 99%
        
        var = total_value * portfolio_volatility * z_score
        
        return var
    
    def check_concentration_risk(self, positions: List[Dict],
                                 max_single_position: float = 0.2) -> Dict:
        """
        检查集中度风险
        
        Args:
            positions: 持仓列表
            max_single_position: 单一仓位最大比例
            
        Returns:
            风险检查结果
        """
        if not positions:
            return {'has_risk': False}
        
        total_value = sum(p['value'] for p in positions)
        
        concentrated_positions = []
        for pos in positions:
            concentration = pos['value'] / total_value
            if concentration > max_single_position:
                concentrated_positions.append({
                    'symbol': pos['symbol'],
                    'concentration': concentration,
                    'excess': concentration - max_single_position
                })
        
        return {
            'has_risk': len(concentrated_positions) > 0,
            'concentrated_positions': concentrated_positions,
            'num_positions': len(positions),
            'recommendation': '建议分散投资，降低单一仓位占比' if concentrated_positions else '仓位分散合理'
        }
    
    def rebalance_portfolio(self, positions: List[Dict],
                           target_weights: Dict[str, float]) -> Dict:
        """
        再平衡投资组合
        
        Args:
            positions: 当前持仓
            target_weights: 目标权重
            
        Returns:
            再平衡建议
        """
        total_value = sum(p['value'] for p in positions)
        
        rebalance_actions = []
        
        for pos in positions:
            symbol = pos['symbol']
            current_weight = pos['value'] / total_value
            target_weight = target_weights.get(symbol, 0)
            
            diff = target_weight - current_weight
            
            if abs(diff) > 0.05:  # 偏差超过5%才调整
                action = 'BUY' if diff > 0 else 'SELL'
                amount = abs(diff) * total_value
                
                rebalance_actions.append({
                    'symbol': symbol,
                    'action': action,
                    'amount': amount,
                    'current_weight': current_weight,
                    'target_weight': target_weight,
                    'diff': diff
                })
        
        return {
            'needs_rebalance': len(rebalance_actions) > 0,
            'actions': rebalance_actions,
            'total_value': total_value
        }


def comprehensive_risk_analysis(data: pd.DataFrame, capital: float,
                               entry_price: float, stop_loss_percent: float = 5.0) -> Dict:
    """
    综合风险分析
    
    Args:
        data: K线数据
        capital: 可用资金
        entry_price: 入场价格
        stop_loss_percent: 止损百分比
        
    Returns:
        综合风险分析结果
    """
    # 风险评估
    risk_manager = RiskManager()
    risk_metrics = risk_manager.assess_risk(data)
    
    # 止损计算
    sl_manager = StopLossManager()
    fixed_sl = sl_manager.calculate_fixed_stop_loss(entry_price, stop_loss_percent)
    atr_sl = sl_manager.calculate_atr_stop_loss(data, entry_price)
    support_sl = sl_manager.calculate_support_resistance_stop_loss(data, entry_price)
    
    # 止盈计算
    tp_manager = TakeProfitManager()
    fixed_tp = tp_manager.calculate_fixed_take_profit(entry_price, stop_loss_percent * 2)
    rr_tp = tp_manager.calculate_risk_reward_take_profit(entry_price, fixed_sl, 2.0)
    multiple_tp = tp_manager.calculate_multiple_take_profits(entry_price, fixed_sl)
    
    # 仓位计算
    position_size = risk_manager.calculate_position_size(capital, entry_price, fixed_sl)
    
    return {
        'risk_metrics': {
            'volatility': risk_metrics.volatility,
            'var_95_percent': risk_metrics.var_95 * 100,
            'var_99_percent': risk_metrics.var_99 * 100,
            'max_drawdown_percent': risk_metrics.max_drawdown * 100,
            'sharpe_ratio': risk_metrics.sharpe_ratio,
            'risk_level': risk_metrics.risk_level.value
        },
        'stop_loss_options': {
            'fixed': fixed_sl,
            'atr_based': atr_sl,
            'support_based': support_sl,
            'recommended': fixed_sl  # 可以根据策略选择
        },
        'take_profit_options': {
            'fixed': fixed_tp,
            'risk_reward_based': rr_tp,
            'multiple_levels': multiple_tp
        },
        'position_sizing': position_size,
        'recommendations': _generate_risk_recommendations(risk_metrics, position_size)
    }


def _generate_risk_recommendations(risk_metrics: RiskMetrics, 
                                   position_size: Dict) -> List[str]:
    """生成风险管理建议"""
    recommendations = []
    
    # 基于风险等级
    if risk_metrics.risk_level in [RiskLevel.HIGH, RiskLevel.VERY_HIGH]:
        recommendations.append("⚠️ 风险等级较高，建议降低仓位或等待更好时机")
    
    # 基于波动率
    if risk_metrics.volatility > 1.5:
        recommendations.append("📊 波动率较大，建议使用ATR止损并扩大止损空间")
    
    # 基于夏普比率
    if risk_metrics.sharpe_ratio < 0.5:
        recommendations.append("📉 风险调整后收益较低，建议谨慎交易")
    
    # 基于最大回撤
    if risk_metrics.max_drawdown < -0.3:
        recommendations.append("⬇️ 历史最大回撤较大，注意仓位控制")
    
    # 基于仓位大小
    if position_size.get('position_size_percent', 0) > 20:
        recommendations.append("💰 建议仓位占比较大，确保有足够的风险承受能力")
    
    if not recommendations:
        recommendations.append("✅ 风险可控，可以按计划执行")
    
    return recommendations

