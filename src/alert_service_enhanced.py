"""
增强报警服务
实现灵活的报警规则配置、触发检测、冷却机制和历史记录
"""

import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

from sqlalchemy import desc, and_
from sqlalchemy.exc import IntegrityError

try:
    from src.database.session import session_scope, get_session
    from src.models.alert_rule import AlertRule, AlertHistory
    from src.watchlist_service import WatchlistService
except ImportError:
    from database.session import session_scope, get_session
    from models.alert_rule import AlertRule, AlertHistory
    from watchlist_service import WatchlistService


# 支持的条件类型
SUPPORTED_CONDITION_TYPES = [
    'price',           # 价格阈值
    'change',          # 涨跌幅阈值
    'rsi',             # RSI指标
    'funding_rate',    # 资金费率
    'volume',          # 成交量
    'open_interest',   # 持仓量
]

# 支持的操作符
SUPPORTED_OPERATORS = ['gt', 'lt', 'eq', 'gte', 'lte']


class AlertServiceEnhanced:
    """增强报警服务"""
    
    def __init__(self, watchlist_service: Optional[WatchlistService] = None):
        """
        初始化增强报警服务
        
        Args:
            watchlist_service: 自选列表服务，用于判断报警优先级
        """
        self.logger = logging.getLogger(__name__)
        self.watchlist_service = watchlist_service
        # 冷却记录: {(rule_id, symbol): last_triggered_time}
        self._cooldown_cache: Dict[tuple, datetime] = {}
    
    def create_rule(self, name: str, condition_type: str, operator: str,
                    threshold: float, symbol: Optional[str] = None,
                    cooldown_seconds: int = 3600, enabled: bool = True) -> Optional[int]:
        """
        创建报警规则
        
        Args:
            name: 规则名称
            condition_type: 条件类型 (price, change, rsi, funding_rate等)
            operator: 操作符 (gt, lt, eq, gte, lte)
            threshold: 阈值
            symbol: 交易对符号，None表示全局规则
            cooldown_seconds: 冷却时间（秒）
            enabled: 是否启用
            
        Returns:
            创建的规则ID，失败返回None
        """
        # 验证条件类型
        if condition_type not in SUPPORTED_CONDITION_TYPES:
            self.logger.warning(f"不支持的条件类型: {condition_type}")
            return None
        
        # 验证操作符
        if operator not in SUPPORTED_OPERATORS:
            self.logger.warning(f"不支持的操作符: {operator}")
            return None
        
        # 规范化symbol
        if symbol:
            symbol = symbol.upper().strip()
        
        try:
            with session_scope() as session:
                rule = AlertRule(
                    name=name,
                    symbol=symbol,
                    condition_type=condition_type,
                    operator=operator,
                    threshold=threshold,
                    cooldown_seconds=cooldown_seconds,
                    enabled=enabled,
                    created_at=datetime.utcnow()
                )
                session.add(rule)
                session.flush()  # 获取自增ID
                rule_id = rule.id
                self.logger.info(f"成功创建报警规则: {name} (ID: {rule_id})")
                return rule_id
                
        except Exception as e:
            self.logger.error(f"创建报警规则失败: {e}")
            return None

    def update_rule(self, rule_id: int, updates: Dict[str, Any]) -> bool:
        """
        更新报警规则
        
        Args:
            rule_id: 规则ID
            updates: 要更新的字段字典
            
        Returns:
            是否更新成功
        """
        # 验证更新字段
        allowed_fields = ['name', 'symbol', 'condition_type', 'operator', 
                          'threshold', 'cooldown_seconds', 'enabled']
        
        for key in updates:
            if key not in allowed_fields:
                self.logger.warning(f"不允许更新的字段: {key}")
                return False
        
        # 验证条件类型
        if 'condition_type' in updates:
            if updates['condition_type'] not in SUPPORTED_CONDITION_TYPES:
                self.logger.warning(f"不支持的条件类型: {updates['condition_type']}")
                return False
        
        # 验证操作符
        if 'operator' in updates:
            if updates['operator'] not in SUPPORTED_OPERATORS:
                self.logger.warning(f"不支持的操作符: {updates['operator']}")
                return False
        
        # 规范化symbol
        if 'symbol' in updates and updates['symbol']:
            updates['symbol'] = updates['symbol'].upper().strip()
        
        try:
            with session_scope() as session:
                rule = session.query(AlertRule).filter(
                    AlertRule.id == rule_id
                ).first()
                
                if not rule:
                    self.logger.warning(f"报警规则不存在: {rule_id}")
                    return False
                
                for key, value in updates.items():
                    setattr(rule, key, value)
                
                self.logger.info(f"成功更新报警规则: {rule_id}")
                return True
                
        except Exception as e:
            self.logger.error(f"更新报警规则失败: {e}")
            return False
    
    def delete_rule(self, rule_id: int) -> bool:
        """
        删除报警规则
        
        Args:
            rule_id: 规则ID
            
        Returns:
            是否删除成功
        """
        try:
            with session_scope() as session:
                rule = session.query(AlertRule).filter(
                    AlertRule.id == rule_id
                ).first()
                
                if not rule:
                    self.logger.warning(f"报警规则不存在: {rule_id}")
                    return True  # 不存在视为删除成功
                
                session.delete(rule)
                
                # 清除相关的冷却缓存
                keys_to_remove = [k for k in self._cooldown_cache if k[0] == rule_id]
                for key in keys_to_remove:
                    del self._cooldown_cache[key]
                
                self.logger.info(f"成功删除报警规则: {rule_id}")
                return True
                
        except Exception as e:
            self.logger.error(f"删除报警规则失败: {e}")
            return False
    
    def get_rules(self, symbol: Optional[str] = None, 
                  enabled_only: bool = False) -> List[Dict]:
        """
        获取报警规则列表
        
        Args:
            symbol: 筛选特定币种的规则，None返回所有
            enabled_only: 是否只返回启用的规则
            
        Returns:
            报警规则列表
        """
        try:
            with session_scope() as session:
                query = session.query(AlertRule)
                
                if symbol:
                    symbol = symbol.upper().strip()
                    # 返回指定币种的规则和全局规则
                    query = query.filter(
                        (AlertRule.symbol == symbol) | (AlertRule.symbol.is_(None))
                    )
                
                if enabled_only:
                    query = query.filter(AlertRule.enabled == True)
                
                rules = query.order_by(desc(AlertRule.created_at)).all()
                return [rule.to_dict() for rule in rules]
                
        except Exception as e:
            self.logger.error(f"获取报警规则失败: {e}")
            return []
    
    def get_rule_by_id(self, rule_id: int) -> Optional[Dict]:
        """
        根据ID获取报警规则
        
        Args:
            rule_id: 规则ID
            
        Returns:
            规则字典，不存在返回None
        """
        try:
            with session_scope() as session:
                rule = session.query(AlertRule).filter(
                    AlertRule.id == rule_id
                ).first()
                
                if rule:
                    return rule.to_dict()
                return None
                
        except Exception as e:
            self.logger.error(f"获取报警规则失败: {e}")
            return None

    def is_in_cooldown(self, rule_id: int, symbol: str) -> bool:
        """
        检查规则是否在冷却期内
        
        Args:
            rule_id: 规则ID
            symbol: 交易对符号
            
        Returns:
            是否在冷却期内
        """
        symbol = symbol.upper().strip()
        cache_key = (rule_id, symbol)
        
        if cache_key not in self._cooldown_cache:
            return False
        
        last_triggered = self._cooldown_cache[cache_key]
        
        # 获取规则的冷却时间
        try:
            with session_scope() as session:
                rule = session.query(AlertRule).filter(
                    AlertRule.id == rule_id
                ).first()
                
                if not rule:
                    return False
                
                cooldown_seconds = rule.cooldown_seconds
                cooldown_end = last_triggered + timedelta(seconds=cooldown_seconds)
                
                return datetime.utcnow() < cooldown_end
                
        except Exception as e:
            self.logger.error(f"检查冷却状态失败: {e}")
            return False
    
    def _check_condition(self, operator: str, value: float, threshold: float) -> bool:
        """
        检查条件是否满足
        
        Args:
            operator: 操作符
            value: 实际值
            threshold: 阈值
            
        Returns:
            条件是否满足
        """
        if operator == 'gt':
            return value > threshold
        elif operator == 'lt':
            return value < threshold
        elif operator == 'eq':
            return abs(value - threshold) < 0.0001  # 浮点数比较
        elif operator == 'gte':
            return value >= threshold
        elif operator == 'lte':
            return value <= threshold
        return False
    
    def _get_condition_value(self, condition_type: str, 
                             market_data: Dict) -> Optional[float]:
        """
        从市场数据中获取条件对应的值
        
        Args:
            condition_type: 条件类型
            market_data: 市场数据字典
            
        Returns:
            条件对应的值，无法获取返回None
        """
        mapping = {
            'price': 'price',
            'change': 'change_24h',
            'rsi': 'rsi',
            'funding_rate': 'funding_rate',
            'volume': 'volume_24h',
            'open_interest': 'open_interest',
        }
        
        key = mapping.get(condition_type)
        if key and key in market_data:
            try:
                return float(market_data[key])
            except (ValueError, TypeError):
                return None
        return None
    
    def check_alerts(self, market_data: Dict[str, Dict]) -> List[Dict]:
        """
        检测报警条件
        
        Args:
            market_data: 市场数据字典，格式为 {symbol: {price, change_24h, rsi, ...}}
            
        Returns:
            触发的报警列表，按优先级排序（自选币种优先）
        """
        triggered_alerts = []
        
        try:
            # 获取所有启用的规则
            rules = self.get_rules(enabled_only=True)
            
            # 获取自选列表（用于优先级排序）
            watchlist_symbols = set()
            if self.watchlist_service:
                watchlist_symbols = set(self.watchlist_service.get_watchlist_symbols())
            
            for rule in rules:
                rule_id = rule['id']
                rule_symbol = rule['symbol']
                condition_type = rule['condition_type']
                operator = rule['operator']
                threshold = rule['threshold']
                
                # 确定要检查的币种
                symbols_to_check = []
                if rule_symbol:
                    # 特定币种规则
                    if rule_symbol in market_data:
                        symbols_to_check = [rule_symbol]
                else:
                    # 全局规则，检查所有币种
                    symbols_to_check = list(market_data.keys())
                
                for symbol in symbols_to_check:
                    # 检查冷却
                    if self.is_in_cooldown(rule_id, symbol):
                        continue
                    
                    # 获取条件值
                    data = market_data.get(symbol, {})
                    value = self._get_condition_value(condition_type, data)
                    
                    if value is None:
                        continue
                    
                    # 检查条件
                    if self._check_condition(operator, value, threshold):
                        # 生成报警消息
                        message = self._generate_alert_message(
                            rule['name'], symbol, condition_type, 
                            operator, value, threshold
                        )
                        
                        # 判断是否为自选币种
                        is_watchlist = symbol in watchlist_symbols
                        
                        alert = {
                            'rule_id': rule_id,
                            'rule_name': rule['name'],
                            'symbol': symbol,
                            'condition_type': condition_type,
                            'condition_value': value,
                            'threshold': threshold,
                            'message': message,
                            'is_watchlist': is_watchlist,
                            'triggered_at': datetime.utcnow().isoformat(),
                        }
                        
                        triggered_alerts.append(alert)
                        
                        # 更新冷却缓存
                        self._cooldown_cache[(rule_id, symbol)] = datetime.utcnow()
                        
                        # 记录到历史
                        self._record_alert_history(
                            rule_id, symbol, condition_type, 
                            value, threshold, message
                        )
            
            # 按优先级排序：自选币种优先
            triggered_alerts.sort(key=lambda x: (not x['is_watchlist'], x['symbol']))
            
            return triggered_alerts
            
        except Exception as e:
            self.logger.error(f"检测报警失败: {e}")
            return []
    
    def _generate_alert_message(self, rule_name: str, symbol: str,
                                condition_type: str, operator: str,
                                value: float, threshold: float) -> str:
        """
        生成报警消息
        
        Args:
            rule_name: 规则名称
            symbol: 交易对符号
            condition_type: 条件类型
            operator: 操作符
            value: 实际值
            threshold: 阈值
            
        Returns:
            报警消息
        """
        operator_text = {
            'gt': '超过',
            'lt': '低于',
            'eq': '等于',
            'gte': '达到或超过',
            'lte': '达到或低于',
        }
        
        condition_text = {
            'price': '价格',
            'change': '24h涨跌幅',
            'rsi': 'RSI',
            'funding_rate': '资金费率',
            'volume': '成交量',
            'open_interest': '持仓量',
        }
        
        op_str = operator_text.get(operator, operator)
        cond_str = condition_text.get(condition_type, condition_type)
        
        # 格式化数值
        if condition_type in ['change', 'funding_rate']:
            value_str = f"{value:.4f}%"
            threshold_str = f"{threshold:.4f}%"
        elif condition_type == 'price':
            value_str = f"${value:.4f}"
            threshold_str = f"${threshold:.4f}"
        else:
            value_str = f"{value:.2f}"
            threshold_str = f"{threshold:.2f}"
        
        return f"[{rule_name}] {symbol} {cond_str}{op_str}阈值 {threshold_str}，当前值: {value_str}"
    
    def _record_alert_history(self, rule_id: int, symbol: str,
                              condition_type: str, value: float,
                              threshold: float, message: str) -> bool:
        """
        记录报警历史
        
        Args:
            rule_id: 规则ID
            symbol: 交易对符号
            condition_type: 条件类型
            value: 触发时的实际值
            threshold: 阈值
            message: 报警消息
            
        Returns:
            是否记录成功
        """
        try:
            with session_scope() as session:
                history = AlertHistory(
                    rule_id=rule_id,
                    symbol=symbol,
                    triggered_at=datetime.utcnow(),
                    condition_type=condition_type,
                    condition_value=value,
                    threshold=threshold,
                    message=message,
                    notified=False
                )
                session.add(history)
                return True
                
        except Exception as e:
            self.logger.error(f"记录报警历史失败: {e}")
            return False

    def get_alert_history(self, limit: int = 100, symbol: Optional[str] = None,
                          rule_id: Optional[int] = None) -> List[Dict]:
        """
        获取报警历史记录
        
        Args:
            limit: 返回记录数量限制，默认100条
            symbol: 筛选特定币种的历史
            rule_id: 筛选特定规则的历史
            
        Returns:
            报警历史列表，按触发时间倒序
        """
        try:
            with session_scope() as session:
                query = session.query(AlertHistory)
                
                if symbol:
                    symbol = symbol.upper().strip()
                    query = query.filter(AlertHistory.symbol == symbol)
                
                if rule_id:
                    query = query.filter(AlertHistory.rule_id == rule_id)
                
                histories = query.order_by(
                    desc(AlertHistory.triggered_at)
                ).limit(limit).all()
                
                return [h.to_dict() for h in histories]
                
        except Exception as e:
            self.logger.error(f"获取报警历史失败: {e}")
            return []
    
    def mark_alert_notified(self, history_id: int) -> bool:
        """
        标记报警已通知
        
        Args:
            history_id: 报警历史ID
            
        Returns:
            是否标记成功
        """
        try:
            with session_scope() as session:
                history = session.query(AlertHistory).filter(
                    AlertHistory.id == history_id
                ).first()
                
                if history:
                    history.notified = True
                    return True
                return False
                
        except Exception as e:
            self.logger.error(f"标记报警通知状态失败: {e}")
            return False
    
    def get_unnotified_alerts(self, limit: int = 50) -> List[Dict]:
        """
        获取未通知的报警
        
        Args:
            limit: 返回记录数量限制
            
        Returns:
            未通知的报警列表
        """
        try:
            with session_scope() as session:
                histories = session.query(AlertHistory).filter(
                    AlertHistory.notified == False
                ).order_by(
                    desc(AlertHistory.triggered_at)
                ).limit(limit).all()
                
                return [h.to_dict() for h in histories]
                
        except Exception as e:
            self.logger.error(f"获取未通知报警失败: {e}")
            return []
    
    def clear_cooldown(self, rule_id: Optional[int] = None, 
                       symbol: Optional[str] = None) -> None:
        """
        清除冷却缓存
        
        Args:
            rule_id: 规则ID，None表示所有规则
            symbol: 交易对符号，None表示所有币种
        """
        if rule_id is None and symbol is None:
            self._cooldown_cache.clear()
            return
        
        if symbol:
            symbol = symbol.upper().strip()
        
        keys_to_remove = []
        for key in self._cooldown_cache:
            r_id, s = key
            if rule_id is not None and r_id != rule_id:
                continue
            if symbol is not None and s != symbol:
                continue
            keys_to_remove.append(key)
        
        for key in keys_to_remove:
            del self._cooldown_cache[key]
    
    def get_alert_stats(self) -> Dict:
        """
        获取报警统计信息
        
        Returns:
            统计信息字典
        """
        try:
            with session_scope() as session:
                # 总规则数
                total_rules = session.query(AlertRule).count()
                
                # 启用的规则数
                enabled_rules = session.query(AlertRule).filter(
                    AlertRule.enabled == True
                ).count()
                
                # 今日报警数
                today_start = datetime.utcnow().replace(
                    hour=0, minute=0, second=0, microsecond=0
                )
                today_alerts = session.query(AlertHistory).filter(
                    AlertHistory.triggered_at >= today_start
                ).count()
                
                # 总报警数
                total_alerts = session.query(AlertHistory).count()
                
                return {
                    'total_rules': total_rules,
                    'enabled_rules': enabled_rules,
                    'today_alerts': today_alerts,
                    'total_alerts': total_alerts,
                }
                
        except Exception as e:
            self.logger.error(f"获取报警统计失败: {e}")
            return {
                'total_rules': 0,
                'enabled_rules': 0,
                'today_alerts': 0,
                'total_alerts': 0,
            }
