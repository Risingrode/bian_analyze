"""
回测引擎
支持策略回测、绩效评估、风险分析
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Callable, Optional
import logging
from datetime import datetime
from dataclasses import dataclass, field
import warnings
warnings.filterwarnings('ignore')


@dataclass
class Trade:
    """交易记录"""
    entry_time: datetime
    entry_price: float
    exit_time: datetime = None
    exit_price: float = None
    quantity: float = 0
    direction: str = "LONG"  # LONG or SHORT
    pnl: float = 0
    pnl_percent: float = 0
    commission: float = 0
    
    def close(self, exit_time: datetime, exit_price: float, commission_rate: float = 0.001):
        """平仓"""
        self.exit_time = exit_time
        self.exit_price = exit_price
        
        if self.direction == "LONG":
            self.pnl = (exit_price - self.entry_price) * self.quantity
        else:
            self.pnl = (self.entry_price - exit_price) * self.quantity
        
        self.pnl_percent = (self.pnl / (self.entry_price * self.quantity)) * 100
        
        # 计算手续费
        self.commission = (self.entry_price + exit_price) * self.quantity * commission_rate
        self.pnl -= self.commission


@dataclass
class BacktestConfig:
    """回测配置"""
    initial_capital: float = 10000
    commission_rate: float = 0.001  # 0.1%
    slippage: float = 0.0005  # 0.05%
    position_size: float = 0.95  # 95%仓位
    max_positions: int = 1
    leverage: float = 1.0
    enable_short: bool = False


@dataclass
class BacktestResult:
    """回测结果"""
    config: BacktestConfig
    trades: List[Trade] = field(default_factory=list)
    equity_curve: pd.Series = None
    metrics: Dict = field(default_factory=dict)
    
    def calculate_metrics(self):
        """计算绩效指标"""
        if not self.trades:
            return
        
        # 筛选已完成的交易
        closed_trades = [t for t in self.trades if t.exit_time is not None]
        
        if not closed_trades:
            return
        
        # 基础指标
        total_trades = len(closed_trades)
        winning_trades = [t for t in closed_trades if t.pnl > 0]
        losing_trades = [t for t in closed_trades if t.pnl <= 0]
        
        win_rate = len(winning_trades) / total_trades if total_trades > 0 else 0
        
        total_pnl = sum(t.pnl for t in closed_trades)
        total_commission = sum(t.commission for t in closed_trades)
        net_pnl = total_pnl - total_commission
        
        avg_win = np.mean([t.pnl for t in winning_trades]) if winning_trades else 0
        avg_loss = np.mean([abs(t.pnl) for t in losing_trades]) if losing_trades else 0
        
        # 盈亏比
        profit_factor = abs(avg_win / avg_loss) if avg_loss != 0 else 0
        
        # 最大回撤
        if self.equity_curve is not None and len(self.equity_curve) > 0:
            cummax = self.equity_curve.cummax()
            drawdown = (self.equity_curve - cummax) / cummax
            max_drawdown = drawdown.min()
            max_drawdown_duration = self._calculate_max_drawdown_duration(drawdown)
        else:
            max_drawdown = 0
            max_drawdown_duration = 0
        
        # 收益率
        initial_capital = self.config.initial_capital
        final_capital = initial_capital + net_pnl
        total_return = (final_capital - initial_capital) / initial_capital
        
        # 夏普比率（简化版）
        if self.equity_curve is not None and len(self.equity_curve) > 1:
            returns = self.equity_curve.pct_change().dropna()
            sharpe_ratio = (returns.mean() / returns.std()) * np.sqrt(252) if returns.std() != 0 else 0
        else:
            sharpe_ratio = 0
        
        # 索提诺比率
        if self.equity_curve is not None and len(self.equity_curve) > 1:
            returns = self.equity_curve.pct_change().dropna()
            downside_returns = returns[returns < 0]
            downside_std = downside_returns.std()
            sortino_ratio = (returns.mean() / downside_std) * np.sqrt(252) if downside_std != 0 else 0
        else:
            sortino_ratio = 0
        
        # 卡玛比率
        calmar_ratio = abs(total_return / max_drawdown) if max_drawdown != 0 else 0
        
        # 连续盈亏
        max_consecutive_wins = self._calculate_max_consecutive(closed_trades, True)
        max_consecutive_losses = self._calculate_max_consecutive(closed_trades, False)
        
        # 最大单笔盈亏
        max_win = max([t.pnl for t in closed_trades])
        max_loss = min([t.pnl for t in closed_trades])
        
        # 平均持仓时间
        holding_times = [(t.exit_time - t.entry_time).total_seconds() / 3600 for t in closed_trades]
        avg_holding_time = np.mean(holding_times) if holding_times else 0
        
        self.metrics = {
            'total_trades': total_trades,
            'winning_trades': len(winning_trades),
            'losing_trades': len(losing_trades),
            'win_rate': win_rate,
            'total_pnl': total_pnl,
            'net_pnl': net_pnl,
            'total_commission': total_commission,
            'total_return': total_return,
            'total_return_percent': total_return * 100,
            'avg_win': avg_win,
            'avg_loss': avg_loss,
            'profit_factor': profit_factor,
            'max_drawdown': max_drawdown,
            'max_drawdown_percent': max_drawdown * 100,
            'max_drawdown_duration': max_drawdown_duration,
            'sharpe_ratio': sharpe_ratio,
            'sortino_ratio': sortino_ratio,
            'calmar_ratio': calmar_ratio,
            'max_consecutive_wins': max_consecutive_wins,
            'max_consecutive_losses': max_consecutive_losses,
            'max_win': max_win,
            'max_loss': max_loss,
            'avg_holding_time_hours': avg_holding_time,
            'initial_capital': initial_capital,
            'final_capital': final_capital
        }
    
    def _calculate_max_drawdown_duration(self, drawdown: pd.Series) -> int:
        """计算最大回撤持续时间"""
        is_drawdown = drawdown < 0
        drawdown_periods = []
        current_period = 0
        
        for dd in is_drawdown:
            if dd:
                current_period += 1
            else:
                if current_period > 0:
                    drawdown_periods.append(current_period)
                current_period = 0
        
        return max(drawdown_periods) if drawdown_periods else 0
    
    def _calculate_max_consecutive(self, trades: List[Trade], is_win: bool) -> int:
        """计算最大连续盈亏次数"""
        max_consecutive = 0
        current_consecutive = 0
        
        for trade in trades:
            if (is_win and trade.pnl > 0) or (not is_win and trade.pnl <= 0):
                current_consecutive += 1
                max_consecutive = max(max_consecutive, current_consecutive)
            else:
                current_consecutive = 0
        
        return max_consecutive
    
    def print_summary(self):
        """打印回测摘要"""
        if not self.metrics:
            self.calculate_metrics()
        
        print("\n" + "="*80)
        print("回测结果摘要".center(80))
        print("="*80)
        
        print(f"\n【交易统计】")
        print(f"  总交易次数: {self.metrics['total_trades']}")
        print(f"  盈利交易: {self.metrics['winning_trades']}")
        print(f"  亏损交易: {self.metrics['losing_trades']}")
        print(f"  胜率: {self.metrics['win_rate']:.2%}")
        
        print(f"\n【收益统计】")
        print(f"  初始资金: ${self.metrics['initial_capital']:,.2f}")
        print(f"  最终资金: ${self.metrics['final_capital']:,.2f}")
        print(f"  总收益: ${self.metrics['net_pnl']:,.2f}")
        print(f"  收益率: {self.metrics['total_return_percent']:.2f}%")
        print(f"  总手续费: ${self.metrics['total_commission']:,.2f}")
        
        print(f"\n【风险统计】")
        print(f"  最大回撤: {self.metrics['max_drawdown_percent']:.2f}%")
        print(f"  最大回撤持续: {self.metrics['max_drawdown_duration']} 个周期")
        print(f"  夏普比率: {self.metrics['sharpe_ratio']:.2f}")
        print(f"  索提诺比率: {self.metrics['sortino_ratio']:.2f}")
        print(f"  卡玛比率: {self.metrics['calmar_ratio']:.2f}")
        
        print(f"\n【交易统计】")
        print(f"  平均盈利: ${self.metrics['avg_win']:.2f}")
        print(f"  平均亏损: ${self.metrics['avg_loss']:.2f}")
        print(f"  盈亏比: {self.metrics['profit_factor']:.2f}")
        print(f"  最大单笔盈利: ${self.metrics['max_win']:.2f}")
        print(f"  最大单笔亏损: ${self.metrics['max_loss']:.2f}")
        print(f"  最大连续盈利: {self.metrics['max_consecutive_wins']}")
        print(f"  最大连续亏损: {self.metrics['max_consecutive_losses']}")
        print(f"  平均持仓时间: {self.metrics['avg_holding_time_hours']:.1f} 小时")
        
        print("\n" + "="*80 + "\n")


class BacktestEngine:
    """回测引擎"""
    
    def __init__(self, config: BacktestConfig = None):
        """
        初始化回测引擎
        
        Args:
            config: 回测配置
        """
        self.logger = logging.getLogger(__name__)
        self.config = config or BacktestConfig()
        
        self.capital = self.config.initial_capital
        self.positions = []
        self.trades = []
        self.equity_curve = []
        
    def run(self, data: pd.DataFrame, strategy: Callable) -> BacktestResult:
        """
        运行回测
        
        Args:
            data: K线数据
            strategy: 策略函数，接收(data, index, positions)，返回信号('BUY', 'SELL', 'HOLD')
            
        Returns:
            回测结果
        """
        self.logger.info("开始回测...")
        
        # 重置状态
        self.capital = self.config.initial_capital
        self.positions = []
        self.trades = []
        self.equity_curve = []
        
        # 确保数据有时间索引
        if not isinstance(data.index, pd.DatetimeIndex):
            data.index = pd.date_range(start='2020-01-01', periods=len(data), freq='1h')
        
        # 逐条K线回测
        for i in range(len(data)):
            current_time = data.index[i]
            current_price = data['close'].iloc[i]
            
            # 应用滑点
            buy_price = current_price * (1 + self.config.slippage)
            sell_price = current_price * (1 - self.config.slippage)
            
            # 获取当前可用数据
            current_data = data.iloc[:i+1]
            
            # 生成信号
            try:
                signal = strategy(current_data, i, self.positions)
            except Exception as e:
                self.logger.error(f"策略执行失败: {e}")
                signal = 'HOLD'
            
            # 执行信号
            if signal == 'BUY' and len(self.positions) < self.config.max_positions:
                self._open_position(current_time, buy_price)
            
            elif signal == 'SELL' and self.positions:
                self._close_position(current_time, sell_price)
            
            # 记录权益曲线
            position_value = sum(p['quantity'] * current_price for p in self.positions)
            total_equity = self.capital + position_value
            self.equity_curve.append(total_equity)
        
        # 平掉所有未平仓位
        if self.positions:
            final_time = data.index[-1]
            final_price = data['close'].iloc[-1]
            while self.positions:
                self._close_position(final_time, final_price)
        
        # 创建回测结果
        result = BacktestResult(
            config=self.config,
            trades=self.trades,
            equity_curve=pd.Series(self.equity_curve, index=data.index)
        )
        result.calculate_metrics()
        
        self.logger.info(f"回测完成 - 总收益率: {result.metrics.get('total_return_percent', 0):.2f}%")
        
        return result
    
    def _open_position(self, entry_time: datetime, entry_price: float):
        """开仓"""
        # 计算仓位大小
        available_capital = self.capital * self.config.position_size
        quantity = (available_capital * self.config.leverage) / entry_price
        
        cost = quantity * entry_price / self.config.leverage
        
        if cost <= self.capital:
            self.capital -= cost
            
            # 创建持仓
            position = {
                'entry_time': entry_time,
                'entry_price': entry_price,
                'quantity': quantity,
                'direction': 'LONG'
            }
            self.positions.append(position)
            
            # 创建交易记录
            trade = Trade(
                entry_time=entry_time,
                entry_price=entry_price,
                quantity=quantity,
                direction='LONG'
            )
            self.trades.append(trade)
            
            self.logger.debug(f"开仓: {quantity:.6f} @ {entry_price:.2f}")
    
    def _close_position(self, exit_time: datetime, exit_price: float):
        """平仓"""
        if not self.positions:
            return
        
        # FIFO：平掉第一个仓位
        position = self.positions.pop(0)
        
        # 获取对应的交易记录
        trade = None
        for t in self.trades:
            if (t.entry_time == position['entry_time'] and 
                t.entry_price == position['entry_price'] and
                t.exit_time is None):
                trade = t
                break
        
        if trade:
            # 计算收益
            revenue = position['quantity'] * exit_price / self.config.leverage
            self.capital += revenue
            
            # 更新交易记录
            trade.close(exit_time, exit_price, self.config.commission_rate)
            
            self.logger.debug(f"平仓: {position['quantity']:.6f} @ {exit_price:.2f}, PnL: {trade.pnl:.2f}")
    
    def optimize_parameters(self, data: pd.DataFrame, 
                           strategy_generator: Callable,
                           param_grid: Dict[str, List]) -> Dict:
        """
        参数优化
        
        Args:
            data: K线数据
            strategy_generator: 策略生成器，接收参数字典，返回策略函数
            param_grid: 参数网格，如 {'period': [10, 20, 30], 'threshold': [0.5, 1.0]}
            
        Returns:
            优化结果
        """
        self.logger.info("开始参数优化...")
        
        # 生成所有参数组合
        from itertools import product
        
        param_names = list(param_grid.keys())
        param_values = list(param_grid.values())
        param_combinations = list(product(*param_values))
        
        results = []
        
        for combo in param_combinations:
            params = dict(zip(param_names, combo))
            
            try:
                # 生成策略
                strategy = strategy_generator(**params)
                
                # 运行回测
                result = self.run(data, strategy)
                
                results.append({
                    'params': params,
                    'metrics': result.metrics,
                    'sharpe_ratio': result.metrics.get('sharpe_ratio', 0),
                    'total_return': result.metrics.get('total_return_percent', 0),
                    'max_drawdown': result.metrics.get('max_drawdown_percent', 0)
                })
                
                self.logger.info(f"参数 {params}: 收益率 {result.metrics.get('total_return_percent', 0):.2f}%, "
                               f"夏普 {result.metrics.get('sharpe_ratio', 0):.2f}")
            
            except Exception as e:
                self.logger.error(f"参数 {params} 回测失败: {e}")
        
        # 按夏普比率排序
        results.sort(key=lambda x: x['sharpe_ratio'], reverse=True)
        
        self.logger.info(f"参数优化完成 - 最佳参数: {results[0]['params']}")
        
        return {
            'best_params': results[0]['params'],
            'best_metrics': results[0]['metrics'],
            'all_results': results
        }


def simple_ma_crossover_strategy(data: pd.DataFrame, index: int, 
                                 positions: List, fast_period: int = 10,
                                 slow_period: int = 30) -> str:
    """
    简单的均线交叉策略（示例）
    
    Args:
        data: K线数据
        index: 当前索引
        positions: 当前持仓
        fast_period: 快速均线周期
        slow_period: 慢速均线周期
        
    Returns:
        信号 ('BUY', 'SELL', 'HOLD')
    """
    if index < slow_period:
        return 'HOLD'
    
    # 计算均线
    fast_ma = data['close'].rolling(window=fast_period).mean()
    slow_ma = data['close'].rolling(window=slow_period).mean()
    
    fast_current = fast_ma.iloc[index]
    fast_prev = fast_ma.iloc[index - 1]
    slow_current = slow_ma.iloc[index]
    slow_prev = slow_ma.iloc[index - 1]
    
    # 金叉
    if fast_prev <= slow_prev and fast_current > slow_current and not positions:
        return 'BUY'
    
    # 死叉
    elif fast_prev >= slow_prev and fast_current < slow_current and positions:
        return 'SELL'
    
    return 'HOLD'


def run_backtest_example(data: pd.DataFrame) -> BacktestResult:
    """
    运行回测示例
    
    Args:
        data: K线数据
        
    Returns:
        回测结果
    """
    # 配置
    config = BacktestConfig(
        initial_capital=10000,
        commission_rate=0.001,
        slippage=0.0005,
        position_size=0.95
    )
    
    # 创建引擎
    engine = BacktestEngine(config)
    
    # 运行回测
    result = engine.run(data, simple_ma_crossover_strategy)
    
    # 打印摘要
    result.print_summary()
    
    return result


