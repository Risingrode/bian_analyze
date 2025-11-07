"""
币种信息模型
"""

from sqlalchemy import Column, Integer, String, Float, BigInteger
from .base import Base


class Coin(Base):
    """币种基础信息表"""
    
    __tablename__ = 'coins'
    
    # 字段
    symbol = Column(String(20), primary_key=True)  # 交易对（主键）
    base_asset = Column(String(20), nullable=False)  # 基础货币
    quote_asset = Column(String(20), nullable=False)  # 计价货币
    category = Column(String(20), nullable=True)  # 分类（SPOT/FUTURES/INNOVATION）
    status = Column(String(20), nullable=False, default='TRADING')  # 状态
    
    # 市场数据
    current_price = Column(Float, nullable=True)  # 当前价格
    price_change_24h = Column(Float, nullable=True)  # 24小时涨跌幅
    volume_24h = Column(Float, nullable=True)  # 24小时成交量
    
    # 时间
    update_time = Column(BigInteger, nullable=False)  # 更新时间戳
    
    def __repr__(self):
        return f"<Coin {self.symbol} ({self.category})>"
    
    def to_dict(self):
        """转换为字典"""
        return {
            'symbol': self.symbol,
            'base_asset': self.base_asset,
            'quote_asset': self.quote_asset,
            'category': self.category,
            'status': self.status,
            'current_price': self.current_price,
            'price_change_24h': self.price_change_24h,
            'volume_24h': self.volume_24h,
            'update_time': self.update_time,
        }

