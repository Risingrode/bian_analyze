"""
报警规则和报警历史数据模型
"""

from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean, Text
from datetime import datetime
from .base import Base


class AlertRule(Base):
    """报警规则表"""
    
    __tablename__ = 'alert_rules'
    
    # 主键
    id = Column(Integer, primary_key=True, autoincrement=True)
    
    # 核心字段
    name = Column(String(100), nullable=False)  # 规则名称
    symbol = Column(String(20), nullable=True, index=True)  # 交易对符号，None表示全局规则
    condition_type = Column(String(50), nullable=False)  # 条件类型: price, change, rsi, funding_rate等
    operator = Column(String(10), nullable=False)  # 操作符: gt, lt, eq, gte, lte
    threshold = Column(Float, nullable=False)  # 阈值
    cooldown_seconds = Column(Integer, nullable=False, default=3600)  # 冷却时间（秒）
    enabled = Column(Boolean, nullable=False, default=True)  # 是否启用
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)  # 创建时间
    
    def __repr__(self):
        return f"<AlertRule {self.name} ({self.condition_type})>"
    
    def to_dict(self):
        """转换为字典"""
        return {
            'id': self.id,
            'name': self.name,
            'symbol': self.symbol,
            'condition_type': self.condition_type,
            'operator': self.operator,
            'threshold': self.threshold,
            'cooldown_seconds': self.cooldown_seconds,
            'enabled': self.enabled,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


class AlertHistory(Base):
    """报警历史表"""
    
    __tablename__ = 'alert_history'
    
    # 主键
    id = Column(Integer, primary_key=True, autoincrement=True)
    
    # 核心字段
    rule_id = Column(Integer, nullable=False, index=True)  # 关联的规则ID
    symbol = Column(String(20), nullable=False, index=True)  # 触发的交易对
    triggered_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)  # 触发时间
    condition_type = Column(String(50), nullable=False)  # 条件类型
    condition_value = Column(Float, nullable=False)  # 触发时的实际值
    threshold = Column(Float, nullable=False)  # 触发时的阈值
    message = Column(Text, nullable=True)  # 报警消息
    notified = Column(Boolean, nullable=False, default=False)  # 是否已通知
    
    def __repr__(self):
        return f"<AlertHistory {self.symbol} at {self.triggered_at}>"
    
    def to_dict(self):
        """转换为字典"""
        return {
            'id': self.id,
            'rule_id': self.rule_id,
            'symbol': self.symbol,
            'triggered_at': self.triggered_at.isoformat() if self.triggered_at else None,
            'condition_type': self.condition_type,
            'condition_value': self.condition_value,
            'threshold': self.threshold,
            'message': self.message,
            'notified': self.notified,
        }
