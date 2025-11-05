"""
量化交易策略模块
包含网格交易、马丁格尔、趋势跟踪、均值回归等多种策略
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional
import logging
from dataclasses import dataclass
from enum import Enum
from datetime import datetime


class OrderType(Enum):
    """订单类型"""
    BUY = "买入"
    SELL = "卖出"


class OrderStatus(Enum):
    """订单状态"""
    PENDING = "待执行"
    FILLED = "已成交"
    CANCELLED = "已取消"


@dataclass
class Order:
    """订单"""
    symbol: str
    order_type: OrderType
    price: float
    quantity: float
    status: OrderStatus = OrderStatus.PENDING
    timestamp: datetime = None
    order_id: str = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()
        if self.order_id is None:
            self.order_id = f"{self.symbol}_{self.timestamp.strftime('%Y%m%d%H%M%S')}"


@dataclass
class Position:
    """持仓"""
    symbol: str
    quantity: float
    entry_price: float
    current_price: float
    
    @property
    def value(self) -> float:
        """持仓价值"""
        return self.quantity * self.current_price
    
    @property
    def pnl(self) -> float:
        """盈亏"""
        return (self.current_price - self.entry_price) * self.quantity
    
    @property
    def pnl_percent(self) -> float:
        """盈亏百分比"""
        return ((self.current_price - self.entry_price) / self.entry_price) * 100


class GridTradingStrategy:
    """网格交易策略"""
    
    def __init__(self, symbol: str, initial_capital: float,
                 grid_num: int = 10, price_range: Tuple[float, float] = None,
                 grid_spacing_percent: float = None):
        """
        初始化网格交易策略
        
        Args:
            symbol: 交易对
            initial_capital: 初始资金
            grid_num: 网格数量
            price_range: 价格范围 (最低价, 最高价)
            grid_spacing_percent: 网格间距百分比（如果不指定price_range）
        """
        self.logger = logging.getLogger(__name__)
        self.symbol = symbol
        self.initial_capital = initial_capital
        self.capital = initial_capital
        self.grid_num = grid_num
        self.price_range = price_range
        self.grid_spacing_percent = grid_spacing_percent or 2.0
        
        self.grid_levels = []
        self.grid_orders = []
        self.positions = []
        self.trades = []
        self.initialized = False
    
    def initialize(self, current_price: float):
        """
        初始化网格
        
        Args:
            current_price: 当前价格
        """
        if self.price_range:
            low_price, high_price = self.price_range
        else:
            # 基于当前价格和间距百分比计算范围
            total_range = current_price * (self.grid_spacing_percent / 100) * self.grid_num
            low_price = current_price - total_range / 2
            high_price = current_price + total_range / 2
        
        # 生成网格价格水平
        self.grid_levels = np.linspace(low_price, high_price, self.grid_num + 1)
        
        # 在每个网格价格上设置买单和卖单
        quantity_per_grid = (self.initial_capital / len(self.grid_levels)) / current_price
        
        for i, price in enumerate(self.grid_levels):
            if price < current_price:
                # 低于当前价格：设置买单
                order = Order(
                    symbol=self.symbol,
                    order_type=OrderType.BUY,
                    price=price,
                    quantity=quantity_per_grid
                )
                self.grid_orders.append(order)
            elif price > current_price:
                # 高于当前价格：设置卖单（需要先持仓）
                pass  # 卖单在买入后创建
        
        self.initialized = True
        self.logger.info(f"网格初始化完成：{len(self.grid_levels)}个价格水平，范围 {low_price:.2f} - {high_price:.2f}")
    
    def update(self, current_price: float) -> List[Order]:
        """
        更新网格状态并执行交易
        
        Args:
            current_price: 当前价格
            
        Returns:
            执行的订单列表
        """
        if not self.initialized:
            self.initialize(current_price)
        
        executed_orders = []
        
        # 检查待执行的订单
        for order in self.grid_orders:
            if order.status == OrderStatus.PENDING:
                # 买单：当前价格低于或等于订单价格
                if order.order_type == OrderType.BUY and current_price <= order.price:
                    self._execute_order(order, current_price)
                    executed_orders.append(order)
                    
                    # 买入后，在上一个网格价格设置卖单
                    idx = np.where(self.grid_levels == order.price)[0]
                    if len(idx) > 0 and idx[0] < len(self.grid_levels) - 1:
                        sell_price = self.grid_levels[idx[0] + 1]
                        sell_order = Order(
                            symbol=self.symbol,
                            order_type=OrderType.SELL,
                            price=sell_price,
                            quantity=order.quantity
                        )
                        self.grid_orders.append(sell_order)
                
                # 卖单：当前价格高于或等于订单价格
                elif order.order_type == OrderType.SELL and current_price >= order.price:
                    self._execute_order(order, current_price)
                    executed_orders.append(order)
                    
                    # 卖出后，在下一个网格价格设置买单
                    idx = np.where(self.grid_levels == order.price)[0]
                    if len(idx) > 0 and idx[0] > 0:
                        buy_price = self.grid_levels[idx[0] - 1]
                        buy_order = Order(
                            symbol=self.symbol,
                            order_type=OrderType.BUY,
                            price=buy_price,
                            quantity=order.quantity
                        )
                        self.grid_orders.append(buy_order)
        
        return executed_orders
    
    def _execute_order(self, order: Order, execution_price: float):
        """执行订单"""
        order.status = OrderStatus.FILLED
        order.price = execution_price
        
        if order.order_type == OrderType.BUY:
            # 买入
            cost = order.quantity * execution_price
            if cost <= self.capital:
                self.capital -= cost
                
                # 添加持仓
                position = Position(
                    symbol=self.symbol,
                    quantity=order.quantity,
                    entry_price=execution_price,
                    current_price=execution_price
                )
                self.positions.append(position)
                
                self.trades.append({
                    'type': 'BUY',
                    'price': execution_price,
                    'quantity': order.quantity,
                    'cost': cost,
                    'timestamp': order.timestamp
                })
                
                self.logger.info(f"买入: {order.quantity:.6f} @ {execution_price:.2f}")
        
        else:  # SELL
            # 卖出（FIFO）
            remaining_qty = order.quantity
            revenue = 0
            
            for position in self.positions[:]:
                if remaining_qty <= 0:
                    break
                
                sell_qty = min(position.quantity, remaining_qty)
                revenue += sell_qty * execution_price
                
                self.capital += sell_qty * execution_price
                remaining_qty -= sell_qty
                position.quantity -= sell_qty
                
                if position.quantity == 0:
                    self.positions.remove(position)
            
            self.trades.append({
                'type': 'SELL',
                'price': execution_price,
                'quantity': order.quantity - remaining_qty,
                'revenue': revenue,
                'timestamp': order.timestamp
            })
            
            self.logger.info(f"卖出: {order.quantity - remaining_qty:.6f} @ {execution_price:.2f}")
    
    def get_status(self, current_price: float) -> Dict:
        """获取策略状态"""
        # 更新持仓价格
        for pos in self.positions:
            pos.current_price = current_price
        
        total_position_value = sum(pos.value for pos in self.positions)
        total_pnl = sum(pos.pnl for pos in self.positions)
        total_value = self.capital + total_position_value
        
        return {
            'capital': self.capital,
            'position_value': total_position_value,
            'total_value': total_value,
            'total_pnl': total_pnl,
            'pnl_percent': ((total_value - self.initial_capital) / self.initial_capital) * 100,
            'num_positions': len(self.positions),
            'num_trades': len(self.trades),
            'grid_levels': self.grid_levels.tolist(),
            'pending_orders': len([o for o in self.grid_orders if o.status == OrderStatus.PENDING])
        }


class MartingaleStrategy:
    """马丁格尔策略（倍投策略）"""
    
    def __init__(self, symbol: str, initial_capital: float,
                 base_position_size: float, multiplier: float = 2.0,
                 max_rounds: int = 5):
        """
        初始化马丁格尔策略
        
        Args:
            symbol: 交易对
            initial_capital: 初始资金
            base_position_size: 基础仓位大小（比例）
            multiplier: 倍数
            max_rounds: 最大加仓次数
        """
        self.logger = logging.getLogger(__name__)
        self.symbol = symbol
        self.initial_capital = initial_capital
        self.capital = initial_capital
        self.base_position_size = base_position_size
        self.multiplier = multiplier
        self.max_rounds = max_rounds
        
        self.positions = []
        self.trades = []
        self.current_round = 0
        self.entry_price = None
    
    def should_open_position(self, current_price: float, signal: str) -> bool:
        """是否开仓"""
        return len(self.positions) == 0 and signal in ['BUY', 'STRONG_BUY']
    
    def should_add_position(self, current_price: float, drop_threshold: float = 5.0) -> bool:
        """是否加仓（价格下跌时）"""
        if not self.positions or self.current_round >= self.max_rounds:
            return False
        
        avg_entry = np.mean([p.entry_price for p in self.positions])
        drop_percent = ((current_price - avg_entry) / avg_entry) * 100
        
        return drop_percent < -drop_threshold
    
    def open_position(self, current_price: float):
        """开仓"""
        quantity = (self.capital * self.base_position_size) / current_price
        cost = quantity * current_price
        
        if cost <= self.capital:
            self.capital -= cost
            
            position = Position(
                symbol=self.symbol,
                quantity=quantity,
                entry_price=current_price,
                current_price=current_price
            )
            self.positions.append(position)
            self.entry_price = current_price
            self.current_round = 1
            
            self.trades.append({
                'type': 'OPEN',
                'round': self.current_round,
                'price': current_price,
                'quantity': quantity,
                'cost': cost,
                'timestamp': datetime.now()
            })
            
            self.logger.info(f"开仓 Round {self.current_round}: {quantity:.6f} @ {current_price:.2f}")
    
    def add_position(self, current_price: float):
        """加仓"""
        if self.current_round >= self.max_rounds:
            return
        
        self.current_round += 1
        position_multiplier = self.multiplier ** (self.current_round - 1)
        quantity = (self.capital * self.base_position_size * position_multiplier) / current_price
        cost = quantity * current_price
        
        if cost <= self.capital:
            self.capital -= cost
            
            position = Position(
                symbol=self.symbol,
                quantity=quantity,
                entry_price=current_price,
                current_price=current_price
            )
            self.positions.append(position)
            
            self.trades.append({
                'type': 'ADD',
                'round': self.current_round,
                'price': current_price,
                'quantity': quantity,
                'cost': cost,
                'timestamp': datetime.now()
            })
            
            self.logger.info(f"加仓 Round {self.current_round}: {quantity:.6f} @ {current_price:.2f}")
    
    def close_all_positions(self, current_price: float):
        """平仓"""
        if not self.positions:
            return
        
        total_quantity = sum(p.quantity for p in self.positions)
        revenue = total_quantity * current_price
        self.capital += revenue
        
        avg_entry = np.mean([p.entry_price for p in self.positions])
        pnl = (current_price - avg_entry) * total_quantity
        
        self.trades.append({
            'type': 'CLOSE',
            'price': current_price,
            'quantity': total_quantity,
            'revenue': revenue,
            'pnl': pnl,
            'timestamp': datetime.now()
        })
        
        self.positions = []
        self.current_round = 0
        self.entry_price = None
        
        self.logger.info(f"平仓: {total_quantity:.6f} @ {current_price:.2f}, PnL: {pnl:.2f}")
    
    def get_status(self, current_price: float) -> Dict:
        """获取策略状态"""
        for pos in self.positions:
            pos.current_price = current_price
        
        total_position_value = sum(pos.value for pos in self.positions)
        total_pnl = sum(pos.pnl for pos in self.positions)
        total_value = self.capital + total_position_value
        
        return {
            'capital': self.capital,
            'position_value': total_position_value,
            'total_value': total_value,
            'total_pnl': total_pnl,
            'pnl_percent': ((total_value - self.initial_capital) / self.initial_capital) * 100,
            'current_round': self.current_round,
            'num_positions': len(self.positions),
            'avg_entry_price': np.mean([p.entry_price for p in self.positions]) if self.positions else None
        }


class TrendFollowingStrategy:
    """趋势跟踪策略"""
    
    def __init__(self, symbol: str, initial_capital: float,
                 fast_period: int = 10, slow_period: int = 30,
                 position_size: float = 0.95):
        """
        初始化趋势跟踪策略
        
        Args:
            symbol: 交易对
            initial_capital: 初始资金
            fast_period: 快速均线周期
            slow_period: 慢速均线周期
            position_size: 仓位大小（比例）
        """
        self.logger = logging.getLogger(__name__)
        self.symbol = symbol
        self.initial_capital = initial_capital
        self.capital = initial_capital
        self.fast_period = fast_period
        self.slow_period = slow_period
        self.position_size = position_size
        
        self.position = None
        self.trades = []
        self.signals = []
    
    def generate_signal(self, data: pd.DataFrame) -> str:
        """
        生成交易信号
        
        Args:
            data: K线数据
            
        Returns:
            信号 ('BUY', 'SELL', 'HOLD')
        """
        if len(data) < self.slow_period:
            return 'HOLD'
        
        # 计算均线
        fast_ma = data['close'].rolling(window=self.fast_period).mean()
        slow_ma = data['close'].rolling(window=self.slow_period).mean()
        
        # 当前和前一个周期的均线值
        fast_current = fast_ma.iloc[-1]
        fast_prev = fast_ma.iloc[-2]
        slow_current = slow_ma.iloc[-1]
        slow_prev = slow_ma.iloc[-2]
        
        # 金叉：快线上穿慢线
        if fast_prev <= slow_prev and fast_current > slow_current:
            signal = 'BUY'
        # 死叉：快线下穿慢线
        elif fast_prev >= slow_prev and fast_current < slow_current:
            signal = 'SELL'
        else:
            signal = 'HOLD'
        
        self.signals.append({
            'signal': signal,
            'fast_ma': fast_current,
            'slow_ma': slow_current,
            'price': data['close'].iloc[-1],
            'timestamp': data.index[-1] if isinstance(data.index, pd.DatetimeIndex) else datetime.now()
        })
        
        return signal
    
    def execute_signal(self, signal: str, current_price: float):
        """执行信号"""
        if signal == 'BUY' and self.position is None:
            # 买入
            quantity = (self.capital * self.position_size) / current_price
            cost = quantity * current_price
            
            if cost <= self.capital:
                self.capital -= cost
                self.position = Position(
                    symbol=self.symbol,
                    quantity=quantity,
                    entry_price=current_price,
                    current_price=current_price
                )
                
                self.trades.append({
                    'type': 'BUY',
                    'price': current_price,
                    'quantity': quantity,
                    'cost': cost,
                    'timestamp': datetime.now()
                })
                
                self.logger.info(f"买入: {quantity:.6f} @ {current_price:.2f}")
        
        elif signal == 'SELL' and self.position is not None:
            # 卖出
            revenue = self.position.quantity * current_price
            self.capital += revenue
            
            pnl = self.position.pnl
            pnl_percent = self.position.pnl_percent
            
            self.trades.append({
                'type': 'SELL',
                'price': current_price,
                'quantity': self.position.quantity,
                'revenue': revenue,
                'pnl': pnl,
                'pnl_percent': pnl_percent,
                'timestamp': datetime.now()
            })
            
            self.logger.info(f"卖出: {self.position.quantity:.6f} @ {current_price:.2f}, PnL: {pnl:.2f} ({pnl_percent:.2f}%)")
            
            self.position = None
    
    def update(self, data: pd.DataFrame) -> str:
        """
        更新策略
        
        Args:
            data: K线数据
            
        Returns:
            执行的信号
        """
        signal = self.generate_signal(data)
        current_price = data['close'].iloc[-1]
        
        self.execute_signal(signal, current_price)
        
        # 更新持仓价格
        if self.position:
            self.position.current_price = current_price
        
        return signal
    
    def get_status(self, current_price: float) -> Dict:
        """获取策略状态"""
        if self.position:
            self.position.current_price = current_price
            position_value = self.position.value
            pnl = self.position.pnl
        else:
            position_value = 0
            pnl = 0
        
        total_value = self.capital + position_value
        
        return {
            'capital': self.capital,
            'position_value': position_value,
            'total_value': total_value,
            'total_pnl': pnl,
            'pnl_percent': ((total_value - self.initial_capital) / self.initial_capital) * 100,
            'has_position': self.position is not None,
            'num_trades': len(self.trades),
            'num_signals': len(self.signals)
        }


class MeanReversionStrategy:
    """均值回归策略"""
    
    def __init__(self, symbol: str, initial_capital: float,
                 lookback_period: int = 20, num_std: float = 2.0,
                 position_size: float = 0.95):
        """
        初始化均值回归策略
        
        Args:
            symbol: 交易对
            initial_capital: 初始资金
            lookback_period: 回看周期
            num_std: 标准差倍数
            position_size: 仓位大小
        """
        self.logger = logging.getLogger(__name__)
        self.symbol = symbol
        self.initial_capital = initial_capital
        self.capital = initial_capital
        self.lookback_period = lookback_period
        self.num_std = num_std
        self.position_size = position_size
        
        self.position = None
        self.trades = []
    
    def generate_signal(self, data: pd.DataFrame) -> str:
        """生成交易信号"""
        if len(data) < self.lookback_period:
            return 'HOLD'
        
        # 计算均值和标准差
        recent_prices = data['close'].tail(self.lookback_period)
        mean_price = recent_prices.mean()
        std_price = recent_prices.std()
        
        current_price = data['close'].iloc[-1]
        
        # 计算Z-score
        z_score = (current_price - mean_price) / std_price if std_price > 0 else 0
        
        # 超卖：买入信号
        if z_score < -self.num_std and self.position is None:
            return 'BUY'
        
        # 超买：卖出信号
        elif z_score > self.num_std and self.position is not None:
            return 'SELL'
        
        # 回归均值：平仓
        elif abs(z_score) < 0.5 and self.position is not None:
            return 'SELL'
        
        return 'HOLD'
    
    def execute_signal(self, signal: str, current_price: float):
        """执行信号"""
        if signal == 'BUY' and self.position is None:
            quantity = (self.capital * self.position_size) / current_price
            cost = quantity * current_price
            
            if cost <= self.capital:
                self.capital -= cost
                self.position = Position(
                    symbol=self.symbol,
                    quantity=quantity,
                    entry_price=current_price,
                    current_price=current_price
                )
                
                self.trades.append({
                    'type': 'BUY',
                    'price': current_price,
                    'quantity': quantity,
                    'timestamp': datetime.now()
                })
                
                self.logger.info(f"买入(均值回归): {quantity:.6f} @ {current_price:.2f}")
        
        elif signal == 'SELL' and self.position is not None:
            revenue = self.position.quantity * current_price
            self.capital += revenue
            
            pnl = self.position.pnl
            
            self.trades.append({
                'type': 'SELL',
                'price': current_price,
                'quantity': self.position.quantity,
                'pnl': pnl,
                'timestamp': datetime.now()
            })
            
            self.logger.info(f"卖出(均值回归): {self.position.quantity:.6f} @ {current_price:.2f}, PnL: {pnl:.2f}")
            
            self.position = None
    
    def update(self, data: pd.DataFrame) -> str:
        """更新策略"""
        signal = self.generate_signal(data)
        current_price = data['close'].iloc[-1]
        
        self.execute_signal(signal, current_price)
        
        if self.position:
            self.position.current_price = current_price
        
        return signal
    
    def get_status(self, current_price: float) -> Dict:
        """获取策略状态"""
        if self.position:
            self.position.current_price = current_price
            position_value = self.position.value
            pnl = self.position.pnl
        else:
            position_value = 0
            pnl = 0
        
        total_value = self.capital + position_value
        
        return {
            'capital': self.capital,
            'position_value': position_value,
            'total_value': total_value,
            'total_pnl': pnl,
            'pnl_percent': ((total_value - self.initial_capital) / self.initial_capital) * 100,
            'has_position': self.position is not None,
            'num_trades': len(self.trades)
        }


def compare_strategies(data: pd.DataFrame, initial_capital: float = 10000) -> Dict:
    """
    比较多个策略的表现
    
    Args:
        data: K线数据
        initial_capital: 初始资金
        
    Returns:
        策略比较结果
    """
    symbol = "TEST"
    results = {}
    
    # 1. 趋势跟踪策略
    try:
        trend_strategy = TrendFollowingStrategy(symbol, initial_capital)
        for i in range(len(data)):
            if i >= 30:  # 确保有足够数据
                trend_strategy.update(data.iloc[:i+1])
        
        current_price = data['close'].iloc[-1]
        results['trend_following'] = trend_strategy.get_status(current_price)
    except Exception as e:
        logging.error(f"趋势跟踪策略失败: {e}")
    
    # 2. 均值回归策略
    try:
        mean_reversion_strategy = MeanReversionStrategy(symbol, initial_capital)
        for i in range(len(data)):
            if i >= 20:
                mean_reversion_strategy.update(data.iloc[:i+1])
        
        results['mean_reversion'] = mean_reversion_strategy.get_status(current_price)
    except Exception as e:
        logging.error(f"均值回归策略失败: {e}")
    
    # 3. 买入持有策略（基准）
    buy_hold_quantity = initial_capital / data['close'].iloc[0]
    buy_hold_value = buy_hold_quantity * current_price
    buy_hold_pnl = buy_hold_value - initial_capital
    
    results['buy_and_hold'] = {
        'capital': 0,
        'position_value': buy_hold_value,
        'total_value': buy_hold_value,
        'total_pnl': buy_hold_pnl,
        'pnl_percent': (buy_hold_pnl / initial_capital) * 100,
        'has_position': True,
        'num_trades': 1
    }
    
    # 排名
    ranking = sorted(results.items(), 
                    key=lambda x: x[1].get('pnl_percent', -999), 
                    reverse=True)
    
    return {
        'strategies': results,
        'ranking': [(name, data['pnl_percent']) for name, data in ranking],
        'best_strategy': ranking[0][0] if ranking else None
    }


