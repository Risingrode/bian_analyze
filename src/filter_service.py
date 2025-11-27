"""
智能筛选服务

提供多条件筛选和预设管理功能
支持 potential_score、risk_score、change_24h、volume、rsi 等条件筛选
"""

import logging
from typing import Dict, List, Optional, Any
from datetime import datetime
from sqlalchemy.orm import Session

from database.session import get_session, session_scope
from models import FilterPreset, CoinAnalysis


class FilterService:
    """智能筛选服务"""
    
    # 支持的筛选条件类型
    SUPPORTED_CONDITIONS = {
        'potential_score_min': float,
        'potential_score_max': float,
        'risk_score_min': float,
        'risk_score_max': float,
        'change_24h_min': float,
        'change_24h_max': float,
        'volume_min': float,
        'volume_max': float,
        'rsi_min': float,
        'rsi_max': float,
        'price_min': float,
        'price_max': float,
        'category': str,
        'trend': str,
        'momentum': str,
        # 合约相关条件
        'funding_rate_min': float,
        'funding_rate_max': float,
        'open_interest_min': float,
        'long_short_ratio_min': float,
        'long_short_ratio_max': float,
    }
    
    def __init__(self, session: Optional[Session] = None):
        """
        初始化筛选服务
        
        Args:
            session: 数据库会话，如果不提供则自动创建
        """
        self.logger = logging.getLogger(__name__)
        self._session = session
        self._auto_close = session is None
    
    def _get_session(self) -> Session:
        """获取数据库会话"""
        if self._session is None:
            self._session = get_session()
        return self._session
    
    def _close_session(self):
        """关闭自动创建的会话"""
        if self._auto_close and self._session:
            self._session.close()
            self._session = None
    
    def filter_coins(self, conditions: Dict[str, Any], 
                     data_source: Optional[List[Dict]] = None) -> List[Dict]:
        """
        根据条件筛选币种
        
        Args:
            conditions: 筛选条件字典
            data_source: 可选的数据源，如果不提供则从数据库获取
            
        Returns:
            符合条件的币种列表
        """
        try:
            # 验证条件
            validated_conditions = self._validate_conditions(conditions)
            
            # 获取数据源
            if data_source is not None:
                coins = data_source
            else:
                coins = self._get_coins_from_db()
            
            if not coins:
                self.logger.warning("没有可筛选的币种数据")
                return []
            
            # 应用筛选条件
            filtered = self._apply_filters(coins, validated_conditions)
            
            self.logger.info(f"筛选完成: {len(filtered)}/{len(coins)} 个币种符合条件")
            return filtered
            
        except Exception as e:
            self.logger.error(f"筛选失败: {e}")
            raise
    
    def _validate_conditions(self, conditions: Dict[str, Any]) -> Dict[str, Any]:
        """
        验证并转换筛选条件
        
        Args:
            conditions: 原始条件字典
            
        Returns:
            验证后的条件字典
        """
        validated = {}
        
        for key, value in conditions.items():
            if key not in self.SUPPORTED_CONDITIONS:
                self.logger.warning(f"不支持的筛选条件: {key}")
                continue
            
            expected_type = self.SUPPORTED_CONDITIONS[key]
            
            try:
                if value is None:
                    continue
                    
                if expected_type == float:
                    validated[key] = float(value)
                elif expected_type == str:
                    validated[key] = str(value)
                else:
                    validated[key] = value
            except (ValueError, TypeError) as e:
                self.logger.warning(f"条件 {key} 值转换失败: {e}")
                continue
        
        return validated
    
    def _get_coins_from_db(self) -> List[Dict]:
        """从数据库获取币种数据"""
        try:
            session = self._get_session()
            analyses = session.query(CoinAnalysis).all()
            return [a.to_dict() for a in analyses]
        except Exception as e:
            self.logger.error(f"获取数据库数据失败: {e}")
            return []
        finally:
            if self._auto_close:
                self._close_session()
    
    def _apply_filters(self, coins: List[Dict], 
                       conditions: Dict[str, Any]) -> List[Dict]:
        """
        应用筛选条件
        
        Args:
            coins: 币种数据列表
            conditions: 筛选条件
            
        Returns:
            筛选后的币种列表
        """
        result = []
        
        for coin in coins:
            if self._matches_conditions(coin, conditions):
                result.append(coin)
        
        return result
    
    def _matches_conditions(self, coin: Dict, conditions: Dict[str, Any]) -> bool:
        """
        检查币种是否满足所有条件
        
        Args:
            coin: 币种数据
            conditions: 筛选条件
            
        Returns:
            是否满足所有条件
        """
        for key, value in conditions.items():
            if not self._check_single_condition(coin, key, value):
                return False
        return True
    
    def _check_single_condition(self, coin: Dict, key: str, value: Any) -> bool:
        """
        检查单个条件
        
        Args:
            coin: 币种数据
            key: 条件键
            value: 条件值
            
        Returns:
            是否满足条件
        """
        # 解析条件类型
        if key.endswith('_min'):
            field = key[:-4]  # 去掉 _min
            coin_value = self._get_coin_field(coin, field)
            if coin_value is None:
                return False
            return coin_value >= value
            
        elif key.endswith('_max'):
            field = key[:-4]  # 去掉 _max
            coin_value = self._get_coin_field(coin, field)
            if coin_value is None:
                return False
            return coin_value <= value
            
        else:
            # 精确匹配
            coin_value = self._get_coin_field(coin, key)
            if coin_value is None:
                return False
            return str(coin_value).lower() == str(value).lower()
    
    def _get_coin_field(self, coin: Dict, field: str) -> Any:
        """
        获取币种字段值，支持字段名映射
        
        Args:
            coin: 币种数据
            field: 字段名
            
        Returns:
            字段值
        """
        # 字段名映射
        field_mapping = {
            'change_24h': ['change_24h', 'price_change_24h', 'priceChangePercent'],
            'volume': ['volume_24h', 'volume', 'quoteVolume'],
            'price': ['current_price', 'price', 'lastPrice'],
            'potential_score': ['potential_score'],
            'risk_score': ['risk_score'],
            'rsi': ['rsi'],
            'category': ['category'],
            'trend': ['trend'],
            'momentum': ['momentum'],
            'funding_rate': ['funding_rate'],
            'open_interest': ['open_interest'],
            'long_short_ratio': ['long_short_ratio'],
        }
        
        # 获取可能的字段名列表
        possible_fields = field_mapping.get(field, [field])
        
        for f in possible_fields:
            if f in coin and coin[f] is not None:
                return coin[f]
        
        return None
    
    # ==================== 预设管理功能 ====================
    
    def save_preset(self, name: str, conditions: Dict[str, Any]) -> bool:
        """
        保存筛选预设
        
        Args:
            name: 预设名称
            conditions: 筛选条件
            
        Returns:
            是否保存成功
        """
        try:
            validated_conditions = self._validate_conditions(conditions)
            
            with session_scope() as session:
                # 检查是否已存在同名预设
                existing = session.query(FilterPreset).filter_by(name=name).first()
                
                if existing:
                    # 更新现有预设
                    existing.conditions = validated_conditions
                    self.logger.info(f"更新筛选预设: {name}")
                else:
                    # 创建新预设
                    preset = FilterPreset(name=name)
                    preset.conditions = validated_conditions
                    session.add(preset)
                    self.logger.info(f"创建筛选预设: {name}")
                
            return True
            
        except Exception as e:
            self.logger.error(f"保存预设失败: {e}")
            return False
    
    def load_preset(self, name: str) -> Optional[Dict[str, Any]]:
        """
        加载筛选预设
        
        Args:
            name: 预设名称
            
        Returns:
            预设条件字典，如果不存在返回 None
        """
        try:
            with session_scope() as session:
                preset = session.query(FilterPreset).filter_by(name=name).first()
                
                if preset:
                    self.logger.info(f"加载筛选预设: {name}")
                    return preset.conditions
                else:
                    self.logger.warning(f"预设不存在: {name}")
                    return None
                    
        except Exception as e:
            self.logger.error(f"加载预设失败: {e}")
            return None
    
    def get_presets(self) -> List[Dict]:
        """
        获取所有筛选预设
        
        Returns:
            预设列表
        """
        try:
            with session_scope() as session:
                presets = session.query(FilterPreset).order_by(
                    FilterPreset.updated_at.desc()
                ).all()
                
                result = [preset.to_dict() for preset in presets]
                self.logger.info(f"获取 {len(result)} 个筛选预设")
                return result
                
        except Exception as e:
            self.logger.error(f"获取预设列表失败: {e}")
            return []
    
    def delete_preset(self, name: str) -> bool:
        """
        删除筛选预设
        
        Args:
            name: 预设名称
            
        Returns:
            是否删除成功
        """
        try:
            with session_scope() as session:
                preset = session.query(FilterPreset).filter_by(name=name).first()
                
                if preset:
                    session.delete(preset)
                    self.logger.info(f"删除筛选预设: {name}")
                    return True
                else:
                    self.logger.warning(f"预设不存在: {name}")
                    return False
                    
        except Exception as e:
            self.logger.error(f"删除预设失败: {e}")
            return False
    
    def filter_with_preset(self, preset_name: str, 
                           data_source: Optional[List[Dict]] = None) -> List[Dict]:
        """
        使用预设进行筛选
        
        Args:
            preset_name: 预设名称
            data_source: 可选的数据源
            
        Returns:
            筛选结果列表
        """
        conditions = self.load_preset(preset_name)
        
        if conditions is None:
            self.logger.error(f"无法加载预设: {preset_name}")
            return []
        
        return self.filter_coins(conditions, data_source)
    
    # ==================== 合约筛选功能 ====================
    
    def filter_futures_coins(self, conditions: Dict[str, Any],
                             futures_service=None,
                             data_source: Optional[List[Dict]] = None) -> List[Dict]:
        """
        筛选合约币种
        
        支持按资金费率、持仓量、多空比等条件筛选
        
        Args:
            conditions: 筛选条件
            futures_service: FuturesService实例，用于获取合约数据
            data_source: 可选的数据源
            
        Returns:
            符合条件的合约币种列表
        """
        try:
            # 验证条件
            validated_conditions = self._validate_conditions(conditions)
            
            # 获取数据源
            if data_source is not None:
                coins = data_source
            elif futures_service is not None:
                # 从FuturesService获取合约数据
                coins = self._get_futures_data_from_service(futures_service)
            else:
                self.logger.warning("未提供数据源或FuturesService")
                return []
            
            if not coins:
                self.logger.warning("没有可筛选的合约数据")
                return []
            
            # 应用筛选条件
            filtered = self._apply_futures_filters(coins, validated_conditions)
            
            self.logger.info(f"合约筛选完成: {len(filtered)}/{len(coins)} 个币种符合条件")
            return filtered
            
        except Exception as e:
            self.logger.error(f"合约筛选失败: {e}")
            raise
    
    def _get_futures_data_from_service(self, futures_service, limit: int = 50) -> List[Dict]:
        """
        从FuturesService获取合约数据
        
        Args:
            futures_service: FuturesService实例
            limit: 获取数量限制
            
        Returns:
            合约数据列表
        """
        try:
            symbols = futures_service.get_all_futures_symbols()
            data = []
            
            for symbol in symbols[:limit]:
                futures_data = futures_service.get_futures_data(symbol)
                if futures_data:
                    data.append(futures_data)
            
            return data
            
        except Exception as e:
            self.logger.error(f"获取合约数据失败: {e}")
            return []
    
    def _apply_futures_filters(self, coins: List[Dict],
                               conditions: Dict[str, Any]) -> List[Dict]:
        """
        应用合约筛选条件
        
        Args:
            coins: 合约数据列表
            conditions: 筛选条件
            
        Returns:
            筛选后的合约列表
        """
        result = []
        
        for coin in coins:
            if self._matches_futures_conditions(coin, conditions):
                result.append(coin)
        
        return result
    
    def _matches_futures_conditions(self, coin: Dict, conditions: Dict[str, Any]) -> bool:
        """
        检查合约币种是否满足筛选条件
        
        Args:
            coin: 合约币种数据
            conditions: 筛选条件
            
        Returns:
            是否满足所有条件
        """
        for key, value in conditions.items():
            if value is None:
                continue
            
            # 使用通用条件检查
            if not self._check_single_condition(coin, key, value):
                return False
        
        return True