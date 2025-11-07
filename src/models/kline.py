"""
K线数据模型
"""

from sqlalchemy import Column, Integer, String, Float, BigInteger, Index
from .base import Base


class Kline(Base):
    """K线数据表（兼容旧表结构）"""
    
    __tablename__ = 'klines'
    
    # 字段（兼容旧数据库：没有id，使用复合主键）
    market = Column(String(20), nullable=False, default='binance')  # 市场
    symbol = Column(String(20), primary_key=True, nullable=False)  # 交易对（主键1）
    interval = Column(String(10), primary_key=True, nullable=False)  # 间隔（主键2）
    timestamp = Column(BigInteger, primary_key=True, nullable=False, name='ts')  # 时间戳（主键3）
    open = Column(Float, nullable=False)  # 开盘价
    high = Column(Float, nullable=False)  # 最高价
    low = Column(Float, nullable=False)  # 最低价
    close = Column(Float, nullable=False)  # 收盘价
    volume = Column(Float, nullable=False)  # 成交量
    is_closed = Column(Integer, nullable=False, default=1)  # 是否收盘
    
    def __repr__(self):
        return f"<Kline {self.symbol} {self.interval} {self.timestamp}>"
    
    def to_dict(self):
        """转换为字典"""
        return {
            'market': self.market,
            'symbol': self.symbol,
            'interval': self.interval,
            'timestamp': self.timestamp,
            'open': self.open,
            'high': self.high,
            'low': self.low,
            'close': self.close,
            'volume': self.volume,
            'is_closed': self.is_closed,
        }
    
    @classmethod
    def from_binance_ws(cls, data: dict):
        """从币安WebSocket数据创建"""
        k = data.get('k', {})
        return cls(
            market='binance',
            symbol=k.get('s'),
            interval=k.get('i'),
            timestamp=k.get('t'),
            open=float(k.get('o', 0)),
            high=float(k.get('h', 0)),
            low=float(k.get('l', 0)),
            close=float(k.get('c', 0)),
            volume=float(k.get('v', 0)),
            is_closed=1 if k.get('x') else 0
        )

