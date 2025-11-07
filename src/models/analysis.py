"""
币种分析结果模型
"""

from sqlalchemy import Column, Integer, String, Float, BigInteger, Text
from .base import Base
import json


class CoinAnalysis(Base):
    """币种分析结果表"""
    
    __tablename__ = 'coin_analysis'
    
    # 字段
    symbol = Column(String(20), primary_key=True)  # 交易对（主键）
    category = Column(String(20), nullable=True, index=True)  # 分类
    
    # 评分
    potential_score = Column(Float, nullable=True)  # 潜力评分
    risk_score = Column(Float, nullable=True)  # 风险评分
    
    # 技术指标
    rsi = Column(Float, nullable=True)  # RSI
    macd = Column(Float, nullable=True)  # MACD
    macd_signal = Column(Float, nullable=True)  # MACD信号线
    
    # 趋势
    trend = Column(String(20), nullable=True)  # 趋势
    momentum = Column(String(20), nullable=True)  # 动能
    
    # 价格数据
    current_price = Column(Float, nullable=True)  # 当前价格
    price_change_24h = Column(Float, nullable=True)  # 24小时涨跌幅
    volume_24h = Column(Float, nullable=True)  # 24小时成交量
    
    # 完整分析结果（JSON）
    analysis_data = Column(Text, nullable=True)  # JSON格式的完整分析
    
    # 建议
    recommendation = Column(String(50), nullable=True)  # 投资建议
    
    # 时间
    analysis_time = Column(BigInteger, nullable=False, index=True)  # 分析时间戳
    
    def __repr__(self):
        return f"<Analysis {self.symbol} P:{self.potential_score} R:{self.risk_score}>"
    
    def to_dict(self):
        """转换为字典"""
        result = {
            'symbol': self.symbol,
            'category': self.category,
            'potential_score': self.potential_score,
            'risk_score': self.risk_score,
            'rsi': self.rsi,
            'macd': self.macd,
            'macd_signal': self.macd_signal,
            'trend': self.trend,
            'momentum': self.momentum,
            'current_price': self.current_price,
            'price_change_24h': self.price_change_24h,
            'volume_24h': self.volume_24h,
            'recommendation': self.recommendation,
            'analysis_time': self.analysis_time,
        }
        
        # 如果有完整分析数据，合并进来
        if self.analysis_data:
            try:
                analysis_dict = json.loads(self.analysis_data)
                result.update(analysis_dict)
            except:
                pass
        
        return result
    
    @classmethod
    def from_analysis_result(cls, result: dict):
        """从分析结果创建"""
        import time
        
        return cls(
            symbol=result.get('symbol'),
            category=result.get('category'),
            potential_score=result.get('potential_score'),
            risk_score=result.get('risk_score'),
            rsi=result.get('rsi'),
            macd=result.get('macd'),
            macd_signal=result.get('macd_signal'),
            trend=result.get('trend'),
            momentum=result.get('momentum'),
            current_price=result.get('price'),
            price_change_24h=result.get('change_24h'),
            volume_24h=result.get('volume_24h'),
            recommendation=result.get('recommendation'),
            analysis_data=json.dumps(result),
            analysis_time=int(time.time() * 1000)
        )

