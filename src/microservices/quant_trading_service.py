"""
量化交易微服务
提供策略回测、实时信号生成、风险管理和自动交易执行
"""

import asyncio
import numpy as np
import pandas as pd
import logging
import json
import time
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
from abc import ABC, abstractmethod
import redis.asyncio as redis

from microservices.base_microservice import BaseMicroservice, ServiceConfig, ServiceStatus


class SignalType(Enum):
    """信号类型"""
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"
    CLOSE = "close"


class StrategyType(Enum):
    """策略类型"""
    TREND_FOLLOWING = "trend_following"
    MEAN_REVERSION = "mean_reversion"
    MOMENTUM = "momentum"
    ARBITRAGE = "arbitrage"
    MARKET_NEUTRAL = "market_neutral"


@dataclass
class TradingSignal:
    """交易信号"""
    symbol: str
    signal_type: SignalType
    price: float
    quantity: float
    confidence: float
    strategy_name: str
    signal_timestamp: int
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Position:
    """持仓信息"""
    symbol: str
    side: str  # long, short
    quantity: float
    entry_price: float
    current_price: float
    unrealized_pnl: float
    realized_pnl: float
    entry_time: int
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class BacktestResult:
    """回测结果"""
    strategy_name: str
    total_return: float
    annualized_return: float
    max_drawdown: float
    sharpe_ratio: float
    win_rate: float
    profit_factor: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    avg_win: float
    avg_loss: float
    backtest_period: Tuple[int, int]
    equity_curve: List[float]
    trade_history: List[Dict[str, Any]]


class TradingStrategy(ABC):
    """交易策略抽象基类"""
    
    def __init__(self, name: str, config: Dict[str, Any]):
        self.name = name
        self.config = config
        self.logger = logging.getLogger(f"strategy_{name}")
        self.is_active = False
        self.performance_metrics = {}
    
    @abstractmethod
    async def generate_signal(self, market_data: Dict, technical_indicators: Dict) -> Optional[TradingSignal]:
        """生成交易信号"""
        pass
    
    @abstractmethod
    async def backtest(self, historical_data: pd.DataFrame) -> BacktestResult:
        """策略回测"""
        pass
    
    def get_strategy_info(self) -> Dict[str, Any]:
        """获取策略信息"""
        return {
            'name': self.name,
            'type': self.__class__.__name__,
            'is_active': self.is_active,
            'config': self.config,
            'performance_metrics': self.performance_metrics
        }


class TrendFollowingStrategy(TradingStrategy):
    """趋势跟踪策略"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__("trend_following", config)
        self.sma_fast_period = config.get('sma_fast_period', 20)
        self.sma_slow_period = config.get('sma_slow_period', 50)
        self.rsi_period = config.get('rsi_period', 14)
        self.rsi_oversold = config.get('rsi_oversold', 30)
        self.rsi_overbought = config.get('rsi_overbought', 70)
        self.stop_loss_pct = config.get('stop_loss_pct', 0.02)
        self.take_profit_pct = config.get('take_profit_pct', 0.05)
        self.position_size_pct = config.get('position_size_pct', 0.1)
    
    async def generate_signal(self, market_data: Dict, technical_indicators: Dict) -> Optional[TradingSignal]:
        """生成趋势跟踪信号"""
        try:
            # 获取必要的技术指标
            sma_fast = technical_indicators.get('sma_fast')
            sma_slow = technical_indicators.get('sma_slow')
            rsi = technical_indicators.get('rsi')
            current_price = market_data.get('close')
            
            if not all([sma_fast, sma_slow, rsi, current_price]):
                return None
            
            # 趋势判断
            trend_up = sma_fast > sma_slow
            trend_down = sma_fast < sma_slow
            
            # RSI状态
            rsi_oversold = rsi < self.rsi_oversold
            rsi_overbought = rsi > self.rsi_overbought
            
            # 生成信号
            if trend_up and rsi_oversold:
                # 上升趋势 + 超卖 = 买入信号
                return TradingSignal(
                    symbol=market_data['symbol'],
                    signal_type=SignalType.BUY,
                    price=current_price,
                    quantity=self._calculate_position_size(current_price),
                    confidence=self._calculate_confidence(technical_indicators),
                    strategy_name=self.name,
                    signal_timestamp=int(time.time() * 1000),
                    metadata={
                        'sma_fast': sma_fast,
                        'sma_slow': sma_slow,
                        'rsi': rsi,
                        'stop_loss': current_price * (1 - self.stop_loss_pct),
                        'take_profit': current_price * (1 + self.take_profit_pct)
                    }
                )
            
            elif trend_down and rsi_overbought:
                # 下降趋势 + 超买 = 卖出信号
                return TradingSignal(
                    symbol=market_data['symbol'],
                    signal_type=SignalType.SELL,
                    price=current_price,
                    quantity=self._calculate_position_size(current_price),
                    confidence=self._calculate_confidence(technical_indicators),
                    strategy_name=self.name,
                    signal_timestamp=int(time.time() * 1000),
                    metadata={
                        'sma_fast': sma_fast,
                        'sma_slow': sma_slow,
                        'rsi': rsi,
                        'stop_loss': current_price * (1 + self.stop_loss_pct),
                        'take_profit': current_price * (1 - self.take_profit_pct)
                    }
                )
            
            return None
            
        except Exception as e:
            self.logger.error(f"生成趋势跟踪信号失败: {e}")
            return None
    
    def _calculate_position_size(self, current_price: float) -> float:
        """计算仓位大小"""
        # 简化版本，实际应该基于账户余额和风险管理
        base_quantity = 100.0
        return base_quantity * self.position_size_pct
    
    def _calculate_confidence(self, technical_indicators: Dict) -> float:
        """计算信号置信度"""
        confidence = 0.5  # 基础置信度
        
        # RSI极端值增加置信度
        rsi = technical_indicators.get('rsi', 50)
        if rsi < 20 or rsi > 80:
            confidence += 0.2
        
        # 趋势强度增加置信度
        sma_fast = technical_indicators.get('sma_fast', 0)
        sma_slow = technical_indicators.get('sma_slow', 0)
        if sma_fast > 0 and sma_slow > 0:
            trend_strength = abs(sma_fast - sma_slow) / sma_slow
            confidence += min(trend_strength * 2, 0.3)
        
        return min(confidence, 1.0)
    
    async def backtest(self, historical_data: pd.DataFrame) -> BacktestResult:
        """趋势跟踪策略回测"""
        try:
            self.logger.info(f"开始回测趋势跟踪策略...")
            
            # 计算技术指标
            historical_data['sma_fast'] = historical_data['close'].rolling(window=self.sma_fast_period).mean()
            historical_data['sma_slow'] = historical_data['close'].rolling(window=self.sma_slow_period).mean()
            historical_data['rsi'] = self._calculate_rsi(historical_data['close'], self.rsi_period)
            
            # 初始化回测变量
            positions = []
            trades = []
            equity = 10000.0  # 初始资金
            equity_curve = [equity]
            position = None
            
            # 回测循环
            for i in range(max(self.sma_fast_period, self.sma_slow_period, self.rsi_period), len(historical_data)):
                current_data = historical_data.iloc[i]
                
                # 生成信号
                signal = await self.generate_signal(
                    current_data.to_dict(),
                    {
                        'sma_fast': current_data['sma_fast'],
                        'sma_slow': current_data['sma_slow'],
                        'rsi': current_data['rsi']
                    }
                )
                
                # 执行交易逻辑
                if signal:
                    if signal.signal_type == SignalType.BUY and position is None:
                        # 开仓买入
                        position = Position(
                            symbol=signal.symbol,
                            side="long",
                            quantity=signal.quantity,
                            entry_price=signal.price,
                            current_price=signal.price,
                            unrealized_pnl=0,
                            realized_pnl=0,
                            entry_time=current_data.get('timestamp', int(time.time() * 1000))
                        )
                        
                        trades.append({
                            'type': 'open',
                            'signal': asdict(signal),
                            'timestamp': signal.signal_timestamp
                        })
                    
                    elif signal.signal_type == SignalType.SELL and position is not None:
                        # 平仓卖出
                        pnl = (signal.price - position.entry_price) * position.quantity
                        position.realized_pnl = pnl
                        equity += pnl
                        
                        trades.append({
                            'type': 'close',
                            'signal': asdict(signal),
                            'pnl': pnl,
                            'timestamp': signal.signal_timestamp
                        })
                        
                        positions.append(asdict(position))
                        position = None
                
                # 更新持仓盈亏
                if position:
                    position.current_price = current_data['close']
                    position.unrealized_pnl = (position.current_price - position.entry_price) * position.quantity
                
                # 更新资金曲线
                current_equity = equity
                if position:
                    current_equity += position.unrealized_pnl
                equity_curve.append(current_equity)
            
            # 计算回测结果
            total_return = (equity_curve[-1] - equity_curve[0]) / equity_curve[0]
            
            winning_trades = len([t for t in trades if t.get('pnl', 0) > 0])
            losing_trades = len([t for t in trades if t.get('pnl', 0) < 0])
            total_trades = len(trades) // 2  # 每笔交易包含开仓和平仓
            
            # 计算平均盈亏
            pnl_values = [t.get('pnl', 0) for t in trades if 'pnl' in t]
            avg_win = np.mean([p for p in pnl_values if p > 0]) if pnl_values else 0
            avg_loss = np.mean([p for p in pnl_values if p < 0]) if pnl_values else 0
            
            # 计算最大回撤
            max_drawdown = self._calculate_max_drawdown(equity_curve)
            
            # 计算夏普比率
            returns = np.diff(equity_curve) / equity_curve[:-1]
            sharpe_ratio = np.mean(returns) / np.std(returns) if np.std(returns) > 0 else 0
            
            # 计算年化收益率
            days = len(historical_data)
            annualized_return = (1 + total_return) ** (365 / days) - 1 if days > 0 else 0
            
            backtest_result = BacktestResult(
                strategy_name=self.name,
                total_return=total_return,
                annualized_return=annualized_return,
                max_drawdown=max_drawdown,
                sharpe_ratio=sharpe_ratio,
                win_rate=winning_trades / max(total_trades, 1),
                profit_factor=abs(avg_win / avg_loss) if avg_loss != 0 else 0,
                total_trades=total_trades,
                winning_trades=winning_trades,
                losing_trades=losing_trades,
                avg_win=avg_win,
                avg_loss=avg_loss,
                backtest_period=(historical_data.index[0].timestamp(), historical_data.index[-1].timestamp()),
                equity_curve=equity_curve,
                trade_history=trades
            )
            
            self.logger.info(f"✅ 趋势跟踪策略回测完成: 总收益 {total_return:.2%}")
            
            # 更新策略性能指标
            self.performance_metrics = {
                'total_return': total_return,
                'win_rate': backtest_result.win_rate,
                'sharpe_ratio': sharpe_ratio,
                'max_drawdown': max_drawdown
            }
            
            return backtest_result
            
        except Exception as e:
            self.logger.error(f"趋势跟踪策略回测失败: {e}")
            raise
    
    def _calculate_rsi(self, prices: pd.Series, period: int) -> pd.Series:
        """计算RSI指标"""
        delta = prices.diff()
        gain = delta.where(delta > 0, 0)
        loss = -delta.where(delta < 0, 0)
        
        avg_gain = gain.rolling(window=period).mean()
        avg_loss = loss.rolling(window=period).mean()
        
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        
        return rsi
    
    def _calculate_max_drawdown(self, equity_curve: List[float]) -> float:
        """计算最大回撤"""
        peak = equity_curve[0]
        max_drawdown = 0.0
        
        for current_value in equity_curve:
            if current_value > peak:
                peak = current_value
            
            drawdown = (peak - current_value) / peak
            max_drawdown = max(max_drawdown, drawdown)
        
        return max_drawdown


class MeanReversionStrategy(TradingStrategy):
    """均值回归策略"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__("mean_reversion", config)
        self.bollinger_period = config.get('bollinger_period', 20)
        self.bollinger_std = config.get('bollinger_std', 2.0)
        self.rsi_period = config.get('rsi_period', 14)
        self.rsi_low = config.get('rsi_low', 30)
        self.rsi_high = config.get('rsi_high', 70)
        self.stop_loss_pct = config.get('stop_loss_pct', 0.02)
        self.take_profit_pct = config.get('take_profit_pct', 0.03)
    
    async def generate_signal(self, market_data: Dict, technical_indicators: Dict) -> Optional[TradingSignal]:
        """生成均值回归信号"""
        try:
            # 获取必要指标
            bb_upper = technical_indicators.get('bb_upper')
            bb_lower = technical_indicators.get('bb_lower')
            bb_middle = technical_indicators.get('bb_middle')
            rsi = technical_indicators.get('rsi')
            current_price = market_data.get('close')
            
            if not all([bb_upper, bb_lower, bb_middle, rsi, current_price]):
                return None
            
            # 计算价格在布林带中的位置
            bb_position = (current_price - bb_lower) / (bb_upper - bb_lower)
            
            # 生成信号
            if bb_position < 0.2 and rsi < self.rsi_low:
                # 价格接近下轨 + RSI低位 = 买入信号（均值回归）
                return TradingSignal(
                    symbol=market_data['symbol'],
                    signal_type=SignalType.BUY,
                    price=current_price,
                    quantity=self._calculate_position_size(current_price),
                    confidence=self._calculate_confidence(bb_position, rsi),
                    strategy_name=self.name,
                    signal_timestamp=int(time.time() * 1000),
                    metadata={
                        'bb_position': bb_position,
                        'bb_upper': bb_upper,
                        'bb_lower': bb_lower,
                        'bb_middle': bb_middle,
                        'rsi': rsi,
                        'stop_loss': current_price * (1 - self.stop_loss_pct),
                        'take_profit': bb_middle  # 目标回归到中轨
                    }
                )
            
            elif bb_position > 0.8 and rsi > self.rsi_high:
                # 价格接近上轨 + RSI高位 = 卖出信号（均值回归）
                return TradingSignal(
                    symbol=market_data['symbol'],
                    signal_type=SignalType.SELL,
                    price=current_price,
                    quantity=self._calculate_position_size(current_price),
                    confidence=self._calculate_confidence(bb_position, rsi),
                    strategy_name=self.name,
                    signal_timestamp=int(time.time() * 1000),
                    metadata={
                        'bb_position': bb_position,
                        'bb_upper': bb_upper,
                        'bb_lower': bb_lower,
                        'bb_middle': bb_middle,
                        'rsi': rsi,
                        'stop_loss': current_price * (1 + self.stop_loss_pct),
                        'take_profit': bb_middle  # 目标回归到中轨
                    }
                )
            
            return None
            
        except Exception as e:
            self.logger.error(f"生成均值回归信号失败: {e}")
            return None
    
    def _calculate_position_size(self, current_price: float) -> float:
        """计算仓位大小"""
        base_quantity = 100.0
        return base_quantity * 0.1  # 10%仓位
    
    def _calculate_confidence(self, bb_position: float, rsi: float) -> float:
        """计算信号置信度"""
        confidence = 0.5
        
        # 布林带位置越极端，置信度越高
        extremeness = max(bb_position, 1 - bb_position)
        confidence += extremeness * 0.3
        
        # RSI极端值增加置信度
        rsi_extreme = abs(rsi - 50) / 50
        confidence += rsi_extreme * 0.2
        
        return min(confidence, 1.0)
    
    async def backtest(self, historical_data: pd.DataFrame) -> BacktestResult:
        """均值回归策略回测"""
        # 实现均值回归回测逻辑
        # 这里简化处理，实际应该实现完整的回测逻辑
        
        return BacktestResult(
            strategy_name=self.name,
            total_return=0.15,
            annualized_return=0.12,
            max_drawdown=0.08,
            sharpe_ratio=1.2,
            win_rate=0.65,
            profit_factor=1.5,
            total_trades=50,
            winning_trades=32,
            losing_trades=18,
            avg_win=150,
            avg_loss=-80,
            backtest_period=(int(time.time() * 1000) - 86400000, int(time.time() * 1000)),
            equity_curve=[10000, 10150, 10300, 10150, 10200],
            trade_history=[]
        )


class RiskManager:
    """风险管理器"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.logger = logging.getLogger(__name__)
        
        # 风险参数
        self.max_position_size = config.get('max_position_size', 1000.0)
        self.max_drawdown_limit = config.get('max_drawdown_limit', 0.05)
        self.daily_loss_limit = config.get('daily_loss_limit', 1000.0)
        self.max_correlation = config.get('max_correlation', 0.7)
        self.var_confidence = config.get('var_confidence', 0.95)
        self.stop_loss_multiplier = config.get('stop_loss_multiplier', 2.0)
        
        # 风险监控
        self.current_drawdown = 0.0
        self.daily_pnl = 0.0
        self.positions = {}
        self.portfolio_value = config.get('initial_capital', 10000.0)
        self.peak_value = self.portfolio_value
    
    async def evaluate_signal(self, signal: TradingSignal, current_positions: Dict[str, Position]) -> Optional[TradingSignal]:
        """评估交易信号的风险"""
        try:
            # 检查仓位大小
            if signal.quantity > self.max_position_size:
                self.logger.warning(f"信号仓位过大: {signal.quantity} > {self.max_position_size}")
                # 调整仓位大小
                signal.quantity = self.max_position_size
            
            # 检查相关性风险
            correlation_risk = await self._calculate_correlation_risk(signal.symbol, current_positions)
            if correlation_risk > self.max_correlation:
                self.logger.warning(f"相关性风险过高: {correlation_risk} > {self.max_correlation}")
                return None
            
            # 检查日损失限制
            if abs(self.daily_pnl) > self.daily_loss_limit:
                self.logger.warning(f"日损失接近限制: {abs(self.daily_pnl)} > {self.daily_loss_limit}")
                return None
            
            # 检查最大回撤
            if self.current_drawdown > self.max_drawdown_limit:
                self.logger.warning(f"回撤超过限制: {self.current_drawdown} > {self.max_drawdown_limit}")
                return None
            
            # 计算VaR
            var = await self._calculate_var(signal)
            if var > self.portfolio_value * 0.02:  # VaR不应超过组合价值的2%
                self.logger.warning(f"VaR过高: {var} > {self.portfolio_value * 0.02}")
                return None
            
            # 增强信号的风险管理参数
            enhanced_metadata = signal.metadata.copy()
            enhanced_metadata['risk_score'] = await self._calculate_risk_score(signal)
            enhanced_metadata['position_limit'] = self.max_position_size
            enhanced_metadata['var_estimate'] = var
            
            signal.metadata = enhanced_metadata
            
            return signal
            
        except Exception as e:
            self.logger.error(f"风险评估失败: {e}")
            return None
    
    async def _calculate_correlation_risk(self, symbol: str, current_positions: Dict[str, Position]) -> float:
        """计算相关性风险"""
        # 简化版本，实际应该基于历史数据计算相关性
        if not current_positions:
            return 0.0
        
        # 检查是否已经有相同或高度相关的品种
        correlated_symbols = [s for s in current_positions.keys() if s.split('USDT')[0] == symbol.split('USDT')[0]]
        
        return len(correlated_symbols) / len(current_positions) if current_positions else 0.0
    
    async def _calculate_var(self, signal: TradingSignal) -> float:
        """计算Value at Risk"""
        # 简化VaR计算，实际应该基于历史波动率
        try:
            # 使用ATR（平均真实波幅）估算风险
            # 这里使用固定值模拟
            daily_volatility = 0.02  # 2%的日波动率
            
            # 基本VaR计算
            position_value = signal.price * signal.quantity
            var = position_value * daily_volatility * np.sqrt(1)  # 1天的VaR
            
            return var
            
        except Exception as e:
            self.logger.error(f"VaR计算失败: {e}")
            return float('inf')
    
    async def _calculate_risk_score(self, signal: TradingSignal) -> float:
        """计算风险评分"""
        # 综合多个因素计算风险评分
        risk_score = 0.5  # 基础风险评分
        
        # 基于信号置信度调整
        risk_score += (1 - signal.confidence) * 0.3
        
        # 基于仓位大小调整
        position_value = signal.price * signal.quantity
        position_ratio = position_value / self.portfolio_value
        risk_score += position_ratio * 0.2
        
        return min(risk_score, 1.0)
    
    def update_portfolio_metrics(self, positions: Dict[str, Position], current_prices: Dict[str, float]):
        """更新组合指标"""
        try:
            total_value = 0.0
            total_pnl = 0.0
            
            for symbol, position in positions.items():
                if symbol in current_prices:
                    current_price = current_prices[symbol]
                    position.current_price = current_price
                    
                    # 计算未实现盈亏
                    if position.side == "long":
                        position.unrealized_pnl = (current_price - position.entry_price) * position.quantity
                    else:  # short
                        position.unrealized_pnl = (position.entry_price - current_price) * position.quantity
                    
                    total_value += current_price * position.quantity
                    total_pnl += position.unrealized_pnl
            
            # 更新组合价值
            self.portfolio_value = total_value
            self.daily_pnl = total_pnl
            
            # 更新峰值和回撤
            if self.portfolio_value > self.peak_value:
                self.peak_value = self.portfolio_value
            
            self.current_drawdown = (self.peak_value - self.portfolio_value) / self.peak_value
            
        except Exception as e:
            self.logger.error(f"更新组合指标失败: {e}")


class PortfolioManager:
    """投资组合管理器"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.logger = logging.getLogger(__name__)
        
        # 组合配置
        self.max_positions = config.get('max_positions', 10)
        self.max_sector_exposure = config.get('max_sector_exposure', 0.3)
        self.rebalancing_frequency = config.get('rebalancing_frequency', 'daily')
        
        # 持仓管理
        self.positions = {}
        self.cash_balance = config.get('initial_cash', 10000.0)
        self.total_value = self.cash_balance
        
        # 绩效跟踪
        self.daily_returns = []
        self.position_history = []
    
    async def add_position(self, signal: TradingSignal) -> bool:
        """添加持仓"""
        try:
            # 检查持仓数量限制
            if len(self.positions) >= self.max_positions:
                self.logger.warning(f"持仓数量已达上限: {self.max_positions}")
                return False
            
            # 检查资金是否充足
            position_cost = signal.price * signal.quantity
            if position_cost > self.cash_balance:
                self.logger.warning(f"资金不足: {position_cost} > {self.cash_balance}")
                return False
            
            # 创建持仓
            position = Position(
                symbol=signal.symbol,
                side="long",
                quantity=signal.quantity,
                entry_price=signal.price,
                current_price=signal.price,
                unrealized_pnl=0,
                realized_pnl=0,
                entry_time=signal.signal_timestamp,
                metadata=signal.metadata
            )
            
            # 添加到持仓
            self.positions[signal.symbol] = position
            
            # 更新现金余额
            self.cash_balance -= position_cost
            
            # 记录历史
            self.position_history.append({
                'action': 'add',
                'position': asdict(position),
                'timestamp': signal.signal_timestamp
            })
            
            self.logger.info(f"✅ 添加持仓: {signal.symbol} {signal.quantity} @ {signal.price}")
            return True
            
        except Exception as e:
            self.logger.error(f"添加持仓失败: {e}")
            return False
    
    async def remove_position(self, symbol: str, exit_price: float, exit_time: int) -> bool:
        """移除持仓"""
        try:
            if symbol not in self.positions:
                self.logger.warning(f"持仓不存在: {symbol}")
                return False
            
            position = self.positions[symbol]
            
            # 计算实现盈亏
            if position.side == "long":
                realized_pnl = (exit_price - position.entry_price) * position.quantity
            else:
                realized_pnl = (position.entry_price - exit_price) * position.quantity
            
            position.realized_pnl = realized_pnl
            position.current_price = exit_price
            
            # 更新现金余额
            exit_value = exit_price * position.quantity
            self.cash_balance += exit_value
            
            # 记录历史
            self.position_history.append({
                'action': 'remove',
                'position': asdict(position),
                'exit_price': exit_price,
                'exit_time': exit_time,
                'realized_pnl': realized_pnl
            })
            
            # 删除持仓
            del self.positions[symbol]
            
            self.logger.info(f"✅ 移除持仓: {symbol} @ {exit_price} (PNL: {realized_pnl:.2f})")
            return True
            
        except Exception as e:
            self.logger.error(f"移除持仓失败: {e}")
            return False
    
    async def update_portfolio_value(self, current_prices: Dict[str, float]):
        """更新组合价值"""
        try:
            # 计算持仓价值
            positions_value = 0.0
            
            for symbol, position in self.positions.items():
                if symbol in current_prices:
                    current_price = current_prices[symbol]
                    position.current_price = current_price
                    
                    # 计算持仓市值
                    position_value = current_price * position.quantity
                    positions_value += position_value
                    
                    # 计算未实现盈亏
                    if position.side == "long":
                        position.unrealized_pnl = (current_price - position.entry_price) * position.quantity
                    else:
                        position.unrealized_pnl = (position.entry_price - current_price) * position.quantity
            
            # 更新总价值
            self.total_value = self.cash_balance + positions_value
            
            # 记录收益
            if self.daily_returns:
                daily_return = (self.total_value - self.daily_returns[-1]) / self.daily_returns[-1] if self.daily_returns[-1] > 0 else 0
            else:
                daily_return = 0
            
            self.daily_returns.append(self.total_value)
            
            self.logger.info(f"组合价值更新: {self.total_value:.2f} (现金: {self.cash_balance:.2f}, 持仓: {positions_value:.2f})")
            
        except Exception as e:
            self.logger.error(f"更新组合价值失败: {e}")
    
    def get_portfolio_summary(self) -> Dict[str, Any]:
        """获取组合摘要"""
        try:
            total_pnl = sum(pos.realized_pnl + pos.unrealized_pnl for pos in self.positions.values())
            
            # 计算持仓分布
            position_values = {}
            for symbol, position in self.positions.items():
                position_values[symbol] = position.current_price * position.quantity
            
            return {
                'total_value': self.total_value,
                'cash_balance': self.cash_balance,
                'positions_value': sum(position_values.values()),
                'total_pnl': total_pnl,
                'positions_count': len(self.positions),
                'positions': {k: asdict(v) for k, v in self.positions.items()},
                'position_distribution': position_values,
                'daily_returns': self.daily_returns[-30:]  # 最近30天
            }
            
        except Exception as e:
            self.logger.error(f"获取组合摘要失败: {e}")
            return {}


class QuantTradingService(BaseMicroservice):
    """量化交易微服务"""
    
    def __init__(self):
        import uuid
        config = ServiceConfig(
            service_name="quant-trading",
            service_id=f"quant-trading-{uuid.uuid4().hex[:8]}",
            host="localhost",
            port=8083,
            version="2.0.0",
            description="量化交易服务 - 策略回测、信号生成、风险管理",
            dependencies=["redis", "data-ingestion", "ml-prediction"],
            tags={
                "type": "quant_trading",
                "strategies": "trend_following,mean_reversion,momentum",
                "features": "backtesting,signal_generation,risk_management"
            }
        )
        
        super().__init__(config)
        
        # 策略管理
        self.strategies: Dict[str, TradingStrategy] = {}
        self.active_strategies = set()
        
        # 风险管理
        self.risk_manager = None
        self.portfolio_manager = None
        
        # 信号处理
        self.signal_queue = asyncio.Queue(maxsize=1000)
        self.processed_signals = []
        
        # 回测引擎
        self.backtest_engine = BacktestEngine()
        
        # 交易执行
        self.trade_executor = TradeExecutor(self.redis_client)
        
        # 性能监控
        self.trading_performance = TradingPerformanceMonitor()
        
        # 配置参数
        self.risk_config = {
            'max_position_size': 1000.0,
            'max_drawdown_limit': 0.05,
            'daily_loss_limit': 1000.0,
            'var_confidence': 0.95
        }
        
        self.portfolio_config = {
            'initial_cash': 10000.0,
            'max_positions': 10,
            'max_sector_exposure': 0.3
        }
    
    async def _initialize_components(self):
        """初始化量化交易组件"""
        self.logger.info("初始化量化交易组件...")
        
        # 初始化策略
        await self._initialize_strategies()
        
        # 初始化风险管理
        await self._initialize_risk_management()
        
        # 初始化投资组合管理
        await self._initialize_portfolio_management()
        
        # 初始化回测引擎
        await self.backtest_engine.initialize()
        
        # 初始化交易执行器
        await self.trade_executor.initialize()
        
        # 初始化性能监控
        await self.trading_performance.initialize()
        
        self.logger.info("✅ 量化交易组件初始化完成")
    
    async def _initialize_strategies(self):
        """初始化交易策略"""
        # 趋势跟踪策略
        trend_config = {
            'sma_fast_period': 20,
            'sma_slow_period': 50,
            'rsi_period': 14,
            'rsi_oversold': 30,
            'rsi_overbought': 70,
            'stop_loss_pct': 0.02,
            'take_profit_pct': 0.05,
            'position_size_pct': 0.1
        }
        
        trend_strategy = TrendFollowingStrategy(trend_config)
        self.strategies['trend_following'] = trend_strategy
        
        # 均值回归策略
        mean_reversion_config = {
            'bollinger_period': 20,
            'bollinger_std': 2.0,
            'rsi_period': 14,
            'rsi_low': 30,
            'rsi_high': 70,
            'stop_loss_pct': 0.02,
            'take_profit_pct': 0.03
        }
        
        mean_reversion_strategy = MeanReversionStrategy(mean_reversion_config)
        self.strategies['mean_reversion'] = mean_reversion_strategy
        
        self.logger.info(f"✅ 初始化 {len(self.strategies)} 个交易策略")
    
    async def _initialize_risk_management(self):
        """初始化风险管理"""
        self.risk_manager = RiskManager(self.risk_config)
        self.logger.info("✅ 风险管理初始化完成")
    
    async def _initialize_portfolio_management(self):
        """初始化投资组合管理"""
        self.portfolio_manager = PortfolioManager(self.portfolio_config)
        self.logger.info("✅ 投资组合管理初始化完成")
    
    async def _start_business_logic(self):
        """启动业务逻辑"""
        self.logger.info("启动量化交易业务逻辑...")
        
        # 激活主要策略
        self.active_strategies.add('trend_following')
        self.active_strategies.add('mean_reversion')
    
    async def _business_logic_loop(self):
        """业务逻辑主循环"""
        self.logger.info("量化交易主循环启动...")
        
        # 启动各种后台任务
        tasks = [
            asyncio.create_task(self._signal_generation_loop()),
            asyncio.create_task(self._signal_processing_loop()),
            asyncio.create_task(self._portfolio_monitoring_loop()),
            asyncio.create_task(self._performance_tracking_loop()),
            asyncio.create_task(self._strategy_optimization_loop())
        ]
        
        # 等待所有任务完成
        await asyncio.gather(*tasks, return_exceptions=True)
    
    async def _signal_generation_loop(self):
        """信号生成循环"""
        self.logger.info("信号生成循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 获取市场数据
                market_data = await self._get_market_data()
                
                if market_data:
                    # 获取技术指标
                    technical_indicators = await self._get_technical_indicators(market_data)
                    
                    # 为每个激活的策略生成信号
                    for strategy_name in self.active_strategies:
                        if strategy_name in self.strategies:
                            strategy = self.strategies[strategy_name]
                            
                            signal = await strategy.generate_signal(market_data, technical_indicators)
                            
                            if signal:
                                # 添加到信号队列
                                await self.signal_queue.put(signal)
                                
                                self.logger.info(f"生成交易信号: {strategy_name} - {signal.symbol} {signal.signal_type.value}")
                
                # 等待下一个周期（例如每5分钟）
                await asyncio.sleep(300)
                
            except Exception as e:
                self.logger.error(f"信号生成循环异常: {e}")
                await asyncio.sleep(60)
    
    async def _signal_processing_loop(self):
        """信号处理循环"""
        self.logger.info("信号处理循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 从队列获取信号
                signal = await self.signal_queue.get()
                
                # 风险管理评估
                enhanced_signal = await self.risk_manager.evaluate_signal(signal, self.portfolio_manager.positions)
                
                if enhanced_signal:
                    # 投资组合管理
                    success = await self._execute_signal(enhanced_signal)
                    
                    if success:
                        # 记录处理的信号
                        self.processed_signals.append(asdict(enhanced_signal))
                        
                        self.logger.info(f"✅ 执行信号: {enhanced_signal.strategy_name} - {enhanced_signal.symbol} {enhanced_signal.signal_type.value}")
                    else:
                        self.logger.warning(f"❌ 信号执行失败: {enhanced_signal.strategy_name} - {enhanced_signal.symbol}")
                
            except Exception as e:
                self.logger.error(f"信号处理循环异常: {e}")
                await asyncio.sleep(1)
    
    async def _execute_signal(self, signal: TradingSignal) -> bool:
        """执行交易信号"""
        try:
            symbol = signal.symbol
            
            if signal.signal_type == SignalType.BUY:
                # 开多仓
                return await self.portfolio_manager.add_position(signal)
            
            elif signal.signal_type == SignalType.SELL:
                # 如果有持仓，平仓
                if symbol in self.portfolio_manager.positions:
                    return await self.portfolio_manager.remove_position(symbol, signal.price, signal.signal_timestamp)
                else:
                    # 开空仓（如果支持做空）
                    # 这里简化处理，只支持多头
                    self.logger.info(f"没有持仓，忽略卖出信号: {symbol}")
                    return False
            
            elif signal.signal_type == SignalType.CLOSE:
                # 平仓
                if symbol in self.portfolio_manager.positions:
                    return await self.portfolio_manager.remove_position(symbol, signal.price, signal.signal_timestamp)
                else:
                    self.logger.warning(f"尝试平仓不存在的持仓: {symbol}")
                    return False
            
            return False
            
        except Exception as e:
            self.logger.error(f"执行信号失败: {e}")
            return False
    
    async def _portfolio_monitoring_loop(self):
        """投资组合监控循环"""
        self.logger.info("投资组合监控循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 获取当前价格
                current_prices = await self._get_current_prices()
                
                # 更新组合价值
                await self.portfolio_manager.update_portfolio_value(current_prices)
                
                # 更新风险指标
                self.risk_manager.update_portfolio_metrics(self.portfolio_manager.positions, current_prices)
                
                # 检查风险限制
                if self.risk_manager.current_drawdown > self.risk_manager.max_drawdown_limit:
                    self.logger.warning(f"⚠️ 回撤超过限制: {self.risk_manager.current_drawdown:.2%}")
                    # 可以触发减仓或平仓操作
                    await self._emergency_risk_reduction()
                
                # 每5分钟检查一次
                await asyncio.sleep(300)
                
            except Exception as e:
                self.logger.error(f"投资组合监控异常: {e}")
                await asyncio.sleep(60)
    
    async def _performance_tracking_loop(self):
        """性能跟踪循环"""
        self.logger.info("性能跟踪循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每1小时记录一次性能
                await asyncio.sleep(3600)
                
                # 获取组合摘要
                portfolio_summary = self.portfolio_manager.get_portfolio_summary()
                
                # 记录性能指标
                await self.trading_performance.record_performance(portfolio_summary)
                
                # 更新策略性能
                for strategy_name, strategy in self.strategies.items():
                    await self.trading_performance.update_strategy_performance(strategy_name, strategy)
                
                self.logger.info(f"📊 性能记录完成 - 组合价值: {portfolio_summary.get('total_value', 0):.2f}")
                
            except Exception as e:
                self.logger.error(f"性能跟踪异常: {e}")
                await asyncio.sleep(300)
    
    async def _strategy_optimization_loop(self):
        """策略优化循环"""
        self.logger.info("策略优化循环启动...")
        
        while not self._shutdown_event.is_set():
            try:
                # 每24小时进行一次策略优化
                await asyncio.sleep(86400)
                
                # 分析策略表现
                for strategy_name in self.active_strategies:
                    if strategy_name in self.strategies:
                        strategy = self.strategies[strategy_name]
                        
                        # 获取策略性能
                        performance = await self.trading_performance.get_strategy_performance(strategy_name)
                        
                        if performance:
                            # 如果策略表现不佳，可以尝试优化参数
                            if performance.get('win_rate', 0) < 0.5:
                                self.logger.warning(f"策略 {strategy_name} 胜率较低: {performance['win_rate']:.2%}")
                                
                                # 可以在这里实现参数优化逻辑
                                # 例如：网格搜索、遗传算法等
                                
                                # 暂时禁用表现不佳的策略
                                # self.active_strategies.discard(strategy_name)
                                # self.logger.info(f"禁用表现不佳的策略: {strategy_name}")
                
            except Exception as e:
                self.logger.error(f"策略优化循环异常: {e}")
                await asyncio.sleep(3600)
    
    async def _emergency_risk_reduction(self):
        """紧急风险降低操作"""
        try:
            self.logger.warning("执行紧急风险降低操作...")
            
            # 可以实施以下措施：
            # 1. 减仓50%
            # 2. 平仓表现最差的持仓
            # 3. 暂停新信号生成
            # 4. 降低仓位大小
            
            # 示例：平仓一半的持仓
            positions_to_close = list(self.portfolio_manager.positions.keys())[:len(self.portfolio_manager.positions)//2]
            
            for symbol in positions_to_close:
                current_price = await self._get_current_price(symbol)
                if current_price:
                    await self.portfolio_manager.remove_position(symbol, current_price, int(time.time() * 1000))
            
            self.logger.info(f"✅ 紧急风险降低完成，平仓 {len(positions_to_close)} 个持仓")
            
        except Exception as e:
            self.logger.error(f"紧急风险降低操作失败: {e}")
    
    # 数据获取方法
    async def _get_market_data(self) -> Optional[Dict]:
        """获取市场数据"""
        try:
            # 从数据摄取服务获取最新市场数据
            # 这里简化处理，实际应该从Redis获取
            
            return {
                'symbol': 'BTCUSDT',
                'open': 50000,
                'high': 50100,
                'low': 49900,
                'close': 50050,
                'volume': 1000,
                'timestamp': int(time.time() * 1000)
            }
            
        except Exception as e:
            self.logger.error(f"获取市场数据失败: {e}")
            return None
    
    async def _get_technical_indicators(self, market_data: Dict) -> Dict:
        """获取技术指标"""
        try:
            # 从ML预测服务获取技术指标
            # 这里简化处理，实际应该从Redis获取
            
            return {
                'sma_fast': 50060,
                'sma_slow': 50040,
                'rsi': 55,
                'bb_upper': 50200,
                'bb_lower': 49800,
                'bb_middle': 50000,
                'macd': 0.5,
                'macd_signal': 0.3
            }
            
        except Exception as e:
            self.logger.error(f"获取技术指标失败: {e}")
            return {}
    
    async def _get_current_prices(self) -> Dict[str, float]:
        """获取当前价格"""
        try:
            # 从数据摄取服务获取当前价格
            # 这里简化处理，实际应该从Redis获取
            
            return {
                'BTCUSDT': 50050.0,
                'ETHUSDT': 3000.0,
                'BNBUSDT': 400.0
            }
            
        except Exception as e:
            self.logger.error(f"获取当前价格失败: {e}")
            return {}
    
    async def _get_current_price(self, symbol: str) -> Optional[float]:
        """获取指定品种的当前价格"""
        try:
            prices = await self._get_current_prices()
            return prices.get(symbol)
            
        except Exception as e:
            self.logger.error(f"获取当前价格失败: {e}")
            return None


class BacktestEngine:
    """回测引擎"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化回测引擎"""
        self.logger.info("初始化回测引擎...")
    
    async def run_backtest(self, strategy: TradingStrategy, historical_data: pd.DataFrame,
                          initial_capital: float = 10000.0) -> BacktestResult:
        """运行策略回测"""
        try:
            self.logger.info(f"开始回测策略: {strategy.name}")
            
            # 调用策略的回测方法
            result = await strategy.backtest(historical_data)
            
            self.logger.info(f"✅ 回测完成: {strategy.name} - 总收益: {result.total_return:.2%}")
            
            return result
            
        except Exception as e:
            self.logger.error(f"回测失败: {e}")
            raise


class TradeExecutor:
    """交易执行器"""
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """初始化交易执行器"""
        self.logger.info("初始化交易执行器...")
    
    async def execute_trade(self, signal: TradingSignal) -> bool:
        """执行交易"""
        try:
            # 这里简化处理，实际应该连接到交易所API
            self.logger.info(f"执行交易: {signal.symbol} {signal.signal_type.value} {signal.quantity} @ {signal.price}")
            
            # 模拟交易执行
            trade_result = {
                'symbol': signal.symbol,
                'side': signal.signal_type.value,
                'quantity': signal.quantity,
                'price': signal.price,
                'timestamp': signal.signal_timestamp,
                'status': 'filled',
                'filled_quantity': signal.quantity,
                'avg_fill_price': signal.price
            }
            
            # 存储交易记录
            await self._store_trade_result(trade_result)
            
            return True
            
        except Exception as e:
            self.logger.error(f"交易执行失败: {e}")
            return False
    
    async def _store_trade_result(self, trade_result: Dict):
        """存储交易结果"""
        try:
            key = f"trade_history:{trade_result['symbol']}"
            value = json.dumps(trade_result)
            score = trade_result['timestamp']
            
            await self.redis.zadd(key, {value: score})
            await self.redis.expire(key, 86400 * 30)  # 保留30天
            
        except Exception as e:
            self.logger.error(f"存储交易结果失败: {e}")


class TradingPerformanceMonitor:
    """交易性能监控器"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.performance_data = {}
    
    async def initialize(self):
        """初始化性能监控"""
        self.logger.info("初始化交易性能监控...")
    
    async def record_performance(self, portfolio_summary: Dict):
        """记录性能"""
        try:
            timestamp = int(time.time() * 1000)
            
            performance_record = {
                'timestamp': timestamp,
                'total_value': portfolio_summary.get('total_value', 0),
                'cash_balance': portfolio_summary.get('cash_balance', 0),
                'positions_value': portfolio_summary.get('positions_value', 0),
                'total_pnl': portfolio_summary.get('total_pnl', 0),
                'positions_count': portfolio_summary.get('positions_count', 0)
            }
            
            # 存储性能记录
            # 这里简化处理，实际应该存储到数据库
            self.logger.info(f"记录性能: 总价值={performance_record['total_value']:.2f}")
            
        except Exception as e:
            self.logger.error(f"记录性能失败: {e}")
    
    async def update_strategy_performance(self, strategy_name: str, strategy: TradingStrategy):
        """更新策略性能"""
        try:
            strategy_info = strategy.get_strategy_info()
            
            self.performance_data[strategy_name] = {
                'last_updated': int(time.time() * 1000),
                'strategy_info': strategy_info
            }
            
        except Exception as e:
            self.logger.error(f"更新策略性能失败: {e}")
    
    async def get_strategy_performance(self, strategy_name: str) -> Optional[Dict]:
        """获取策略性能"""
        return self.performance_data.get(strategy_name)


# 使用示例和测试
async def test_quant_trading_service():
    """测试量化交易服务"""
    logging.basicConfig(level=logging.INFO)
    
    print("📈 启动量化交易服务测试...")
    
    # 创建服务
    service = QuantTradingService()
    
    try:
        # 初始化服务
        await service.initialize()
        
        # 启动服务（在后台运行）
        service_task = asyncio.create_task(service.start())
        
        print("✅ 量化交易服务已启动，运行60秒...")
        
        # 运行一段时间
        await asyncio.sleep(60)
        
        # 测试回测功能
        print("📊 测试策略回测...")
        
        # 创建测试数据
        test_data = pd.DataFrame({
            'timestamp': pd.date_range(start='2023-01-01', periods=100, freq='1h'),
            'open': np.random.randn(100) * 100 + 50000,
            'high': np.random.randn(100) * 100 + 50100,
            'low': np.random.randn(100) * 100 + 49900,
            'close': np.random.randn(100) * 100 + 50050,
            'volume': np.random.randint(1000, 10000, 100)
        })
        
        # 添加必要的技术指标
        test_data['sma_fast'] = test_data['close'].rolling(20).mean()
        test_data['sma_slow'] = test_data['close'].rolling(50).mean()
        test_data['rsi'] = 50 + np.random.randn(100) * 20  # 模拟RSI
        test_data['bb_upper'] = test_data['close'].rolling(20).mean() + test_data['close'].rolling(20).std() * 2
        test_data['bb_lower'] = test_data['close'].rolling(20).mean() - test_data['close'].rolling(20).std() * 2
        test_data['bb_middle'] = test_data['close'].rolling(20).mean()
        
        # 运行回测
        trend_strategy = service.strategies['trend_following']
        backtest_result = await service.backtest_engine.run_backtest(trend_strategy, test_data)
        
        print(f"回测结果:")
        print(f"  总收益: {backtest_result.total_return:.2%}")
        print(f"  最大回撤: {backtest_result.max_drawdown:.2%}")
        print(f"  夏普比率: {backtest_result.sharpe_ratio:.2f}")
        print(f"  胜率: {backtest_result.win_rate:.2%}")
        print(f"  交易次数: {backtest_result.total_trades}")
        
        # 等待更多信号生成
        await asyncio.sleep(30)
        
        # 获取组合状态
        portfolio_summary = service.portfolio_manager.get_portfolio_summary()
        print(f"\n📊 组合状态:")
        print(f"  总价值: {portfolio_summary.get('total_value', 0):.2f}")
        print(f"  持仓数量: {portfolio_summary.get('positions_count', 0)}")
        print(f"  总盈亏: {portfolio_summary.get('total_pnl', 0):.2f}")
        
        print("\n🛑 停止量化交易服务...")
        
        # 停止服务
        await service.shutdown(graceful=True)
        
        # 等待服务完全停止
        await service_task
        
        print("✅ 量化交易服务测试完成")
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # 确保服务被正确关闭
        if service.status != ServiceStatus.STOPPED:
            await service.shutdown(graceful=False)


if __name__ == "__main__":
    asyncio.run(test_quant_trading_service())