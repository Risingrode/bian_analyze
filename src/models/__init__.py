"""
数据模型模块

使用SQLAlchemy ORM提供清晰的数据模型
"""

from .base import Base, get_engine, init_db
from .kline import Kline
from .coin import Coin
from .analysis import CoinAnalysis
from .watchlist import WatchlistItem
from .filter_preset import FilterPreset
from .alert_rule import AlertRule, AlertHistory

__all__ = [
    'Base',
    'get_engine',
    'init_db',
    'Kline',
    'Coin',
    'CoinAnalysis',
    'WatchlistItem',
    'FilterPreset',
    'AlertRule',
    'AlertHistory',
]

