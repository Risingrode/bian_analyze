"""
自选列表数据模型
"""

from sqlalchemy import Column, Integer, String, DateTime, Text
from datetime import datetime
from .base import Base


class WatchlistItem(Base):
    """自选列表项表"""
    
    __tablename__ = 'watchlist'
    
    # 主键
    id = Column(Integer, primary_key=True, autoincrement=True)
    
    # 核心字段
    symbol = Column(String(20), nullable=False, unique=True, index=True)  # 交易对符号
    added_at = Column(DateTime, nullable=False, default=datetime.utcnow)  # 添加时间
    notes = Column(Text, nullable=True)  # 备注
    alert_priority = Column(Integer, nullable=False, default=2)  # 报警优先级: 1-高优先级, 2-普通
    
    def __repr__(self):
        return f"<WatchlistItem {self.symbol}>"
    
    def to_dict(self):
        """转换为字典"""
        return {
            'id': self.id,
            'symbol': self.symbol,
            'added_at': self.added_at.isoformat() if self.added_at else None,
            'notes': self.notes,
            'alert_priority': self.alert_priority,
        }
