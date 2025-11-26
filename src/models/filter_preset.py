"""
筛选预设数据模型
"""

from sqlalchemy import Column, Integer, String, DateTime, Text
from datetime import datetime
import json
from .base import Base


class FilterPreset(Base):
    """筛选预设表"""
    
    __tablename__ = 'filter_presets'
    
    # 主键
    id = Column(Integer, primary_key=True, autoincrement=True)
    
    # 核心字段
    name = Column(String(100), nullable=False, unique=True, index=True)  # 预设名称
    conditions_json = Column(Text, nullable=False)  # 筛选条件JSON
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)  # 创建时间
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)  # 更新时间
    
    def __repr__(self):
        return f"<FilterPreset {self.name}>"
    
    @property
    def conditions(self):
        """获取筛选条件字典"""
        if self.conditions_json:
            return json.loads(self.conditions_json)
        return {}
    
    @conditions.setter
    def conditions(self, value):
        """设置筛选条件"""
        self.conditions_json = json.dumps(value, ensure_ascii=False)
    
    def to_dict(self):
        """转换为字典"""
        return {
            'id': self.id,
            'name': self.name,
            'conditions': self.conditions,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }
