"""
数据仓库 - 简化CRUD操作

Repository模式让数据访问更简洁、更易测试
"""

from typing import List, Optional, Dict
from sqlalchemy import desc, and_, func
from sqlalchemy.dialects.sqlite import insert
from database.session import get_session, session_scope
from models import Kline, Coin, CoinAnalysis


class BaseRepository:
    """基础仓库"""
    
    def __init__(self, session=None):
        self.session = session or get_session()
        self._auto_close = session is None
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if self._auto_close:
            self.session.close()


class KlineRepository(BaseRepository):
    """K线数据仓库"""
    
    def add(self, kline: Kline):
        """添加单条K线"""
        self.session.add(kline)
        self.session.commit()
        return kline
    
    def add_many(self, klines: List[Kline]):
        """批量添加K线"""
        self.session.bulk_save_objects(klines)
        self.session.commit()
    
    def upsert(self, kline: Kline):
        """插入或更新K线（防重复）"""
        stmt = insert(Kline).values(
            market=kline.market,
            symbol=kline.symbol,
            interval=kline.interval,
            timestamp=kline.timestamp,
            open=kline.open,
            high=kline.high,
            low=kline.low,
            close=kline.close,
            volume=kline.volume,
            is_closed=kline.is_closed
        )
        
        stmt = stmt.on_conflict_do_update(
            index_elements=['symbol', 'interval', 'timestamp'],
            set_=dict(
                open=stmt.excluded.open,
                high=stmt.excluded.high,
                low=stmt.excluded.low,
                close=stmt.excluded.close,
                volume=stmt.excluded.volume,
                is_closed=stmt.excluded.is_closed
            )
        )
        
        self.session.execute(stmt)
        self.session.commit()
    
    def upsert_many(self, klines: List[Kline]):
        """批量插入或更新"""
        if not klines:
            return
        
        # 使用原生SQL的批量upsert（更快）
        values = []
        for k in klines:
            values.append({
                'market': k.market,
                'symbol': k.symbol,
                'interval': k.interval,
                'timestamp': k.timestamp,
                'open': k.open,
                'high': k.high,
                'low': k.low,
                'close': k.close,
                'volume': k.volume,
                'is_closed': k.is_closed
            })
        
        stmt = insert(Kline).values(values)
        stmt = stmt.on_conflict_do_update(
            index_elements=['symbol', 'interval', 'timestamp'],
            set_=dict(
                open=stmt.excluded.open,
                high=stmt.excluded.high,
                low=stmt.excluded.low,
                close=stmt.excluded.close,
                volume=stmt.excluded.volume,
                is_closed=stmt.excluded.is_closed
            )
        )
        
        self.session.execute(stmt)
        self.session.commit()
    
    def get_recent(self, symbol: str, interval: str = '1m', 
                   limit: int = 100) -> List[Kline]:
        """获取最近的K线"""
        return self.session.query(Kline)\
            .filter(Kline.symbol == symbol.upper())\
            .filter(Kline.interval == interval)\
            .filter(Kline.is_closed == 1)\
            .order_by(desc(Kline.timestamp))\
            .limit(limit)\
            .all()
    
    def get_by_time_range(self, symbol: str, interval: str,
                          start_ts: int, end_ts: int) -> List[Kline]:
        """获取时间范围内的K线"""
        return self.session.query(Kline)\
            .filter(and_(
                Kline.symbol == symbol.upper(),
                Kline.interval == interval,
                Kline.timestamp >= start_ts,
                Kline.timestamp <= end_ts
            ))\
            .order_by(Kline.timestamp)\
            .all()
    
    def count_total(self) -> int:
        """统计总K线数"""
        return self.session.query(func.count(Kline.id)).scalar()
    
    def count_by_symbol(self, symbol: str) -> int:
        """统计某币种的K线数"""
        return self.session.query(func.count(Kline.id))\
            .filter(Kline.symbol == symbol.upper())\
            .scalar()
    
    def get_symbols(self) -> List[str]:
        """获取所有有K线数据的币种"""
        return [r[0] for r in self.session.query(Kline.symbol).distinct().all()]


class CoinRepository(BaseRepository):
    """币种信息仓库"""
    
    def add_or_update(self, coin: Coin):
        """添加或更新币种"""
        existing = self.session.query(Coin).filter(Coin.symbol == coin.symbol).first()
        if existing:
            for key, value in coin.to_dict().items():
                setattr(existing, key, value)
        else:
            self.session.add(coin)
        self.session.commit()
    
    def get(self, symbol: str) -> Optional[Coin]:
        """获取单个币种"""
        return self.session.query(Coin).filter(Coin.symbol == symbol.upper()).first()
    
    def get_all(self) -> List[Coin]:
        """获取所有币种"""
        return self.session.query(Coin).all()
    
    def get_by_category(self, category: str) -> List[Coin]:
        """按分类获取币种"""
        return self.session.query(Coin)\
            .filter(Coin.category == category.upper())\
            .all()
    
    def update_price(self, symbol: str, price: float, change_24h: float, volume_24h: float):
        """更新价格数据"""
        import time
        coin = self.get(symbol)
        if coin:
            coin.current_price = price
            coin.price_change_24h = change_24h
            coin.volume_24h = volume_24h
            coin.update_time = int(time.time() * 1000)
            self.session.commit()


class AnalysisRepository(BaseRepository):
    """分析结果仓库"""
    
    def save(self, analysis: CoinAnalysis):
        """保存分析结果"""
        existing = self.session.query(CoinAnalysis)\
            .filter(CoinAnalysis.symbol == analysis.symbol)\
            .first()
        
        if existing:
            # 更新现有记录
            for key, value in analysis.to_dict().items():
                if key != 'symbol':  # symbol是主键，不更新
                    setattr(existing, key, value)
        else:
            # 新增记录
            self.session.add(analysis)
        
        self.session.commit()
        return analysis
    
    def get(self, symbol: str) -> Optional[CoinAnalysis]:
        """获取单个分析结果"""
        return self.session.query(CoinAnalysis)\
            .filter(CoinAnalysis.symbol == symbol.upper())\
            .first()
    
    def get_all(self, order_by: str = 'potential_score', 
                limit: int = None) -> List[CoinAnalysis]:
        """获取所有分析结果"""
        query = self.session.query(CoinAnalysis)
        
        if order_by == 'potential_score':
            query = query.order_by(desc(CoinAnalysis.potential_score))
        elif order_by == 'risk_score':
            query = query.order_by(CoinAnalysis.risk_score)
        
        if limit:
            query = query.limit(limit)
        
        return query.all()
    
    def get_by_category(self, category: str) -> List[CoinAnalysis]:
        """按分类获取分析结果"""
        return self.session.query(CoinAnalysis)\
            .filter(CoinAnalysis.category == category.upper())\
            .order_by(desc(CoinAnalysis.potential_score))\
            .all()
    
    def get_top_potential(self, limit: int = 10) -> List[CoinAnalysis]:
        """获取高潜力币种"""
        return self.session.query(CoinAnalysis)\
            .order_by(desc(CoinAnalysis.potential_score))\
            .limit(limit)\
            .all()
    
    def get_low_risk(self, limit: int = 10) -> List[CoinAnalysis]:
        """获取低风险币种"""
        return self.session.query(CoinAnalysis)\
            .order_by(CoinAnalysis.risk_score)\
            .limit(limit)\
            .all()
    
    def count_total(self) -> int:
        """统计总数"""
        return self.session.query(func.count(CoinAnalysis.symbol)).scalar()
    
    def delete_old(self, older_than_ts: int):
        """删除旧的分析结果"""
        self.session.query(CoinAnalysis)\
            .filter(CoinAnalysis.analysis_time < older_than_ts)\
            .delete()
        self.session.commit()

