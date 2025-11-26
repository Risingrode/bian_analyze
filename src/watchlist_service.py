"""
自选列表服务
实现自选币种的添加、删除、查询和实时数据获取
"""

import logging
from datetime import datetime
from typing import Dict, List, Optional

from sqlalchemy import desc
from sqlalchemy.exc import IntegrityError

try:
    from src.database.session import session_scope, get_session
    from src.models.watchlist import WatchlistItem
except ImportError:
    from database.session import session_scope, get_session
    from models.watchlist import WatchlistItem


class WatchlistService:
    """自选列表服务"""
    
    def __init__(self, binance_client=None, scoring_engine=None):
        """
        初始化自选列表服务
        
        Args:
            binance_client: 币安客户端，用于获取实时数据
            scoring_engine: 评分引擎，用于获取评分数据
        """
        self.logger = logging.getLogger(__name__)
        self.binance_client = binance_client
        self.scoring_engine = scoring_engine
    
    def add_symbol(self, symbol: str, notes: Optional[str] = None, 
                   alert_priority: int = 2) -> bool:
        """
        添加币种到自选列表
        
        Args:
            symbol: 交易对符号，如 BTCUSDT
            notes: 备注信息
            alert_priority: 报警优先级，1-高优先级，2-普通
            
        Returns:
            是否添加成功
        """
        symbol = symbol.upper().strip()
        if not symbol:
            self.logger.warning("添加自选失败：币种符号为空")
            return False
        
        try:
            with session_scope() as session:
                # 检查是否已存在
                existing = session.query(WatchlistItem).filter(
                    WatchlistItem.symbol == symbol
                ).first()
                
                if existing:
                    self.logger.info(f"{symbol} 已在自选列表中")
                    return True
                
                # 创建新记录
                item = WatchlistItem(
                    symbol=symbol,
                    added_at=datetime.utcnow(),
                    notes=notes,
                    alert_priority=alert_priority
                )
                session.add(item)
                self.logger.info(f"成功添加 {symbol} 到自选列表")
                return True
                
        except IntegrityError:
            self.logger.warning(f"{symbol} 已在自选列表中（并发添加）")
            return True
        except Exception as e:
            self.logger.error(f"添加自选失败: {e}")
            return False
    
    def remove_symbol(self, symbol: str) -> bool:
        """
        从自选列表删除币种
        
        Args:
            symbol: 交易对符号
            
        Returns:
            是否删除成功
        """
        symbol = symbol.upper().strip()
        if not symbol:
            return False
        
        try:
            with session_scope() as session:
                item = session.query(WatchlistItem).filter(
                    WatchlistItem.symbol == symbol
                ).first()
                
                if item:
                    session.delete(item)
                    self.logger.info(f"成功从自选列表删除 {symbol}")
                    return True
                else:
                    self.logger.info(f"{symbol} 不在自选列表中")
                    return True
                    
        except Exception as e:
            self.logger.error(f"删除自选失败: {e}")
            return False
    
    def get_watchlist(self) -> List[Dict]:
        """
        获取自选列表
        
        Returns:
            自选币种列表，按添加时间倒序
        """
        try:
            with session_scope() as session:
                items = session.query(WatchlistItem).order_by(
                    desc(WatchlistItem.added_at)
                ).all()
                
                return [item.to_dict() for item in items]
                
        except Exception as e:
            self.logger.error(f"获取自选列表失败: {e}")
            return []
    
    def is_in_watchlist(self, symbol: str) -> bool:
        """
        检查币种是否在自选列表中
        
        Args:
            symbol: 交易对符号
            
        Returns:
            是否在自选列表中
        """
        symbol = symbol.upper().strip()
        if not symbol:
            return False
        
        try:
            with session_scope() as session:
                item = session.query(WatchlistItem).filter(
                    WatchlistItem.symbol == symbol
                ).first()
                return item is not None
                
        except Exception as e:
            self.logger.error(f"检查自选列表失败: {e}")
            return False
    
    def get_watchlist_with_data(self) -> List[Dict]:
        """
        获取自选列表及其实时数据
        
        Returns:
            包含实时价格、涨跌幅、评分的自选币种列表
        """
        watchlist = self.get_watchlist()
        
        if not watchlist:
            return []
        
        # 获取所有自选币种的符号
        symbols = [item['symbol'] for item in watchlist]
        
        # 批量获取实时数据
        ticker_data = {}
        if self.binance_client:
            try:
                ticker_data = self.binance_client.get_ticker_24h_bulk(symbols)
            except Exception as e:
                self.logger.error(f"获取实时数据失败: {e}")
        
        # 组装结果
        result = []
        for item in watchlist:
            symbol = item['symbol']
            ticker = ticker_data.get(symbol, {})
            
            enriched_item = {
                **item,
                'price': float(ticker.get('lastPrice', 0)),
                'change_24h': float(ticker.get('priceChangePercent', 0)),
                'volume_24h': float(ticker.get('quoteVolume', 0)),
                'high_24h': float(ticker.get('highPrice', 0)),
                'low_24h': float(ticker.get('lowPrice', 0)),
                'potential_score': None,  # 评分需要从评分引擎获取
            }
            
            result.append(enriched_item)
        
        return result
    
    def get_watchlist_symbols(self) -> List[str]:
        """
        获取自选列表中的所有币种符号
        
        Returns:
            币种符号列表
        """
        try:
            with session_scope() as session:
                items = session.query(WatchlistItem.symbol).all()
                return [item[0] for item in items]
                
        except Exception as e:
            self.logger.error(f"获取自选符号列表失败: {e}")
            return []
    
    def update_notes(self, symbol: str, notes: str) -> bool:
        """
        更新自选币种的备注
        
        Args:
            symbol: 交易对符号
            notes: 新的备注内容
            
        Returns:
            是否更新成功
        """
        symbol = symbol.upper().strip()
        
        try:
            with session_scope() as session:
                item = session.query(WatchlistItem).filter(
                    WatchlistItem.symbol == symbol
                ).first()
                
                if item:
                    item.notes = notes
                    self.logger.info(f"更新 {symbol} 备注成功")
                    return True
                else:
                    self.logger.warning(f"{symbol} 不在自选列表中")
                    return False
                    
        except Exception as e:
            self.logger.error(f"更新备注失败: {e}")
            return False
    
    def update_alert_priority(self, symbol: str, priority: int) -> bool:
        """
        更新自选币种的报警优先级
        
        Args:
            symbol: 交易对符号
            priority: 优先级，1-高优先级，2-普通
            
        Returns:
            是否更新成功
        """
        symbol = symbol.upper().strip()
        
        if priority not in [1, 2]:
            self.logger.warning(f"无效的优先级: {priority}")
            return False
        
        try:
            with session_scope() as session:
                item = session.query(WatchlistItem).filter(
                    WatchlistItem.symbol == symbol
                ).first()
                
                if item:
                    item.alert_priority = priority
                    self.logger.info(f"更新 {symbol} 报警优先级为 {priority}")
                    return True
                else:
                    self.logger.warning(f"{symbol} 不在自选列表中")
                    return False
                    
        except Exception as e:
            self.logger.error(f"更新报警优先级失败: {e}")
            return False
    
    def get_high_priority_symbols(self) -> List[str]:
        """
        获取高优先级的自选币种
        
        Returns:
            高优先级币种符号列表
        """
        try:
            with session_scope() as session:
                items = session.query(WatchlistItem.symbol).filter(
                    WatchlistItem.alert_priority == 1
                ).all()
                return [item[0] for item in items]
                
        except Exception as e:
            self.logger.error(f"获取高优先级币种失败: {e}")
            return []
